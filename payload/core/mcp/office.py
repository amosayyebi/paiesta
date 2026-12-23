import os
import pathlib
import json

from mcp.server.fastmcp import FastMCP
from file_policy import guarded

mcp = FastMCP('office-documents')
ROOT = pathlib.Path(os.environ.get('PAYESTA_ROOT', r'__PAYESTA_ROOT__')).resolve()


def path(p, write=False):
    x = pathlib.Path(p)
    if not x.is_absolute():
        x = ROOT / x
    x = guarded(x, [ROOT / 'outputs'], allow_root=False)
    if write and (ROOT / 'outputs') not in x.parents:
        raise ValueError('Outputs only')
    if write:
        x.parent.mkdir(parents=True, exist_ok=True)
    return x


def _rtl_word_paragraph(paragraph, font_name='IRNazanin', alignment='justify', rtl=True):
    """Set Persian run/paragraph direction and tested Word visual alignment."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    alignment = str(alignment).lower()
    # On the user's Word installation RTL paragraphs with LEFT align visually right.
    # Keep the verified compatibility mapping; JUSTIFY is not swapped.
    if alignment not in ('right', 'left', 'center', 'justify'):
        raise ValueError('alignment must be right, left, center or justify')
    align_map = {
        'right': WD_ALIGN_PARAGRAPH.LEFT if rtl else WD_ALIGN_PARAGRAPH.RIGHT,
        'left': WD_ALIGN_PARAGRAPH.RIGHT if rtl else WD_ALIGN_PARAGRAPH.LEFT,
        'center': WD_ALIGN_PARAGRAPH.CENTER,
        'justify': WD_ALIGN_PARAGRAPH.JUSTIFY,
    }
    paragraph.alignment = align_map[alignment]
    ppr = paragraph._p.get_or_add_pPr()
    bidi = ppr.find(qn('w:bidi'))
    if rtl:
        if bidi is None:
            bidi = OxmlElement('w:bidi')
            ppr.append(bidi)
        bidi.set(qn('w:val'), '1')
    elif bidi is not None:
        bidi.set(qn('w:val'), '0')

    for run in paragraph.runs:
        rpr = run._element.get_or_add_rPr()
        rtl_node = rpr.find(qn('w:rtl'))
        if rtl:
            if rtl_node is None:
                rtl_node = OxmlElement('w:rtl')
                rpr.append(rtl_node)
            rtl_node.set(qn('w:val'), '1')
        elif rtl_node is not None:
            rtl_node.set(qn('w:val'), '0')
        run.font.name = font_name
        fonts = rpr.find(qn('w:rFonts'))
        if fonts is None:
            fonts = OxmlElement('w:rFonts')
            rpr.insert(0, fonts)
        for attr in ('ascii', 'hAnsi', 'cs', 'eastAsia'):
            fonts.set(qn('w:' + attr), font_name)


def _word_style_name(name):
    aliases = {
        'normal': 'Normal', 'body': 'Normal', 'text': 'Normal',
        'title': 'Title', 'subtitle': 'Subtitle',
        'heading1': 'Heading 1', 'heading 1': 'Heading 1', 'h1': 'Heading 1',
        'heading2': 'Heading 2', 'heading 2': 'Heading 2', 'h2': 'Heading 2',
        'heading3': 'Heading 3', 'heading 3': 'Heading 3', 'h3': 'Heading 3',
    }
    key = str(name).strip().lower()
    if key not in aliases:
        raise ValueError('Unknown paragraph style: ' + str(name) +
                         '. Allowed: Normal, Title, Subtitle, Heading1, Heading2, Heading3')
    return aliases[key]


def _normalize_style_props(style_name, props):
    """Accept common LLM naming variants without silently losing settings."""
    if not isinstance(props, dict):
        raise ValueError(f'Configuration for {style_name} must be an object')
    aliases = {
        'font': 'font', 'font_name': 'font', 'font_family': 'font',
        'size': 'size', 'font_size': 'size', 'font_size_pt': 'size',
        'bold': 'bold', 'italic': 'italic',
        'alignment': 'alignment', 'align': 'alignment',
    }
    normalized = {}
    unknown = []
    for k, value in props.items():
        canonical = aliases.get(str(k).strip().lower())
        if canonical is None:
            unknown.append(k)
        elif canonical in normalized and normalized[canonical] != value:
            raise ValueError(f'Conflicting values for {style_name}.{canonical}')
        else:
            normalized[canonical] = value
    if unknown:
        raise ValueError(f'Unknown properties in {style_name}: {sorted(unknown)}. '
                         'Supported keys: font/font_name, size/font_size, '
                         'bold, italic, alignment/align')
    return normalized


def _word_style_config(style, config):
    """Configure Word style, including Persian complex-script font and size."""
    from docx.shared import Pt
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    font_name = str(config.get('font', 'IRNazanin'))
    size = float(config.get('size', 12))
    if not (5 <= size <= 96):
        raise ValueError('Font size must be between 5 and 96 pt')
    style.font.name = font_name
    style.font.size = Pt(size)
    style.font.bold = bool(config.get('bold', False))
    style.font.italic = bool(config.get('italic', False))
    rpr = style.element.get_or_add_rPr()
    fonts = rpr.find(qn('w:rFonts'))
    if fonts is None:
        fonts = OxmlElement('w:rFonts')
        rpr.insert(0, fonts)
    for attr in ('ascii', 'hAnsi', 'cs', 'eastAsia'):
        fonts.set(qn('w:' + attr), font_name)
    szcs = rpr.find(qn('w:szCs'))
    if szcs is None:
        szcs = OxmlElement('w:szCs')
        rpr.append(szcs)
    szcs.set(qn('w:val'), str(round(size * 2)))
    bcs = rpr.find(qn('w:bCs'))
    if bcs is None:
        bcs = OxmlElement('w:bCs')
        rpr.append(bcs)
    bcs.set(qn('w:val'), '1' if config.get('bold', False) else '0')


def _rtl_powerpoint_frame(text_frame):
    from pptx.enum.text import PP_ALIGN
    from pptx.oxml.xmlchemy import OxmlElement
    from pptx.oxml.ns import qn

    for paragraph in text_frame.paragraphs:
        paragraph.alignment = PP_ALIGN.RIGHT
        ppr = paragraph._p.get_or_add_pPr()
        ppr.set('rtl', '1')
        for run in paragraph.runs:
            run.font.name = 'Tahoma'


@mcp.tool()
def read_docx(file: str, max_chars: int = 18000) -> str:
    """Extract Word paragraphs and tables. Read-only, within Payesta."""
    from docx import Document
    d = Document(path(file))
    s = [p.text for p in d.paragraphs]
    for t in d.tables:
        s += [' | '.join(cell.text for cell in row.cells) for row in t.rows]
    return '\n'.join(s)[:max_chars]


@mcp.tool()
def create_docx(
    file: str,
    title: str,
    paragraphs: list[str],
    rtl: bool = True,
    styles: dict[str, dict] | None = None,
    paragraph_styles: list[str] | None = None,
) -> str:
    """Create Word (outputs only, no overwrite). Customize title/paragraph styles.

    Optional styles examples:
      {"Normal":{"font":"IRNazanin","size":12,"alignment":"justify"},
       "Title":{"font":"IRNazanin","size":16,"bold":true,"alignment":"right"},
       "Heading1":{"font":"B Titr","size":14,"bold":true,"alignment":"right"}}
    Permitted style keys: Normal, Title, Subtitle, Heading1, Heading2, Heading3.
    Properties: font or font_name (installed font), size or font_size (pt),
    bold, italic, alignment or align (right, left, center, justify).
    Also accepts font_family and font_size_pt aliases.
    Optional paragraph_styles is a list parallel to paragraphs, e.g.
    ["Heading1","Normal","Heading2","Normal"]. If omitted, all Normal.
    Right alignment in RTL uses a compatibility mapping verified in user's Word.
    """
    from docx import Document
    if pathlib.Path(file).suffix.lower() != '.docx':
        raise ValueError('Output filename must end in .docx')
    x = path(file, True)
    if x.exists():
        raise ValueError('File exists')
    if paragraph_styles is not None and len(paragraph_styles) != len(paragraphs):
        raise ValueError('paragraph_styles length must equal paragraphs length')
    defaults = {
        'Normal': {'font': 'IRNazanin', 'size': 12, 'alignment': 'justify'},
        'Title': {'font': 'IRNazanin', 'size': 16, 'bold': True, 'alignment': 'right'},
        'Subtitle': {'font': 'IRNazanin', 'size': 12, 'alignment': 'right'},
        'Heading 1': {'font': 'IRNazanin', 'size': 14, 'bold': True, 'alignment': 'right'},
        'Heading 2': {'font': 'IRNazanin', 'size': 13, 'bold': True, 'alignment': 'right'},
        'Heading 3': {'font': 'IRNazanin', 'size': 12, 'bold': True, 'alignment': 'right'},
    }
    if styles is not None:
        for style_name, props in styles.items():
            canonical = _word_style_name(style_name)
            defaults[canonical].update(_normalize_style_props(style_name, props))
    doc = Document()
    from docx.shared import Mm
    from docx.enum.section import WD_ORIENT

    for section in doc.sections:
        section.page_width = Mm(210)
        section.page_height = Mm(297)
        section.orientation = WD_ORIENT.PORTRAIT
    for name, cfg in defaults.items():
        _word_style_config(doc.styles[name], cfg)

    def add_text(text, style_name):
        canon = _word_style_name(style_name)
        cfg = defaults[canon]
        p = doc.add_paragraph(style=canon)
        run = p.add_run(str(text))
        _rtl_word_paragraph(p, font_name=str(cfg['font']),
                            alignment=cfg.get('alignment', 'justify'), rtl=rtl)
        # Apply style-controlled font to the text itself, including complex scripts.
        from docx.shared import Pt
        run.font.size = Pt(float(cfg['size']))
        run.bold = bool(cfg.get('bold', False))
        run.italic = bool(cfg.get('italic', False))
        return p

    add_text(title, 'Title')
    for i, content in enumerate(paragraphs):
        name = paragraph_styles[i] if paragraph_styles is not None else 'Normal'
        add_text(content, name)
    # Save first, then verify the actual Office package and visible text.
    import zipfile
    if x.suffix.lower() != '.docx':
        raise ValueError('Output filename must end in .docx')
    try:
        doc.save(x)
        if not zipfile.is_zipfile(x):
            raise RuntimeError('DOCX is not a ZIP/OOXML package')
        with zipfile.ZipFile(x) as z:
            bad = z.testzip()
            if bad or 'word/document.xml' not in z.namelist() or '[Content_Types].xml' not in z.namelist():
                raise RuntimeError('DOCX package invalid: ' + str(bad))
        reopened = Document(x)
        expected = [str(title)] + [str(item) for item in paragraphs]
        actual = [p.text for p in reopened.paragraphs]
        if actual != expected:
            raise RuntimeError('Saved DOCX content differs from input')
    except Exception:
        if x.is_file():
            x.unlink()
        raise
    return str(x)


@mcp.tool()
def verify_docx(file: str) -> str:
    """Verify an existing DOCX is a valid OOXML Word file and report text metrics.

    Call after create_docx, before telling the user a Word file was created.
    Read-only, workspace-restricted. Does not guarantee visual layout in Word.
    """
    import zipfile
    from docx import Document
    x = path(file)
    if x.suffix.lower() != '.docx' or not x.is_file():
        raise ValueError('Expected an existing .docx file')
    if not zipfile.is_zipfile(x):
        raise ValueError('Invalid DOCX: not a ZIP/OOXML package')
    with zipfile.ZipFile(x) as z:
        bad = z.testzip()
        names = set(z.namelist())
        if bad or not {'[Content_Types].xml', 'word/document.xml'}.issubset(names):
            raise ValueError('Invalid DOCX package: ' + str(bad))
    d = Document(x)
    content = '\n'.join(p.text for p in d.paragraphs)
    return json.dumps({'ok': True, 'path': str(x), 'bytes': x.stat().st_size,
        'paragraph_count': len(d.paragraphs), 'character_count': len(content),
        'table_count': len(d.tables)}, ensure_ascii=False)


@mcp.tool()
def read_xlsx(file: str, max_rows: int = 50) -> str:
    """Read Excel cells and formulas; formulas are not calculated."""
    from openpyxl import load_workbook
    w = load_workbook(path(file), read_only=True, data_only=False)
    out = {}
    for sh in w:
        out[sh.title] = [list(row) for row in sh.iter_rows(
            min_row=1, max_row=min(max_rows, sh.max_row or 1),
            max_col=min(sh.max_column or 1, 25), values_only=True)]
    w.close()
    return json.dumps(out, ensure_ascii=False, default=str)[:50000]


@mcp.tool()
def create_xlsx(file: str, sheet_name: str, headers: list[str], rows: list[list[str | int | float | None]], rtl: bool = True) -> str:
    """Create a valid Excel workbook in outputs/.
    Supports text, numeric values and empty cells.
    Right-to-left worksheet layout by default.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter
    import os

    x = path(file, True)

    if x.exists():
        raise ValueError(f"File already exists: {x}")

    w = Workbook()
    s = w.active
    s.title = sheet_name[:31]

    # راست‌به‌چپ کردن شیت
    s.sheet_view.rightToLeft = rtl

    # ایجاد عنوان ستون‌ها
    s.append(headers)

    # ثبت داده‌ها با حفظ نوع عددی
    for row in rows:
        clean_row = []

        for value in row:
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                clean_row.append(value)

            elif value is None:
                clean_row.append(None)

            else:
                clean_row.append(str(value))

        s.append(clean_row)

    # تنظیم ظاهر سلول‌ها
    for row in s.iter_rows():
        for cell in row:
            cell.alignment = Alignment(
                horizontal="right" if rtl else "left",
                vertical="center",
                readingOrder=2 if rtl else 1
            )

            cell.font = Font(
                name="Tahoma",
                size=11,
                bold=(cell.row == 1)
            )

    # تنظیم عرض ستون‌ها
    for col in s.columns:
        col_letter = get_column_letter(col[0].column)

        max_length = max(
            (len(str(cell.value)) for cell in col if cell.value is not None),
            default=8
        )

        s.column_dimensions[col_letter].width = min(
            max(max_length + 4, 14), 45
        )

    # ثابت نگه داشتن سطر عنوان
    s.freeze_panes = "A2"

    # ذخیره امن فایل
    try:
        w.save(x)
    except Exception:
        if x.exists():
            os.remove(x)
        raise

    return str(x)



@mcp.tool()
def read_pptx(file: str, max_chars: int = 18000) -> str:
    """Read textual shapes of a PowerPoint presentation."""
    from pptx import Presentation
    prs = Presentation(path(file))
    lines = []
    for i, slide in enumerate(prs.slides, 1):
        lines.append(f'SLIDE {i}')
        for shape in slide.shapes:
            if shape.has_text_frame:
                lines.append(shape.text)
    return '\n'.join(lines)[:max_chars]


@mcp.tool()
def create_pptx(file: str, slides: list[dict], rtl: bool = True) -> str:
    """Create basic PowerPoint with title/body per slide in outputs/; supports Persian RTL."""
    from pptx import Presentation
    x = path(file, True)
    if x.exists():
        raise ValueError('File exists')
    prs = Presentation()
    for item in slides:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = str(item.get('title', ''))
        slide.placeholders[1].text = str(item.get('body', ''))
        if rtl:
            _rtl_powerpoint_frame(slide.shapes.title.text_frame)
            _rtl_powerpoint_frame(slide.placeholders[1].text_frame)
    prs.save(x)
    return str(x)


@mcp.tool()
def read_pdf(file: str, max_pages: int = 20, ocr_language: str = 'fas+eng') -> str:
    """Read a local PDF; blank text layers use Persian/English OCR by default."""
    from pdf_tools import extract_pdf
    if not 1 <= max_pages <= 100:
        raise ValueError('max_pages must be 1–100')
    if ocr_language not in ('fas', 'eng', 'fas+eng', 'none'):
        raise ValueError('ocr_language must be fas, eng, fas+eng, or none')
    pages, _ = extract_pdf(path(file), max_pages, None if ocr_language == 'none' else ocr_language)
    return '\n'.join(f'PAGE {index}\n{text}' for index, text in enumerate(pages, 1))[:50000]


@mcp.tool()
def create_pdf(file: str, lines: list[str]) -> str:
    """Create basic Latin-text PDF in outputs/; Persian PDF requires shaped fonts and a dedicated renderer."""
    from reportlab.pdfgen.canvas import Canvas
    if any('\u0600' <= ch <= '\u06ff' for line in lines for ch in line):
        raise ValueError('Persian PDF not supported by this basic tool; create DOCX first and convert via a suitable renderer.')
    x = path(file, True)
    if x.exists():
        raise ValueError('File exists')
    with x.open('xb') as stream:
        doc = Canvas(stream, pagesize=(595, 842))
        doc.setFont('Helvetica', 11)
        vertical = 792
        for line in lines:
            if vertical < 52:
                doc.showPage()
                doc.setFont('Helvetica', 11)
                vertical = 792
            doc.drawString(45, vertical, str(line)[:120])
            vertical -= 20
        doc.showPage()
        doc.save()
    return str(x)


@mcp.tool()
def docx_to_pdf(source_file: str, output_file: str) -> str:
    '''Convert a Payesta DOCX to PDF with Microsoft Word COM on Windows.

    Reads an existing DOCX from within Payesta and writes a NEW PDF only
    inside Payesta/outputs. Preserves Word's Persian RTL and page layout.
    Does not overwrite an existing PDF or edit the source document.
    '''
    import base64
    import subprocess

    src = path(source_file)
    dst = path(output_file, write=True)

    if src.suffix.lower() != '.docx':
        raise ValueError('Source must have a .docx extension')
    if dst.suffix.lower() != '.pdf':
        raise ValueError('Output must have a .pdf extension')
    if not src.is_file():
        raise FileNotFoundError(f'Word source not found: {src}')
    if dst.exists():
        raise FileExistsError(f'Output PDF already exists: {dst}')
    if os.name != 'nt':
        raise RuntimeError('Microsoft Word COM conversion requires Windows')

    # Run Word automation in its own Windows PowerShell process.
    # Input paths are supplied through environment variables, not interpolated
    # into PowerShell source (safe for Persian characters and special symbols).
    ps_script = r'''
$ErrorActionPreference = 'Stop'
$word = $null
$document = $null
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $word.AutomationSecurity = 3
    $src = $env:PAYESTA_PDF_SOURCE
    $dst = $env:PAYESTA_PDF_OUTPUT
    # Open read-only; avoid unexpected conversion/editing of source DOCX.
    $document = $word.Documents.Open($src, $false, $true)
    # wdExportFormatPDF = 17
    $document.ExportAsFixedFormat($dst, 17)
}
finally {
    if ($null -ne $document) {
        $document.Close(0)
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($document)
    }
    if ($null -ne $word) {
        $word.Quit()
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($word)
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
'''
    encoded = base64.b64encode(ps_script.encode('utf-16le')).decode('ascii')
    env = os.environ.copy()
    env['PAYESTA_PDF_SOURCE'] = str(src)
    env['PAYESTA_PDF_OUTPUT'] = str(dst)
    try:
        result = subprocess.run(
            ['powershell.exe', '-NoProfile', '-NonInteractive',
             '-EncodedCommand', encoded],
            env=env,
            capture_output=True,
            text=True,
            errors='replace',
            timeout=120,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            check=False,
        )
        if result.returncode != 0:
            error = (result.stderr or result.stdout or '').strip()
            raise RuntimeError('Word PDF conversion failed: ' + error[-2000:])
        if not dst.is_file():
            raise RuntimeError('Word returned success but no PDF was created')
        with dst.open('rb') as pdf:
            if pdf.read(5) != b'%PDF-':
                raise RuntimeError('Generated file is not a valid PDF')
    except Exception:
        # Do not leave a corrupt or incomplete output behind.
        if dst.is_file():
            dst.unlink()
        raise
    return str(dst)


if __name__ == '__main__':
    import module_controller
    module_controller.manage(__file__)
    mcp.run(transport='stdio')

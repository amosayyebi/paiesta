"""Paiesta MCP: bounded read/write access to the current user's Windows Documents.
No arbitrary system-wide filesystem access, no overwrite/delete operations.
"""
import json
import os
import pathlib
import shutil
import zipfile
from mcp.server.fastmcp import FastMCP
from file_policy import guarded

mcp = FastMCP('user-documents')
ROOT = pathlib.Path(os.environ.get('PAYESTA_ROOT', pathlib.Path(__file__).resolve().parents[1])).resolve()
CONFIG_FILE = pathlib.Path(__file__).with_name('user_documents_config.json')


def _documents_root():
    target = _known_folders().get('documents')
    if target is None or not target.is_dir():
        raise NotADirectoryError('Windows Documents directory is not available')
    if not _within(target, _home_root()):
        raise ValueError('Windows Documents is outside the current user profile')
    return target


def _within(candidate, base):
    return candidate == base or base in candidate.parents


def _home_root():
    return pathlib.Path(os.environ.get('USERPROFILE', str(pathlib.Path.home()))).resolve(strict=True)


def _known_folders():
    home = _home_root()
    ids = {'desktop':'B4BFCC3A-DB2C-424C-B029-7FE99A87C641', 'documents':'FDD39AD0-238F-46AF-ADB4-6C85480369C7', 'downloads':'374DE290-123F-4565-9164-39C4925E467B', 'pictures':'33E28130-4E1E-4676-835A-98395C3BC3BB', 'music':'4BD8D571-6D19-48D3-BE97-422220080E43', 'videos':'18989B1D-99B5-455B-841C-AB7C74E4DDFC'}
    if os.name != 'nt':
        return {k:home/k.title() for k in ids}
    import ctypes, uuid
    from ctypes import wintypes
    shell = ctypes.WinDLL('shell32'); ole = ctypes.WinDLL('ole32')
    fn = shell.SHGetKnownFolderPath
    fn.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
    fn.restype = ctypes.c_long
    ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    result = {}
    for name, guid in ids.items():
        buf = ctypes.create_string_buffer(uuid.UUID(guid).bytes_le, 16)
        ptr = ctypes.c_void_p()
        hr = fn(ctypes.byref(buf), 0, None, ctypes.byref(ptr))
        try:
            if hr == 0 and ptr.value:
                result[name] = pathlib.Path(ctypes.wstring_at(ptr.value))
        finally:
            if ptr.value: ole.CoTaskMemFree(ptr)
    return result


def _home_path(value, *, must_exist=False, legacy=False):
    raw = pathlib.Path(value)
    home = _home_root()
    # Named folders always resolve through Windows, even after ~/.
    if str(value).startswith(('~/', '~\\')):
        raw = pathlib.Path(str(value)[2:]); legacy = False
    if raw.is_absolute():
        candidate = raw
    elif raw.drive or raw.root:
        raise ValueError('Drive-relative or rooted paths are not allowed')
    else:
        aliases = {'desktop','documents','downloads','pictures','music','videos'}
        first = raw.parts[0].casefold() if raw.parts else ''
        if first in aliases:
            folders = _known_folders()
            if first not in folders: raise RuntimeError('Windows known folder unavailable: '+first)
            candidate = folders[first].joinpath(*raw.parts[1:])
        elif legacy:
            folders = _known_folders()
            if 'documents' not in folders: raise RuntimeError('Windows Documents unavailable')
            candidate = folders['documents'] / raw
        else:
            candidate = home / raw
    roots = [p for p in _known_folders().values() if _within(p, home) and p != home]
    if _within(ROOT / 'outputs', home): roots.append(ROOT / 'outputs')
    candidate = guarded(candidate, roots)
    if os.name == 'nt' and any(':' in part for part in candidate.parts[1:]):
        raise ValueError('Alternate data streams are not allowed')
    if must_exist and not candidate.exists():
        raise FileNotFoundError(str(candidate))
    return candidate


def _doc_path(relative, *, must_exist=False):
    return _home_path(relative, must_exist=must_exist, legacy=True)


@mcp.tool()
def home_location() -> str:
    """Return current Windows user profile and configured Documents paths."""
    return json.dumps({'ok':True, 'home':str(_home_root()), **{k:str(v) for k,v in _known_folders().items()}},ensure_ascii=False)


@mcp.tool()
def home_list(folder: str = 'Documents', max_items: int = 100) -> str:
    """List files inside the user profile. Only approved known folders are allowed."""
    p = _home_path(folder, must_exist=True)
    items=[]
    for entry in sorted(p.iterdir(), key=lambda x:x.name.casefold()):
        try:
            _home_path(str(entry), must_exist=True)
            items.append({'name':entry.name,'directory':entry.is_dir()})
        except (OSError, ValueError, RuntimeError):
            continue
        if len(items)>=max(1,min(1000,max_items)): break
    return json.dumps({'ok':True,'path':str(p),'items':items},ensure_ascii=False)


@mcp.tool()
def home_mkdir(folder: str) -> str:
    """Create a folder and missing parents inside the user profile."""
    p=_home_path(folder); p.mkdir(parents=True,exist_ok=True)
    return json.dumps({'ok':p.is_dir(),'path':str(p)},ensure_ascii=False)


@mcp.tool()
def home_read_text(file: str, max_chars: int = 100000) -> str:
    """Read UTF-8 text inside the user profile (including configuration files)."""
    p=_home_path(file,must_exist=True)
    with p.open('r',encoding='utf-8-sig') as f: return f.read(max(1,min(100000,max_chars)))


@mcp.tool()
def home_write_text(file: str, text: str, overwrite: bool = False) -> str:
    """Write UTF-8 text inside user profile. Overwrite is disabled; choose a new filename."""
    if overwrite: raise ValueError('Overwrite disabled; choose a new filename or edit manually')
    p=_home_path(file)
    if len(text)>1000000: raise ValueError('Text too large')
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8',newline='') as f: f.write(text)
    if p.read_text(encoding='utf-8') != text.replace('\r\n','\n').replace('\r','\n'): raise RuntimeError('Verification failed')
    return json.dumps({'ok':True,'path':str(p),'bytes':p.stat().st_size},ensure_ascii=False)


@mcp.tool()
def home_copy_file(source: str, destination: str) -> str:
    """Copy any file inside user profile without overwriting."""
    import hashlib
    src=_home_path(source,must_exist=True); dst=_home_path(destination)
    if not src.is_file(): raise ValueError('Source must be a file')
    dst.parent.mkdir(parents=True,exist_ok=True)
    created=False
    try:
        with src.open('rb') as inp, dst.open('xb') as out:
            created=True; shutil.copyfileobj(inp,out)
        def digest(p):
            h=hashlib.sha256()
            with p.open('rb') as f:
                for chunk in iter(lambda:f.read(1048576),b''): h.update(chunk)
            return h.digest()
        if digest(src)!=digest(dst): raise RuntimeError('Copy verification failed')
    except Exception:
        if created: dst.unlink(missing_ok=True)
        raise
    return json.dumps({'ok':True,'path':str(dst),'bytes':dst.stat().st_size},ensure_ascii=False)



def _known_folders():
    home = _home_root()
    ids = {'desktop':'B4BFCC3A-DB2C-424C-B029-7FE99A87C641', 'documents':'FDD39AD0-238F-46AF-ADB4-6C85480369C7', 'downloads':'374DE290-123F-4565-9164-39C4925E467B', 'pictures':'33E28130-4E1E-4676-835A-98395C3BC3BB', 'music':'4BD8D571-6D19-48D3-BE97-422220080E43', 'videos':'18989B1D-99B5-455B-841C-AB7C74E4DDFC'}
    if os.name != 'nt':
        return {k:home/k.title() for k in ids}
    import ctypes, uuid
    from ctypes import wintypes
    shell = ctypes.WinDLL('shell32'); ole = ctypes.WinDLL('ole32')
    fn = shell.SHGetKnownFolderPath
    fn.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
    fn.restype = ctypes.c_long
    ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    result = {}
    for name, guid in ids.items():
        buf = ctypes.create_string_buffer(uuid.UUID(guid).bytes_le, 16)
        ptr = ctypes.c_void_p()
        hr = fn(ctypes.byref(buf), 0, None, ctypes.byref(ptr))
        try:
            if hr == 0 and ptr.value:
                result[name] = pathlib.Path(ctypes.wstring_at(ptr.value))
        finally:
            if ptr.value: ole.CoTaskMemFree(ptr)
    return result




































def _output_path(relative):
    output = ROOT / 'outputs'
    raw = pathlib.Path(relative)
    candidate = guarded(output / raw if not raw.is_absolute() else raw, [output], allow_root=False)
    if not _within(candidate, output) or candidate == output:
        raise ValueError('Source/destination must be within Paiesta/outputs')
    return candidate


def _check_artifact(p):
    suffix = p.suffix.lower()
    if suffix in ('.docx', '.xlsx', '.pptx'):
        required = {'.docx': 'word/document.xml', '.xlsx': 'xl/workbook.xml', '.pptx': 'ppt/presentation.xml'}[suffix]
        try:
            with zipfile.ZipFile(p) as z:
                if z.testzip() is not None or '[Content_Types].xml' not in z.namelist() or required not in z.namelist():
                    raise ValueError('Invalid Office package')
        except zipfile.BadZipFile as err:
            raise ValueError('Not a valid Office package') from err
    elif suffix == '.pdf':
        with p.open('rb') as f:
            if f.read(5) != b'%PDF-':
                raise ValueError('Not a valid PDF header')


@mcp.tool()
def documents_location() -> str:
    """Return current Windows Documents directory configured by Windows (possibly OneDrive)."""
    return str(_documents_root())


@mcp.tool()
def documents_list(folder: str = '.', max_items: int = 100) -> str:
    """List directory entries in Windows Documents. Folder is relative to Documents."""
    target = _doc_path(folder, must_exist=True)
    if not target.is_dir():
        raise NotADirectoryError(str(target))
    out = []
    for p in sorted(target.iterdir(), key=lambda x: x.name.casefold())[:max(1, min(250, max_items))]:
        # Do not expose targets outside Documents via symlinks/junctions.
        try: _home_path(str(p), must_exist=True)
        except (ValueError, OSError, RuntimeError): continue
        out.append({'name': p.name, 'is_directory': p.is_dir(), 'bytes': p.stat().st_size if p.is_file() else None})
    return json.dumps(out, ensure_ascii=False)


@mcp.tool()
def documents_read_text(file: str, max_chars: int = 20000) -> str:
    """Read text/CSV/Markdown/JSON from Windows Documents; no arbitrary executable reads."""
    target = _doc_path(file, must_exist=True)
    if target.suffix.lower() not in ('.txt', '.md', '.csv', '.json', '.log', '.yaml', '.yml', '.xml'):
        raise ValueError('Text reader only. For Office/PDF import to outputs then use office-documents reader.')
    if target.stat().st_size > 5_000_000:
        raise ValueError('Text file too large (5 MB limit)')
    with target.open('r', encoding='utf-8-sig', errors='replace') as f:
        return f.read(max(1, min(max_chars, 100000)))


@mcp.tool()
def documents_write_text(file: str, text: str) -> str:
    """Create a NEW text file in Documents, never overwrite. No Office/PDF extensions."""
    target = _doc_path(file)
    if target.suffix.lower() not in ('.txt', '.md', '.csv', '.json'):
        raise ValueError('Only .txt/.md/.csv/.json. For DOCX/PDF create in office-documents, then documents_publish_output.')
    if len(text) > 1_000_000:
        raise ValueError('Text exceeds 1 million characters')
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('x', encoding='utf-8') as f:
        f.write(text)
    return str(target)


@mcp.tool()
def documents_publish_output(source_file: str, destination: str) -> str:
    """Copy a REAL file from Paiesta/outputs to Windows Documents; no overwrite.

    source_file: relative path under outputs or absolute path inside outputs.
    destination: relative path inside Windows Documents e.g. 'gemma/report.docx'.
    """
    src = _output_path(source_file)
    if not src.is_file():
        raise FileNotFoundError(str(src))
    if src.stat().st_size > 100 * 1024 * 1024:
        raise ValueError('Artifact exceeds 100 MB publish limit')
    dst = _doc_path(destination)
    if src.suffix.lower() != dst.suffix.lower():
        raise ValueError('Keep the original extension; do not rename file formats')
    _check_artifact(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation prevents accidental overwrite, even in concurrent calls.
    try:
        with src.open('rb') as inp, dst.open('xb') as out:
            shutil.copyfileobj(inp, out, length=1024*1024)
        _check_artifact(dst)
        if dst.stat().st_size != src.stat().st_size:
            raise ValueError('Published size mismatch')
    except Exception:
        # Avoid deleting a pre-existing file on an exclusive-create failure.
        if 'out' in locals() and dst.exists():
            dst.unlink()
        raise
    return str(dst)


@mcp.tool()
def documents_import_to_outputs(source_file: str, destination: str) -> str:
    """Copy a file from Windows Documents into Paiesta/outputs for use by Office tools.
    Both paths are bounded; never overwrite existing project files.
    """
    src = _doc_path(source_file, must_exist=True)
    if not src.is_file():
        raise ValueError('Source must be a file')
    if src.stat().st_size > 100 * 1024 * 1024:
        raise ValueError('Import exceeds 100 MB limit')
    dst = _output_path(destination)
    if dst.suffix.lower() != src.suffix.lower():
        raise ValueError('Keep the original file extension')
    dst.parent.mkdir(parents=True, exist_ok=True)
    with src.open('rb') as inp, dst.open('xb') as out:
        shutil.copyfileobj(inp, out, length=1024*1024)
    return str(dst)




@mcp.tool()
def documents_create_word_pdf(title: str, paragraphs: list[str], destination: str = 'gemma/paiesta-report.docx', paragraph_styles: list[str] | None = None, rtl: bool = True, font_name: str = "Tahoma", font_size: int = 13, title_size: int = 20) -> str:
    """Create and verify actual Word and PDF files in the current user profile. Use Desktop/report.docx or Documents/report.docx for actual Windows known folders. Font can be B Mitra; paragraph_styles supports Title, Heading 1, Heading 2, Normal, List Bullet. Plain legacy destinations remain Documents-relative. Only ok=true confirms success; never overwrite."""
    import tempfile
    import hashlib
    import subprocess
    import base64
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, Cm
    from pdf_tools import extract_pdf
    if not font_name.strip() or len(font_name)>100 or not 8 <= font_size <= 36 or not 10 <= title_size <= 48:
        raise ValueError("Invalid font or size")

    if not isinstance(title, str) or not title.strip() or not isinstance(paragraphs, list) or not paragraphs or not all(isinstance(p, str) for p in paragraphs):
        raise ValueError('Provide title and nonempty paragraphs array of strings')
    if len(title) + sum(map(len, paragraphs)) > 500000:
        raise ValueError('Content too large')
    if paragraph_styles is not None and len(paragraph_styles) != len(paragraphs):
        raise ValueError('paragraph_styles must match paragraphs')
    if not pathlib.Path(destination).suffix:
        destination += '.docx'
    dst = _doc_path(destination)
    if dst.suffix.lower() != '.docx':
        raise ValueError('destination must end in .docx')
    destinations = [dst, _home_path(str(dst.with_suffix('.pdf')))]
    if any(p.exists() for p in destinations):
        raise FileExistsError('Destination exists; no overwrite')
    stage_root = _output_path('_documents_delivery')
    stage_root.mkdir(parents=True, exist_ok=True)
    def digest(p):
        with p.open('rb') as f:
            return hashlib.file_digest(f, 'sha256').hexdigest() if hasattr(hashlib, 'file_digest') else hashlib.sha256(f.read()).hexdigest()
    with tempfile.TemporaryDirectory(dir=stage_root) as folder:
        word = pathlib.Path(folder) / 'report.docx'
        pdf = word.with_suffix('.pdf')
        doc = Document()
        section = doc.sections[0]
        section.page_width = Cm(21); section.page_height = Cm(29.7)
        section.top_margin = section.bottom_margin = Cm(2.5)
        section.left_margin = section.right_margin = Cm(2.5)
        def flag(parent, name, val):
            tag = parent.find(qn('w:'+name))
            if tag is None:
                tag = OxmlElement('w:'+name); parent.append(tag)
            tag.set(qn('w:val'), str(val))
        def format_rpr(rpr, size, bold):
            fonts = rpr.get_or_add_rFonts()
            for attr in ('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme','csTheme'):
                fonts.attrib.pop(qn('w:'+attr), None)
            for attr in ('ascii','hAnsi','eastAsia','cs'): fonts.set(qn('w:'+attr),font_name)
            flag(rpr,'sz',size*2); flag(rpr,'szCs',size*2)
            flag(rpr,'b',int(bold)); flag(rpr,'bCs',int(bold))
            if rtl: flag(rpr,'rtl',1)
        def format_p(ppr, style):
            if rtl:
                bidi = ppr.find(qn('w:bidi'))
                if bidi is None:
                    bidi = OxmlElement('w:bidi'); ppr.insert_element_before(bidi,'w:spacing','w:ind','w:jc','w:textDirection')
                bidi.set(qn('w:val'),'1')
            # Word's RTL paragraph layout in the target environment mirrors left/right.
            # Justification (both) is symmetric and must also be set on Normal itself.
            ppr.get_or_add_jc().val = (WD_ALIGN_PARAGRAPH.JUSTIFY
                if style == 'Normal' else WD_ALIGN_PARAGRAPH.LEFT)
        def size_for(style):
            return title_size if style=='Title' else font_size+4 if style=='Heading 1' else font_size+2 if style.startswith('Heading') else font_size
        for style in doc.styles:
            if style.type == 1:
                format_p(style.element.get_or_add_pPr(), style.name)
                format_rpr(style.element.get_or_add_rPr(),size_for(style.name),style.name=='Title' or style.name.startswith('Heading'))
                if style.name == 'Normal':
                    style.paragraph_format.space_after = Pt(8)
                    style.paragraph_format.line_spacing = 1.35
        def add(text, style):
            p = doc.add_paragraph(text, style=style)
            format_p(p._p.get_or_add_pPr(), style)
            p.paragraph_format.space_after = Pt(8)
            p.paragraph_format.line_spacing = 1.35
            for run in p.runs:
                format_rpr(run._r.get_or_add_rPr(),size_for(style),style=='Title' or style.startswith('Heading'))
            return p
        add(title, 'Title')
        for i, content in enumerate(paragraphs):
            style = paragraph_styles[i] if paragraph_styles else 'Normal'
            if style not in doc.styles:
                raise ValueError('Unknown Word paragraph style: '+str(style))
            add(content, style)
        doc.save(word)
        _check_artifact(word)
        if [p.text for p in Document(word).paragraphs] != [title]+paragraphs:
            raise RuntimeError('DOCX content verification failed')
        # Paths are passed as environment variables, never interpolated as PowerShell code.
        script = r'''$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$word = $null; $doc = $null; $documents = $null
$failure = $null
$stage = 'Start Word'
try {
  $word = New-Object -ComObject Word.Application
  $word.Visible = $false
  $word.DisplayAlerts = 0
  $word.AutomationSecurity = 3
  $stage = 'Check requested font'
  if (-not (@($word.FontNames) -contains $env:PAYESTA_FONT)) { throw ('Requested font is not installed: ' + $env:PAYESTA_FONT) }
  $stage = 'Open DOCX'
  $documents = $word.Documents
  $filename = [string]$env:PAYESTA_DOCX
  $confirm = $false; $readonly = $true
  $doc = $documents.Open([ref]$filename, [ref]$confirm, [ref]$readonly)
  $stage = 'Export PDF'
  $doc.ExportAsFixedFormat([string]$env:PAYESTA_PDF, 17)
} catch {
  $failure = $stage + ': ' + $_.Exception.Message
} finally {
  if ($null -ne $doc) {
    try { $save = 0; $doc.Close([ref]$save) } catch { [Console]::Error.WriteLine('Cleanup Close: ' + $_.Exception.Message) }
    try { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($doc) } catch { [Console]::Error.WriteLine('Cleanup release document: ' + $_.Exception.Message) }
  }
  if ($null -ne $documents) {
    try { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($documents) } catch { [Console]::Error.WriteLine('Cleanup release collection: ' + $_.Exception.Message) }
  }
  if ($null -ne $word) {
    try { $save = 0; $word.Quit([ref]$save) } catch { [Console]::Error.WriteLine('Cleanup Quit: ' + $_.Exception.Message) }
    try { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($word) } catch { [Console]::Error.WriteLine('Cleanup release Word: ' + $_.Exception.Message) }
  }
}
if ($null -ne $failure) { [Console]::Error.WriteLine($failure); exit 1 }
if (-not (Test-Path -LiteralPath $env:PAYESTA_PDF -PathType Leaf)) { [Console]::Error.WriteLine('Export did not create PDF'); exit 2 }
exit 0
'''
        env = dict(os.environ, PAYESTA_DOCX=str(word), PAYESTA_PDF=str(pdf), PAYESTA_FONT=font_name)
        exe = pathlib.Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        proc = subprocess.run([str(exe), '-NoProfile', '-NonInteractive', '-STA', '-EncodedCommand', base64.b64encode(script.encode('utf-16-le')).decode('ascii')], env=env, capture_output=True, timeout=180)
        if proc.returncode != 0:
            raise RuntimeError('Word COM conversion failed; nothing published: '+proc.stderr.decode(errors='replace')[-2000:])
        _check_artifact(pdf)
        pages, count = extract_pdf(pdf, 100)
        if not count or not any(page.strip() for page in pages):
            raise RuntimeError('PDF has no readable text; nothing published')
        created = []
        try:
            for src, target in zip((word,pdf), destinations):
                if src.stat().st_size > 100*1024*1024: raise ValueError('Artifact exceeds 100 MB')
                target.parent.mkdir(parents=True, exist_ok=True)
                if _home_path(str(target)) != target: raise RuntimeError('Destination changed')
                with src.open('rb') as inp, target.open('xb') as out:
                    created.append(target)
                    shutil.copyfileobj(inp,out)
                _check_artifact(target)
                if digest(src) != digest(target): raise RuntimeError('Published content mismatch')
            return json.dumps({'ok':True,'docx':str(dst),'pdf':str(destinations[1]),'font_requested':font_name,'docx_verified':True,'pdf_verified':True,'bytes':[p.stat().st_size for p in destinations],'cleanup_warnings':proc.stderr.decode(errors='replace').strip()[-2000:], 'note':'File integrity verified; visual layout not inspected.'},ensure_ascii=False)
        except Exception as exc:
            failures=[]
            for p in reversed(created):
                try: p.unlink()
                except OSError: failures.append(str(p))
            if failures: raise RuntimeError('Publication failed; rollback incomplete: '+str(failures)) from exc
            raise







if __name__ == '__main__':
    import module_controller
    module_controller.manage(__file__)
    mcp.run(transport='stdio')

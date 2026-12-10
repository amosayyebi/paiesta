"""Local PDF text extraction with optional Persian OCR."""
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import pypdfium2


def extract_pdf(source, max_pages, ocr_language=None):
    texts = []
    with pypdfium2.PdfDocument(source) as document:
        total = len(document)
        for index in range(min(total, max_pages)):
            with closing(document[index]) as page:
                with closing(page.get_textpage()) as text_page:
                    text = text_page.get_text_bounded()
                if ocr_language and not text.strip():
                    text = recognize(page, ocr_language)
                texts.append(text)
    return texts, total


def recognize(page, language):
    root = Path(__file__).resolve().parents[1]
    config = {}
    try:
        config = json.loads((root / 'ocr.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pass
    executable = os.environ.get('PAYESTA_TESSERACT') or config.get('executable') or shutil.which('tesseract')
    if not executable:
        for candidate in (
            Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Tesseract-OCR' / 'tesseract.exe',
            Path(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')) / 'Tesseract-OCR' / 'tesseract.exe',
        ):
            if candidate.is_file():
                executable = str(candidate)
                break
    if not executable or not Path(executable).is_file():
        raise RuntimeError('Scanned PDF requires the Tesseract OCR engine. Install Tesseract (UB Mannheim build) and restart Paiesta.')
    tessdata = config.get('tessdata') or os.environ.get('TESSDATA_PREFIX')
    if tessdata and not Path(tessdata).is_dir():
        raise RuntimeError('Tesseract tessdata directory is missing: ' + str(tessdata))
    width, height = page.get_size()
    scale = min(300 / 72, 4200 / max(width, height))
    with tempfile.TemporaryDirectory(prefix='paiesta-ocr-') as directory:
        image = Path(directory) / 'page.png'
        with closing(page.render(scale=scale)) as bitmap:
            bitmap.to_pil().save(image)
        command = [str(executable), str(image), 'stdout', '-l', language, '--oem', '1']
        if tessdata:
            command += ['--tessdata-dir', str(tessdata)]
        process = subprocess.run(command,
                                 capture_output=True, encoding='utf-8', errors='replace', timeout=60)
        if process.returncode:
            raise RuntimeError('Tesseract OCR failed: ' + process.stderr.strip()[-1000:])
        return process.stdout

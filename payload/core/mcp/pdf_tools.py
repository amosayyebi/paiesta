"""Local PDF text extraction and opt-in Persian OCR."""
from contextlib import closing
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
    executable = os.environ.get('PAYESTA_TESSERACT') or shutil.which('tesseract')
    if not executable:
        executable = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Tesseract-OCR' / 'tesseract.exe'
        if not executable.is_file():
            raise RuntimeError('Scanned PDF requires Tesseract and the fas language data; set PAYESTA_TESSERACT if needed.')
    width, height = page.get_size()
    scale = min(300 / 72, 4200 / max(width, height))
    with tempfile.TemporaryDirectory(prefix='paiesta-ocr-') as directory:
        image = Path(directory) / 'page.png'
        with closing(page.render(scale=scale)) as bitmap:
            bitmap.to_pil().save(image)
        process = subprocess.run([str(executable), str(image), 'stdout', '-l', language],
                                 capture_output=True, encoding='utf-8', errors='replace', timeout=60)
        if process.returncode:
            raise RuntimeError('Tesseract OCR failed: ' + process.stderr.strip()[-1000:])
        return process.stdout

"""Provision system Tesseract OCR on Windows; never install it through pip."""
from __future__ import annotations
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import urllib.request

LANG_DATA_BASE = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0"
LANG_DATA_LICENSE_URL = LANG_DATA_BASE + "/LICENSE"


def locate_tesseract() -> Path | None:
    configured = os.environ.get("PAYESTA_TESSERACT")
    candidates = []
    if configured:
        candidates.append(Path(configured))
    found = shutil.which("tesseract.exe") or shutil.which("tesseract")
    if found:
        candidates.append(Path(found))
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), os.environ.get("LOCALAPPDATA", "")):
        if base:
            candidates.append(Path(base) / "Tesseract-OCR" / "tesseract.exe")
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None


def _languages(executable: Path, tessdata: Path) -> set[str]:
    result = subprocess.run([str(executable), "--list-langs", "--tessdata-dir", str(tessdata)], capture_output=True,
                            text=True, encoding="utf-8", errors="replace", timeout=30)
    if result.returncode != 0:
        raise RuntimeError("Tesseract --list-langs failed: " + result.stderr[-1000:])
    return {line.strip() for line in (result.stdout + "\n" + result.stderr).splitlines()
            if re.fullmatch(r"[A-Za-z0-9_]+", line.strip())}


def _download_language(code: str, tessdata: Path) -> None:
    tessdata.mkdir(parents=True, exist_ok=True)
    target = tessdata / f"{code}.traineddata"
    url = f"{LANG_DATA_BASE}/{code}.traineddata"
    request = urllib.request.Request(url, headers={"User-Agent": "Paiesta-Installer/0.1"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read(40 * 1024 * 1024 + 1)
    if len(data) < 100_000 or len(data) > 40 * 1024 * 1024:
        raise RuntimeError(f"Downloaded Tesseract language file {code} has an invalid size")
    temp = target.with_suffix(".traineddata.tmp")
    temp.write_bytes(data)
    temp.replace(target)


def provision(root: Path) -> dict:
    executable = locate_tesseract()
    if executable is None:
        winget = shutil.which("winget.exe") or shutil.which("winget")
        if not winget:
            raise RuntimeError(
                "Tesseract OCR is missing and winget is unavailable. Install the UB Mannheim "
                "Windows Tesseract build, then rerun Paiesta; pip cannot install the OCR engine."
            )
        print("Installing the Tesseract OCR engine (system dependency; not a pip package)...", flush=True)
        subprocess.run([
            winget, "install", "--id", "UB-Mannheim.TesseractOCR", "--exact", "--silent",
            "--accept-package-agreements", "--accept-source-agreements",
        ], check=True, timeout=900)
        executable = locate_tesseract()
    if executable is None:
        raise RuntimeError("Tesseract installation completed but tesseract.exe was not found; restart the terminal and retry")

    tessdata = Path(root) / "data" / "tessdata"
    tessdata.mkdir(parents=True, exist_ok=True)
    for code in ("eng", "fas"):
        if not (tessdata / f"{code}.traineddata").is_file():
            print(f"Downloading Tesseract {code} language data...", flush=True)
            _download_language(code, tessdata)
    verified = _languages(executable, tessdata)
    license_path = tessdata / "LICENSE.tessdata_fast.txt"
    if not license_path.is_file():
        request = urllib.request.Request(LANG_DATA_LICENSE_URL, headers={"User-Agent": "Paiesta-Installer/0.1"})
        with urllib.request.urlopen(request, timeout=30) as response:
            license_text = response.read(256 * 1024 + 1)
        if not license_text or len(license_text) > 256 * 1024:
            raise RuntimeError("Tesseract language-model license download was invalid")
        license_path.write_bytes(license_text)
    missing = {"eng", "fas"} - verified
    if missing:
        raise RuntimeError("Tesseract language data is incomplete: " + ", ".join(sorted(missing)))
    info = {"executable": str(executable), "tessdata": str(tessdata), "languages": sorted(verified)}
    (Path(root) / "ocr.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Tesseract OCR verified:", executable, "| languages: eng, fas", flush=True)
    return info

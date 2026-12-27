"""Copy the versioned local-mode sources, excluding all installed state."""
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parent
source=Path(sys.argv[1]).resolve() / "payload" / "core"
target=ROOT / "local-core"
if not (source / "scripts" / "core_api.py").is_file():
    raise SystemExit("Specify the Paiesta 2.2 development source root")
if target.exists():
    raise SystemExit("Local Core snapshot already exists")

extensions={".py",".ps1",".sh",".bat",".vbs",".md",".txt",".json",".ini",".html",".js",".css",".svg"}
excluded={"__pycache__","data","backups","outputs","logs","node_modules","__PAYESTA_ROOT__",
          "mizito-connector","mizito-gateway",".venv-mcp1","temp","tests","fixtures"}
for directory in ("integration","mcp","scripts","scheduler","tasks","supervisor","control","workspace-ui","tool-packages"):
    for path in (source/directory).rglob("*"):
        relative=path.relative_to(source)
        if path.is_file() and path.suffix.lower() in extensions and not any(part.startswith(".") or part in excluded for part in relative.parts):
            if path.name.lower() in {"settings.yml","installation.json","agent-owner.json","api-pool.env","ocr.json","opencode.json"}:
                continue
            destination=target/relative
            destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(path,destination)
for name in ("AGENTS.md","VERSION","LICENSE.md","THIRD-PARTY-NOTICES.md","OPEN-WORKSPACE.ps1","OPEN-WORKSPACE.sh",
             "runtime_download.py","hardware.py","models/models.ini","models/model-compatibility.json"):
    destination=target/name
    destination.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(source/name,destination)
print("Local Core source and static UI staged without installed data or weights.")

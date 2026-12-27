"""Scan the local model inbox and register new GGUF models.

Paiesta scans <root>/models/inbox every time it starts. Drop a .gguf file (or a
folder of them) there and it becomes available in the Models tab and to the
agent without editing models.ini by hand. Registration is additive and
idempotent: existing sections and catalog entries are never overwritten.

Usage:
    python model_folder.py --root <root> [--folder <dir>] [--copy]

Prints one JSON object to stdout and exits 0 on success.
"""
import argparse
import configparser
import json
import re
import shutil
import sys
from pathlib import Path

SHARD = re.compile(r"-(\d{5})-of-\d{5}$")


def is_model_file(path):
    shard = SHARD.search(path.stem)
    return "mmproj" not in path.name.lower() and (not shard or shard[1] == "00001")


def sanitize_id(stem):
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", stem).strip("-")
    return name or "local-model"


def _common_prefix_len(a, b):
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def find_mmproj(model_path, all_files):
    def valid_projector(path):
        try:
            with path.open("rb") as stream:
                return stream.read(4) == b"GGUF"
        except OSError:
            return False

    same_dir = [file for file in all_files if file.parent == model_path.parent
                and "mmproj" in file.name.lower() and valid_projector(file)]
    if not same_dir:
        return None
    best = max(same_dir, key=lambda f: _common_prefix_len(model_path.stem.lower(), f.stem.lower()))
    if _common_prefix_len(model_path.stem.lower(), best.stem.lower()) >= 4:
        return best
    return best if len(same_dir) == 1 else None


def _read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def hardware_defaults(root):
    data = _read_json(root / "models" / "hardware.json", {})
    llama = data.get("llama") or {}
    ctx = int(llama.get("ctx_size") or 16384)
    return {
        "ctx_size": ctx,
        "ngl": int(llama.get("ngl") or 999),
        "threads": int(llama.get("threads") or 5),
        "output": min(4096, max(256, ctx // 2)),
    }


def tools_capable(name, compat):
    models = (compat or {}).get("models") or {}
    for key, entry in models.items():
        if key.lower() == name.lower():
            return bool(entry.get("supports_tools"))
    low = name.lower()
    if "bonsai" in low or "gemma-4" in low or "gemma4" in low:
        return True
    if "qwen3" in low and ("instruct" in low or "2507" in low):
        return True
    return False


def _resolve(path):
    try:
        return str(Path(path).resolve()).lower()
    except OSError:
        return str(path).lower()


def _available(preset):
    out = []
    for name in preset.sections():
        if name == "*" or not preset.has_option(name, "model"):
            continue
        model = preset.get(name, "model")
        if not Path(model).is_file():
            continue
        if preset.has_option(name, "mmproj") and not Path(preset.get(name, "mmproj")).is_file():
            continue
        out.append(name)
    return out


def scan(root, folder=None, copy=False):
    root = Path(root).resolve()
    inbox = Path(folder).expanduser().resolve() if folder else root / "models" / "inbox"
    report = {"folder": str(inbox), "scanned": 0, "added": [], "existing": [], "skipped": [], "vision_updated": []}
    if not inbox.is_dir():
        return report
    ini_path = root / "models" / "models.ini"
    cfg_path = root / "opencode.json"
    if not ini_path.is_file():
        raise FileNotFoundError("models.ini missing under " + str(root))
    preset = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=(";", "#"))
    preset.read(ini_path, encoding="utf-8-sig")
    has_client = cfg_path.is_file()
    config = json.loads(cfg_path.read_text(encoding="utf-8-sig")) if has_client else {}
    catalog = config["providers"]["paiesta-local"]["models"] if has_client else {}
    defaults = hardware_defaults(root)
    compat = _read_json(root / "models" / "model-compatibility.json", {})

    files = sorted(p for p in inbox.rglob("*.gguf") if p.is_file())
    existing_paths = {}
    for name in preset.sections():
        if name != "*" and preset.has_option(name, "model"):
            existing_paths[_resolve(preset.get(name, "model"))] = name

    added = []
    for candidate in files:
        report["scanned"] += 1
        if not is_model_file(candidate):
            report["skipped"].append(candidate.name)
            continue
        try:
            with candidate.open("rb") as stream:
                if stream.read(4) != b"GGUF":
                    report["skipped"].append(candidate.name)
                    continue
        except OSError:
            report["skipped"].append(candidate.name)
            continue
        key = _resolve(candidate)
        if key in existing_paths:
            name = existing_paths[key]
            report["existing"].append(name)
            if not preset.has_option(name, "mmproj") and not compat.get("models", {}).get(name, {}).get("mmproj"):
                projector = find_mmproj(candidate, files)
                if projector is not None:
                    preset.set(name, "mmproj", str(projector))
                    if name in catalog:
                        catalog[name].setdefault("capabilities", {})["input"] = ["text", "image"]
                    report["vision_updated"].append(name)
            continue
        target = candidate
        if copy:
            dest = root / "models" / sanitize_id(candidate.stem) / candidate.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.is_file() or dest.stat().st_size != candidate.stat().st_size:
                partial = dest.with_name(dest.name + ".partial")
                shutil.copy2(candidate, partial)
                partial.replace(dest)
            target = dest
        base = sanitize_id(target.stem)
        name = base
        index = 2
        while preset.has_section(name):
            name = f"{base}-{index}"
            index += 1
        preset.add_section(name)
        preset.set(name, "model", str(target))
        preset.set(name, "ctx-size", str(defaults["ctx_size"]))
        preset.set(name, "ngl", str(defaults["ngl"]))
        preset.set(name, "threads", str(defaults["threads"]))
        mmproj = find_mmproj(target, files)
        if mmproj is not None:
            preset.set(name, "mmproj", str(mmproj))
        catalog.setdefault(name, {
            "name": target.stem,
            "capabilities": {
                "tools": tools_capable(name, compat),
                "input": ["text", "image"] if mmproj is not None else ["text"],
                "output": ["text"],
            },
            "limit": {"context": defaults["ctx_size"], "output": defaults["output"]},
        })
        existing_paths[key] = name
        added.append(name)
        report["added"].append(name)

    available = _available(preset)
    startup = next((n for n in available if preset.getint(n, "load-on-startup", fallback=0)), None)
    if added and startup is None:
        capable = [n for n in added if catalog.get(n, {}).get("capabilities", {}).get("tools")]
        startup = (capable or added)[0]
        for section in preset.sections():
            if section != "*" and preset.has_option(section, "load-on-startup"):
                preset.remove_option(section, "load-on-startup")
        preset.set(startup, "load-on-startup", "1")
    current = str(config.get("model", "")).split("/", 1)[-1]
    if available and current not in available:
        capable = [n for n in available if catalog.get(n, {}).get("capabilities", {}).get("tools")]
        config["model"] = "paiesta-local/" + (startup or (capable or available)[0])

    if added or report["vision_updated"]:
        with ini_path.open("w", encoding="utf-8") as stream:
            preset.write(stream, space_around_delimiters=True)
        if has_client:
            cfg_path.write_bytes((json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    report["startup"] = startup
    report["model"] = config.get("model")
    return report


def main():
    parser = argparse.ArgumentParser(description="Scan the Paiesta local model inbox")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--folder", type=Path, default=None)
    parser.add_argument("--copy", action="store_true")
    args = parser.parse_args()
    print(json.dumps(scan(args.root, args.folder, args.copy), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - surfaced to the PowerShell/Qt caller
        print(str(exc), file=sys.stderr)
        sys.exit(1)

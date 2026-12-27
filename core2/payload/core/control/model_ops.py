"""CLI used by the Control Center's Models tab to browse/download a GGUF from
HuggingFace. Thin wrapper over runtime_download.py; no new network logic and
no third-party dependencies, so it runs under any Paiesta-shipped venv's
python.exe. Always prints exactly one JSON object to stdout and exits 0 on
success; any failure raises, prints to stderr, and exits non-zero — the same
contract Tasks.ps1 already relies on for scheduler.py, so Control.ps1 reuses
the identical async Start-Process + poll-for-exit pattern for this file.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # installed root ($root)
from runtime_download import list_model_files, find_mmproj_files, download_model  # noqa: E402


def cmd_list_files(args):
    revision, files = list_model_files(args.repo)
    print(json.dumps({'repo': args.repo, 'revision': revision, 'files': files}))


def cmd_list_mmproj(args):
    revision, files = find_mmproj_files(args.repo)
    print(json.dumps({'repo': args.repo, 'revision': revision, 'files': files}))


def cmd_download(args):
    path, meta = download_model(Path(args.cache), args.repo, args.file,
                                revision=args.revision, size=args.size, digest=args.digest)
    print(json.dumps({'path': str(path), 'metadata': meta}))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)

    p_list = sub.add_parser('list-files')
    p_list.add_argument('repo')
    p_list.set_defaults(func=cmd_list_files)

    p_mmproj = sub.add_parser('list-mmproj')
    p_mmproj.add_argument('repo')
    p_mmproj.set_defaults(func=cmd_list_mmproj)

    p_dl = sub.add_parser('download')
    p_dl.add_argument('repo')
    p_dl.add_argument('file')
    p_dl.add_argument('cache')
    p_dl.add_argument('--revision', default=None)
    p_dl.add_argument('--size', type=int, default=None)
    p_dl.add_argument('--sha256', dest='digest', default=None)
    p_dl.set_defaults(func=cmd_download)

    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - surfaced to the PowerShell caller as-is
        print(str(exc), file=sys.stderr)
        sys.exit(1)

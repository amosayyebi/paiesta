"""Conservative MCP file policy; not an OS sandbox."""
import pathlib, os, stat, re

def _validate_raw(path):
    raw = pathlib.Path(path)
    for part in raw.parts[1:] if raw.anchor else raw.parts:
        if part in ('.', '..'):
            continue
        if (':' in part or part.endswith((' ', '.')) or
            re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?', part) or
            (hasattr(os.path, 'isreserved') and os.path.isreserved(part))):
            raise ValueError('Unsafe path component')


def guarded(candidate, roots, *, allow_root=True):
    _validate_raw(candidate)
    p = pathlib.Path(os.path.abspath(candidate))
    _validate_raw(p)
    roots = [pathlib.Path(os.path.abspath(r)) for r in roots]
    if not any((allow_root and p == r) or r in p.parents for r in roots):
        raise ValueError('Path outside approved folders')
    for part in p.parts[1:]:
        if ':' in part or part.endswith((' ', '.')) or re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?', part):
            raise ValueError('Unsafe path component')
        if part.casefold() in {'.ssh','.aws','.azure','.gnupg','.config','.kube','.git','appdata'} or part.casefold().startswith('.env'):
            raise ValueError('Sensitive path blocked')
    for item in reversed((p, *p.parents)):
        try: s = item.lstat()
        except FileNotFoundError: continue
        if stat.S_ISLNK(s.st_mode) or getattr(s, 'st_file_attributes', 0) & 0x400:
            raise ValueError('Symlink or reparse point blocked')
        if stat.S_ISREG(s.st_mode) and s.st_nlink > 1:
            raise ValueError('Hard-linked file blocked')
    if p.resolve(strict=False) != p:
        raise ValueError('Unexpected resolved path')
    return p

"""The project's working files: one definition of what counts, shared by QA bindings,
snapshots, deliveries, program runs, the code workspace and the team's file tools."""
import hashlib
import json
import os
import posixpath
import re
from pathlib import Path

# Saved, read-only copies that run as their own sites (never part of the working tree).
SNAPSHOT_DIRS = ('accepted-builds', 'approved-designs')
# Folders the team never edits: snapshots and the customer's attachments.
RUN_OUTPUT = 'run-output'   # files a program run wrote and the team asked to keep (run_program save_files): opened, never edited
RESERVED_DIRS = SNAPSHOT_DIRS + ('dossier', RUN_OUTPUT)
DEPENDENCY_DIRS = ('node_modules',)


def iter_working_files(root, skip=RESERVED_DIRS, prune=()):
    """Yield (relative posix path, Path) for regular, non-hidden files under `root`.

    Top-level folders in `skip` are left out entirely; folders named in `prune` are
    left out at any depth. Symlinks are never followed."""
    root = Path(root).resolve()
    for folder, dirs, names in os.walk(root):
        rel = Path(folder).relative_to(root)
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d not in prune and not (rel == Path('.') and d in skip)
                         and not os.path.islink(os.path.join(folder, d)))
        for name in sorted(names):
            p = Path(folder) / name
            if name.startswith('.') or p.is_symlink() or not p.is_file(): continue
            yield (rel / name).as_posix(), p


LISTING_CHARS = 8_000


def file_listing(paths, directory='', start_index=0):
    """Small trees keep the original JSON list. Expand a large one by folder, then by page.

    Only filter the original traversal. The caller's directory is never used as a path on disk.
    """
    if not isinstance(directory, str) or directory.startswith('/'):
        raise ValueError('Choose a directory from list_files, relative to the project.')
    directory = directory.rstrip('/')
    if directory and any(part in ('', '.', '..') for part in directory.split('/')):
        raise ValueError('Choose a directory from list_files, relative to the project.')
    if type(start_index) is not int or start_index < 0:
        raise ValueError('Use the next_start_index returned by list_files.')
    prefix = directory + '/' if directory else ''
    files = [p for p in paths if p.startswith(prefix)]
    if len(files) <= LISTING_CHARS // 4 and len(json.dumps(files)) <= LISTING_CHARS:
        if start_index > len(files): raise ValueError('The file list changed. Start again at index 0.')
        return json.dumps(files[start_index:])

    def index(collapse=None):
        rows, folders = [], {}
        for path in files:
            first, slash, _ = path[len(prefix):].partition('/')
            if slash and (collapse is None or first in collapse):
                key = prefix + first
                folders[key] = folders.get(key, 0) + 1
            else:
                rows.append(path)
        return [dict(directory=name, files=count) for name, count in sorted(folders.items())] + rows

    # A long history of saved builds must not displace a small working tree.
    entries = index(SNAPSHOT_DIRS + (RUN_OUTPUT,) + DEPENDENCY_DIRS) if not directory else None
    if entries is None or len(entries) > LISTING_CHARS // 4 or len(json.dumps(entries)) > LISTING_CHARS:
        entries = index()
    if start_index > len(entries): raise ValueError('The file list changed. Start again at index 0.')
    page, used = [], 0
    for i in range(start_index, len(entries)):
        size = len(json.dumps(entries[i])) + 2
        if page and used + size > LISTING_CHARS: break
        page.append(entries[i])
        used += size
    end = start_index + len(page)
    return json.dumps(dict(total_files=len(files), entries=page,
                           next_start_index=end if end < len(entries) else None,
                           access='Strings are project paths. Expand a folder with list_files(directory=NAME). '
                                  'For another page, repeat this directory with start_index=next_start_index.'))


def manifest(root, **kwargs):
    """Content hashes of the working files under `root`."""
    return {rel: hashlib.sha256(p.read_bytes()).hexdigest() for rel, p in iter_working_files(root, **kwargs)}


def working_file(root, rel):
    """The Path of `rel` when it is a working file of `root` (what `manifest` would list), else None: missing, hidden,
    a symlink or under one, in a reserved folder, or outside the tree."""
    parts = Path(str(rel or '')).parts
    if not parts or Path(str(rel)).is_absolute() or parts[0] in RESERVED_DIRS or any(p.startswith('.') or p == '..' for p in parts): return None
    path = Path(root).resolve()
    for part in parts:
        path = path / part
        if os.path.islink(path): return None
    return path if path.is_file() else None


def working_digest(root, rel):
    """The manifest digest of one working file, or None when `rel` is not a working file of `root`: the same file
    `manifest` would hash, read alone."""
    path = working_file(root, rel)
    try: return hashlib.sha256(path.read_bytes()).hexdigest() if path else None
    except OSError: return None


def bound_unchanged(bound, current):
    """True when every file a verdict is bound to (`bound`: {path: digest}) still has that digest in `current`
    ({path: digest}, a manifest or a narrower one); a bound file that is gone has changed."""
    return all(current.get(rel) == digest for rel, digest in (bound or {}).items())


# What a published page or program loads (0320): the files its entry names, followed through the files they name.
REFERENCE_SUFFIXES = ('.html', '.htm', '.js', '.mjs', '.cjs', '.jsx', '.ts', '.tsx', '.css', '.json', '.svg', '.py', '.webmanifest')
REFERENCE_SCAN_BYTES = 1_000_000   # a larger file is bound, not scanned
REFERENCE_LIMIT = 400              # files one closure follows
_QUOTED = re.compile(r'''"([^"\n]{1,300})"|'([^'\n]{1,300})'|`([^`\n$]{1,300})`|url\(\s*([^)'"\s]{1,300})\s*\)|\b(?:src|href|data|poster)\s*=\s*([^\s"'`>]{1,300})''')
_PY_IMPORT = re.compile(r'^[ \t]*(?:from[ \t]+(\.*[\w.]*)[ \t]+import[ \t]+\(?([\w*, \t]+)|import[ \t]+([\w., \t]+))', re.M)
_SCHEME = re.compile(r'^[a-zA-Z][\w+.-]*:|^//')
_SCRIPT_SUFFIXES = ('.js', '.mjs', '.cjs', '.jsx', '.ts', '.tsx', '.html', '.htm')


def _names(rel, path, cache):
    """(strings, python modules) a file names, cached by modification time and size."""
    try: st = path.stat()
    except OSError: return (), ()
    key = (st.st_mtime_ns, st.st_size)
    hit = cache.get(rel) if cache is not None else None
    if hit and hit[0] == key: return hit[1]
    strings, modules = [], []
    if st.st_size <= REFERENCE_SCAN_BYTES:
        try: text = path.read_bytes().decode('utf-8', errors='ignore')
        except OSError: text = ''
        strings = list(dict.fromkeys(next(g for g in m.groups() if g) for m in _QUOTED.finditer(text)))
        if rel.endswith('.py'):
            for frm, names, plain in _PY_IMPORT.findall(text):
                if plain: modules += [(n.split()[0], ()) for n in plain.split(',') if n.strip()]
                else: modules.append((frm, tuple(n.strip() for n in names.split(',') if n.strip() and n.strip() != '*')))
    value = (tuple(strings), tuple(modules))
    if cache is not None: cache[rel] = (key, value)
    return value


def _candidates(rel, name, bases):
    """Working-tree paths a string in `rel` may name, relative to the file's folder, each entry's folder and the root."""
    name = name.split('?', 1)[0].split('#', 1)[0].strip()
    if not name or _SCHEME.match(name) or any(c in name for c in ' \t*{}<>|') or name in ('.', '/'): return []
    if name.startswith('/'): found = [name.lstrip('/')]
    else: found = [posixpath.normpath(posixpath.join(base, name)) for base in [posixpath.dirname(rel)] + list(bases)]
    out = []
    for c in found:
        if c.startswith('../') or c in ('..', '.'): continue
        out.append(c)
        if rel.endswith(_SCRIPT_SUFFIXES) and not posixpath.splitext(c)[1]:   # import './util' loads util.js
            out += [c + s for s in ('.js', '.mjs', '.ts', '.jsx', '.tsx')] + [c + '/index.js']
    return out


def _modules(rel, modules):
    """Working-tree paths of the Python modules a file imports (relative to its folder and to the root)."""
    here = posixpath.dirname(rel); out = []
    for module, names in modules:
        dots = len(module) - len(module.lstrip('.'))
        bases = [posixpath.normpath(posixpath.join(here, *(['..'] * (dots - 1))))] if dots else [here, '']
        stem = module.lstrip('.').replace('.', '/')
        for base in bases:
            for target in [stem] + [posixpath.join(stem, n) for n in names]:
                if not target: continue
                path = posixpath.normpath(posixpath.join(base, target))
                out += [path + '.py', path + '/__init__.py']
    return out


def references(root, paths, cache=None, limit=REFERENCE_LIMIT):
    """The working files that `paths` load, followed transitively (0320): every quoted string, url(...) and unquoted
    src/href that names a working file (relative to the naming file's folder, to the folder of each starting file, or
    to the root for '/…'; './util' also as util.js and friends), and the Python modules a .py file imports. Only files
    that exist count; `paths` themselves are not returned unless another file names them. `cache` keeps each file's
    names by modification time and size."""
    root = Path(root).resolve()
    starts = [str(p) for p in paths if working_file(root, p)]
    bases = list(dict.fromkeys(posixpath.dirname(p) for p in starts))
    seen, found, queue = set(starts), [], list(starts)
    while queue and len(seen) < limit:
        rel = queue.pop(0)
        if not rel.lower().endswith(REFERENCE_SUFFIXES): continue
        strings, modules = _names(rel, root / rel, cache)
        for c in [c for s in strings for c in _candidates(rel, s, bases)] + _modules(rel, modules):
            if c in seen or not working_file(root, c): continue
            seen.add(c); found.append(c); queue.append(c)
            if len(seen) >= limit: break
    return found

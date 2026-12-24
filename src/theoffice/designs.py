"""What the left wall pins in its Designs section: `state.designs`, rebuilt on every poll of the office state.

A design is one of the designer's tasks (any state but cancelled), an approved design snapshot, or the designer's
work outside any task. Its visuals are the files that work created or changed, wherever they live in the workspace,
never the files it only read or looked at (`read_file`, `render_file`):

- a task: the files its runs wrote or edited (the task's `evidence` entries of kind `file`, which `write_file` and
  `edit_file` append only after a verified write), and the page it published (`preview`) when it wrote that page or
  no task wrote it at all; a page another task wrote (the product's `index.html` she published to show her audit) is
  that task's work, not hers;
- an approved snapshot (`approved-designs/<folder>`, the frozen copy of the working tree that a `design_contract`
  references): the files its design task wrote as they are inside the copy, and the approved page; a snapshot whose
  task recorded no such file shows the pictures of the approved page's folder;
- the designer's runs without a task (a message she answered, a consultation): the files they wrote or edited, read
  from the run traces (a `write_file`/`edit_file` call whose result is not an error), less the files a task of hers
  already shows.

One file, one design (0290): a file several of her tasks wrote is shown only by the latest of them that wrote it (by
its latest write; a page her tasks only published goes to the latest task that published it); earlier tasks lose it,
and a task left with no file is not on the wall. Visuals are images, HTML pages and Markdown documents; code, styles
and data are not, and a file that no longer exists is left out. A page carries the office's latest picture of it
(`render_file`, from any task's evidence) when the design wrote that page and the picture is not older than the file.
A task whose current version is approved shows once, as its snapshot.

Each entry: {id, task_id, version, title, approved, state, presentation, images, files: [{path, kind, changed_at
[, render]}], previous_files, status, status_reason, status_at, status_by}. `files` is newest first (`changed_at`: the last time the design's own work wrote the file, else the
file's modification time); `images` lists every image of `files`, in that order; `presentation` is the main page:
`design/presentation.html`, else the published page, else the first page. Approved snapshots come first (newest
first), then the other designs by their latest change (of the files they show or showed).

Polled every second: a task's files are re-read only when its evidence grows or its preview changes, a run's only
when its trace grows, a snapshot's only when its task's files change (the copy never changes); each poll only checks
that the files still exist and when they last changed.

The lifecycle (0310). Every design has a `status`, with `status_reason`, `status_at` (ISO time, None while current and
never changed) and `status_by` (who: 'Ada', 'Theo', 'You', or 'Office' for what the office works out):

- `current`: on the wall (the default; an approved design stays current until something below happens to it);
- `superseded`: every file it showed now belongs to a newer design. Each live file belongs to its latest claim: a
  task's write of it, a customer acceptance of a design that delivers it (`design_contract.approved_at`, else the
  snapshot folder's time), or the customer restoring a superseded design (`reclaim`). So a newer task that writes the
  same path, or an accepted design that delivers it, takes the file; a design left with none is superseded, naming
  what replaced it. An approved snapshot (a frozen copy, its own files) is superseded only when later acceptances
  deliver every file it delivers (a newer approved version of the same work); a task whose own approval took all its
  files is that snapshot and is not listed twice;
- `retired`: Ada or Theo retired it with a reason (`retire_design`), or retired every one of its files;
- `rejected`: the customer requested changes on it (an Ada task in Review).

A retirement or a rejection holds until the design's own work writes a file again (a new version of the work) or the
customer restores it. Records are kept in `project['design_status']` by key: 'task:<id>' (a task's live design),
'approved:<snapshot folder>' (an approved snapshot), 'outside' (her work outside tasks) and 'path:<path>' (one file):
{status: 'retired'|'rejected'|'current', reason, at, by[, reclaim]}; 'current' is a restore. A file retired on its own
leaves its design's `files` for `previous_files` until it is written again or restored. Each entry also carries `id`
(its key) and `previous_files`: [{path, kind, changed_at, status ('superseded'|'retired'), status_reason, status_at,
status_by[, by_task]}], the files that left it, which exist. The wall shows only current designs (`on_wall`)."""
import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from theoffice.workfiles import RESERVED_DIRS

DESIGNER = 'Ada'
SNAPSHOTS = 'approved-designs'
PRESENTATION = 'design/presentation.html'
IMAGE_SUFFIXES = ('.svg', '.png', '.jpg', '.jpeg', '.webp')
KINDS = {**{s: 'image' for s in IMAGE_SUFFIXES}, '.html': 'page', '.htm': 'page', '.md': 'document', '.markdown': 'document'}
FILE_TOOLS = ('write_file', 'edit_file')
RENDER = re.compile(r'\.qa/(renders/[a-f0-9]{40}\.png)')
FOLDER_LIMIT = 200
STATUSES = ('current', 'superseded', 'retired', 'rejected')
REVIEW_WORDS = re.compile(r'\b(review|clean|tidy|obsolete|outdated|old|older|deprecat\w*|retire\w*|prune|declutter|sort out|remove)\b', re.I)
NOTE_LIMIT = 15   # designs named in a review note; the rest are counted


def visual_kind(path):
    """'image', 'page' or 'document' for a visual file, else None (code, styles, data, anything else)."""
    return KINDS.get(PurePosixPath(str(path)).suffix.lower())


def working_path(raw):
    """A working-tree path as the file tools take it ('assets/hero.svg'), or None when it is absolute, hidden,
    leaves the project or lies in a saved snapshot."""
    parts = PurePosixPath(str(raw or '')).parts
    if not parts or parts[0] == '/' or any(p.startswith('.') for p in parts) or parts[0] in RESERVED_DIRS: return None
    return '/'.join(parts)


def _iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec='seconds')


def _file(workspace, rel):
    """The file's stat when `rel` is a regular file (never through a symlink), else None."""
    try: st = os.lstat(Path(workspace) / rel)
    except OSError: return None
    return st if stat.S_ISREG(st.st_mode) else None


def _task_files(t, cache):
    """({path: latest time the task's runs wrote it} for the visual files it wrote or edited, its published page or
    None). Only written files: a file the task read or rendered is not in its evidence of kind `file`."""
    evidence = t.get('evidence') or []
    key = (len(evidence), str(t.get('preview') or ''))
    hit = cache.get(t['id'])
    if hit and hit[0] == key: return hit[1]
    files = {}
    for e in evidence:
        rel = working_path(e.get('path')) if e.get('kind') == 'file' else None
        if rel and visual_kind(rel): files[rel] = max(files.get(rel, ''), str(e.get('time') or ''))
    preview = working_path(t.get('preview'))
    if preview and visual_kind(preview) != 'page': preview = None
    cache[t['id']] = (key, (files, preview))
    return files, preview


def _written(tasks, cache):
    """Every working path some task's runs wrote or edited, whoever owns the task."""
    key = tuple((t['id'], len(t.get('evidence') or [])) for t in tasks)
    if cache.get('key') == key: return cache['value']
    written = {rel for t in tasks for e in t.get('evidence') or [] if e.get('kind') == 'file' for rel in [working_path(e.get('path'))] if rel}
    cache.update(key=key, value=written)
    return written


def _run_files(run, cache):
    """{path: latest time} for the visual files a run wrote or edited, from its trace."""
    trace = run.get('trace') or []
    hit = cache.get(run.get('id'))
    if hit and hit[0] == len(trace): return hit[1]
    calls, files = {}, {}
    for e in trace:
        if e.get('kind') == 'tool_call' and e.get('name') in FILE_TOOLS: calls[e.get('tool_call_id')] = e
        elif e.get('kind') == 'tool_result' and e.get('tool_call_id') in calls:
            call = calls.pop(e['tool_call_id'])
            if str(e.get('text', '')).startswith('ERROR:') or not isinstance(call.get('arguments'), dict): continue
            rel = working_path(call['arguments'].get('path'))
            if rel and visual_kind(rel): files[rel] = max(files.get(rel, ''), str(e.get('time') or ''))
    cache[run.get('id')] = (len(trace), files)
    return files


def _renders(tasks, cache):
    """{page path: (time, 'renders/<sha1>.png')}: the latest picture `render_file` took of each page."""
    key = tuple((t['id'], len(t.get('evidence') or [])) for t in tasks)
    if cache.get('key') == key: return cache['value']
    latest = {}
    for t in tasks:
        for e in t.get('evidence') or []:
            image = RENDER.fullmatch(str(e.get('image', ''))) if e.get('kind') == 'render' else None
            path, time = str(e.get('path', '')), str(e.get('time') or '')
            if image and visual_kind(path) == 'page' and time >= latest.get(path, ('',))[0]: latest[path] = (time, image.group(1))
    cache.update(key=key, value=latest)
    return latest


def _folder_images(workspace, folder):
    """The pictures under a snapshot folder (no hidden files, no symlinks): the rule for snapshots whose task recorded
    no visual file."""
    found = []
    for current, dirs, names in os.walk(Path(workspace) / folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and not os.path.islink(os.path.join(current, d)))
        for name in sorted(names):
            rel = (Path(current) / name).relative_to(workspace).as_posix()
            if not name.startswith('.') and visual_kind(name) == 'image' and _file(workspace, rel): found.append(rel)
            if len(found) >= FOLDER_LIMIT: return found
    return found


def _entries(workspace, files, renders, written, source=lambda rel: rel):
    """The files that exist, as {path, kind, changed_at[, render]}, newest first. `source` maps a path to the live
    path its renders were taken of; a page carries a render only when the design wrote it (`written`, live paths)."""
    out = []
    for rel, time in sorted(files.items()):
        st = _file(workspace, rel)
        if not st: continue
        kind, modified = visual_kind(rel), _iso(st.st_mtime)
        entry = dict(path=rel, kind=kind, changed_at=time or modified)
        picture = renders.get(source(rel)) if kind == 'page' and source(rel) in written else None
        if picture and picture[0] >= modified and _file(workspace, '.qa/' + picture[1]): entry['render'] = picture[1]
        out.append(entry)
    out.sort(key=lambda f: f['changed_at'], reverse=True)
    return out


def _design(t, files, approved, presentation, preview, version=None, title=None, key=None):
    pages = [f['path'] for f in files if f['kind'] == 'page']
    main = presentation if presentation in pages else preview if preview in pages else pages[0] if pages else None
    return dict(id=key, task_id=t['id'] if t else None, version=t['version'] if t and version is None else version, title=title or t['title'],
                approved=approved, state=t['state'] if t else None, presentation=main,
                images=[f['path'] for f in files if f['kind'] == 'image'], files=files, previous_files=[],
                status='current', status_reason='', status_at=None, status_by=None)


def _label(design):
    """How a reason names a design: '#20 “HUD specimen”', 'the approved design #7 v2 “Look”'."""
    title = f'“{design["title"]}”'
    if design['approved']: return f'the approved design #{design["task_id"]} v{design["version"]} {title}' if design['task_id'] is not None else f'the approved design {title}'
    return f'#{design["task_id"]} {title}' if design['task_id'] is not None else title


def _names(paths):
    paths = sorted(paths)
    return paths[0] if len(paths) == 1 else f'{paths[0]} and {len(paths) - 1} other file{"s" if len(paths) > 2 else ""}'


def _restored(record):
    return bool(record) and record.get('status') == 'current'


def _holds(record, since):
    """A retirement or rejection record still applies: nothing the design wrote is newer than it."""
    return bool(record) and record.get('status') in ('retired', 'rejected') and str(record.get('at') or '') >= since


def _previous(workspace, path, time, status, reason, at, by, by_task=None):
    st = _file(workspace, path)
    if not st: return None
    entry = dict(path=path, kind=visual_kind(path), changed_at=time or _iso(st.st_mtime), status=status, status_reason=reason, status_at=at, status_by=by)
    if by_task is not None: entry['by_task'] = by_task
    return entry


def _settle(entry, record, since, superseded='', forced=None):
    """Sets the design's status, in this order: its own retirement or rejection while it holds; `forced` (an approved
    snapshot that later acceptances replaced: (reason, at)); a design with no file left, by the latest of its files'
    departures (`superseded` is the reason naming what replaced them); else current, saying so when it was restored."""
    entry['previous_files'] = sorted((f for f in entry['previous_files'] if f), key=lambda f: f['changed_at'], reverse=True)
    if _holds(record, since):
        entry.update(status=record['status'], status_reason=str(record.get('reason') or ''), status_at=record.get('at'), status_by=record.get('by'))
    elif forced:
        entry.update(status='superseded', status_reason=forced[0], status_at=forced[1], status_by='Office')
    elif not entry['files'] and entry['previous_files']:
        last = max(entry['previous_files'], key=lambda f: str(f['status_at'] or ''))
        if last['status'] == 'superseded':
            entry.update(status='superseded', status_reason=superseded, status_by='Office',
                         status_at=max(str(f['status_at'] or '') for f in entry['previous_files'] if f['status'] == 'superseded'))
        else:
            many = len(entry['previous_files']) > 1
            entry.update(status='retired', status_at=last['status_at'], status_by=last['status_by'],
                         status_reason=f'{last["path"]}: {last["status_reason"]}' if many else last['status_reason'])
    elif _restored(record):
        entry.update(status_reason=str(record.get('reason') or 'Restored by the customer'), status_at=record.get('at'), status_by=record.get('by'))
    return entry


# How a newer claim took a file, for the reasons: (one file, several files).
TAKEN = {0: ('wrote it again', 'wrote {} again'), 1: ('delivers it', 'delivers {}'), 2: ('was restored with it', 'was restored with {}')}


def _replaced(groups):
    """'Replaced by #20 “HUD specimen”, which wrote design/dragon-specimen.html again' for {(label, rank): [paths]}."""
    return '; '.join(f'Replaced by {label}, which {TAKEN[rank][1].format(_names(paths))}' for (label, rank), paths in groups.items())


def _file_retirements(workspace, held, statuses):
    """(kept {path: time}, [previous file]) for the files of a design: a file retired on its own after the design last
    wrote it leaves the design."""
    kept, retired = {}, []
    for rel, time in held.items():
        record = statuses.get('path:' + rel)
        if _holds(record, time): retired.append(_previous(workspace, rel, time, 'retired', str(record.get('reason') or ''), record.get('at'), record.get('by')))
        else: kept[rel] = time
    return kept, retired


def on_wall(designs):
    """The designs the wall hangs: the current ones (the browser filters `state.designs` the same way)."""
    return [d for d in designs if d['status'] == 'current']


def asks_review(text):
    """Whether a customer's message asks to review the designs (clean up, retire the old ones…)."""
    text = str(text or '')
    return bool(re.search(r'\bdesigns?\b', text, re.I)) and bool(REVIEW_WORDS.search(text))


def review_note(designs):
    """The designs on the wall and how to retire an obsolete one: for Theo's board audit and for Ada or Theo when the
    customer asks to review the designs. Empty when nothing is on the wall."""
    current = on_wall(designs)
    if not current: return ''
    def name(d):
        if d['task_id'] is None: return f'{d["title"]} (retire its prints by path)'
        return f'#{d["task_id"]} “{d["title"]}” ({"approved v" + str(d["version"]) if d["approved"] else d["state"] or "proposal"})'
    shown = current[:NOTE_LIMIT]
    listed = '; '.join(f'{name(d)}: {", ".join(f["path"] for f in d["files"][:4])}{" …" if len(d["files"]) > 4 else ""}' for d in shown)
    more = f'; and {len(current) - len(shown)} more' if len(current) > len(shown) else ''
    previous = len(designs) - len(current)
    return (f'Designs on the wall: {listed}{more}.'
            + (f' {previous} earlier design{"s are" if previous > 1 else " is"} already off the wall (superseded, retired or rejected).' if previous else '')
            + ' Retire each design on the wall that is obsolete (an earlier take a later design replaced, a study or audit whose purpose is served, '
              'a direction the customer moved away from) with retire_design(task_id=N, reason="…"), or one print with retire_design(path="…", reason="…"): '
              'it leaves the wall and the customer reads your reason under Previous designs and can restore it. Keep what the product still uses.')


def wall_designs(workspace, tasks, runs, cache, statuses, designer=DESIGNER):
    """state.designs for the project at `workspace` (see the module docstring). `cache` is kept by the caller
    between polls; it is reset when the workspace changes. `statuses` is the room's `project['design_status']`."""
    workspace = Path(workspace)
    if cache.get('workspace') != str(workspace):
        cache.clear(); cache.update(workspace=str(workspace), tasks={}, runs={}, approved={}, renders={}, written={})
    by_id = {t['id']: t for t in tasks}
    renders = _renders(tasks, cache['renders'])
    approved, shown = [], set()
    for t in tasks:
        contract = t.get('design_contract') or {}
        parts = PurePosixPath(str(contract.get('preview') or '')).parts
        if len(parts) < 3 or parts[0] != SNAPSHOTS: continue
        root = f'{SNAPSHOTS}/{parts[1]}'
        if root in {a['root'] for a in approved}: continue
        try: made = os.lstat(workspace / root)
        except OSError: continue
        if not stat.S_ISDIR(made.st_mode): continue
        design = by_id.get(contract.get('task_id'))
        source = _task_files(design, cache['tasks'])[0] if design else {}
        key = tuple(sorted(source.items()))
        hit = cache['approved'].get(root)
        if not hit or hit[0] != key:
            # The copy never changes: which of the task's files it holds is worked out once per change of that list.
            inside = {f'{root}/{rel}': time for rel, time in source.items() if _file(workspace, f'{root}/{rel}')}
            if not source:
                entry = PurePosixPath(*parts[2:])
                folder = PurePosixPath(root, 'design' if entry.parts[0] == 'design' else entry.parent).as_posix()
                inside = {rel: '' for rel in _folder_images(workspace, folder)}
            inside.setdefault('/'.join(parts), '')
            hit = cache['approved'][root] = (key, inside)
        held, retired = _file_retirements(workspace, hit[1], statuses)
        files = _entries(workspace, held, renders, set(source), source=lambda rel: rel[len(root) + 1:])
        if not files and not any(retired): continue
        entry = _design(design, files, True, f'{root}/{PRESENTATION}', '/'.join(parts), version=contract.get('version'),
                        title=None if design else 'Approved design', key=f'approved:{root}')
        if not design: entry['task_id'] = contract.get('task_id')
        entry['previous_files'] = retired
        # The live files it delivers (its copy's paths without the folder), and when the customer accepted it.
        delivered = {rel[len(root) + 1:] for rel in hit[1] if _file(workspace, rel)}
        approved.append(dict(root=root, mtime=made.st_mtime, at=str(contract.get('approved_at') or _iso(made.st_mtime)), entry=entry, delivered=delivered))
        shown.add((contract.get('task_id'), contract.get('version')))
    approved.sort(key=lambda a: (a['mtime'], a['root']), reverse=True)
    # An approved snapshot is replaced only when later acceptances deliver every file it delivers.
    for a in approved:
        record = statuses.get(a['entry']['id'])
        since = max(a['at'], str(record.get('at') or '')) if _restored(record) else a['at']
        groups, at, covered = {}, '', bool(a['delivered'])
        for rel in a['delivered']:
            newer = max((b for b in approved if b is not a and rel in b['delivered'] and b['at'] > since), key=lambda b: (b['at'], b['root']), default=None)
            if not newer: covered = False; break
            groups.setdefault((_label(newer['entry']), 1), []).append(rel); at = max(at, newer['at'])
        _settle(a['entry'], record, '', forced=(_replaced(groups), at) if covered else None)
    # Her tasks' visuals: what each wrote, and the page it published when it wrote that page or no task wrote it.
    written, mine = _written(tasks, cache['written']), []
    for t in tasks:
        if t.get('owner') != designer or t.get('state') == 'cancelled': continue
        files, preview = _task_files(t, cache['tasks'])
        visuals = dict(files)
        if preview and preview not in visuals and preview not in written: visuals[preview] = ''
        mine.append((t, visuals, files, preview))
    # One file, one design: each live file belongs to its latest claim (time, rank, tiebreak, owner): a write by one of her
    # tasks (a page only published counts from the start, the later task first), the customer's acceptance of a design
    # that delivers it, or the customer restoring a superseded design.
    claims = {}
    def claim(rel, *value):
        if rel not in claims or value[:3] > claims[rel][:3]: claims[rel] = value
    for t, visuals, _, _ in mine:
        for rel, time in visuals.items(): claim(rel, time, 0, t['id'], ('task', t['id']))
        record = statuses.get(f'task:{t["id"]}')
        if _restored(record) and record.get('reclaim'):
            for rel in visuals: claim(rel, str(record.get('at') or ''), 2, t['id'], ('task', t['id']))
    for a in approved:
        for rel in a['delivered']: claim(rel, a['at'], 1, 0, ('approved', a['root']))
    entries_by_root = {a['root']: a['entry'] for a in approved}
    def taker(owner):
        if owner[0] == 'approved': return _label(entries_by_root[owner[1]]), entries_by_root[owner[1]]['task_id']
        other = by_id[owner[1]]
        return f'#{other["id"]} “{other["title"]}”', other['id']
    others = []
    for t, visuals, files, preview in mine:
        if (t['id'], t.get('version')) in shown: continue   # the task's current version is approved: its snapshot shows it
        own, groups, lost = ('task', t['id']), {}, []
        held = {rel: time for rel, time in visuals.items() if claims[rel][3] == own}
        for rel in sorted(set(visuals) - set(held)):
            time, rank, _, owner = claims[rel]
            label, by_task = taker(owner)
            previous = _previous(workspace, rel, visuals[rel], 'superseded', f'Replaced by {label}, which {TAKEN[rank][0]}', time, 'Office', by_task=by_task)
            if not previous: continue
            lost.append((previous, owner))
            groups.setdefault((label, rank), []).append(rel)
        kept, retired = _file_retirements(workspace, held, statuses)
        entries = _entries(workspace, kept, renders, set(files))
        if not entries and not any(retired):
            # Nothing of its own left: listed as superseded, unless its own approval took everything (it is that snapshot).
            if not lost or all(owner[0] == 'approved' and entries_by_root[owner[1]]['task_id'] == t['id'] for _, owner in lost): continue
        entry = _design(t, entries, False, PRESENTATION, preview, key=f'task:{t["id"]}')
        entry['previous_files'] = [p for p, _ in lost] + retired
        others.append(_settle(entry, statuses.get(entry['id']), max(files.values(), default=''), superseded=_replaced(groups)))
    # The designer's work outside any task: what she wrote while answering a message or a consultation.
    loose, claimed = {}, {rel for _, visuals, _, _ in mine for rel in visuals}
    for run in runs.values():
        if run.get('agent') != designer or run.get('task_id'): continue
        for rel, time in _run_files(run, cache['runs']).items():
            if rel not in claimed: loose[rel] = max(loose.get(rel, ''), time)
    kept, retired = _file_retirements(workspace, loose, statuses)
    files = _entries(workspace, kept, renders, set(loose))
    if files or any(retired):
        entry = _design(None, files, False, PRESENTATION, None, title=f'{designer}’s work outside tasks', key='outside')
        entry['previous_files'] = retired
        others.append(_settle(entry, statuses.get('outside'), max(loose.values(), default='')))
    latest = lambda d: d['files'][0]['changed_at'] if d['files'] else max(f['changed_at'] for f in d['previous_files'])
    others.sort(key=lambda d: (latest(d), d['task_id'] if d['task_id'] is not None else -1), reverse=True)
    return [a['entry'] for a in approved] + others

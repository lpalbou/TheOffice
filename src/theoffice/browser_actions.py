"""Self-healing for browser_test arguments.

Models send what they believe the schema is: JSON-encoded objects, command
strings ("count svg == 5"), invented key names (`expected_value_is`), or one
typed slot per JSON type (`expected_value_string`, `expected_value_boolean`,
…). Each of these has a single reasonable reading, so the office takes it,
says what it did (a warning in the result and a #FALLBACK event), and only
rejects what has no reading. A rejected call names the key it saw and the
exact shape to send.

An assert sent with no expected value at all (0320) is what the model means
by "look at this value": it runs as evaluate, its step carries `actual`,
`asserted: false` and a note, the call does not fail, and it never counts as
a check (not for finish_review's gates, not as a passing test for check-ins).
"""
import json
import re
import shlex

ACTIONS = ('init', 'click', 'fill', 'press', 'wait', 'visible', 'text', 'count', 'reload', 'viewport', 'media', 'hold', 'repeat', 'play', 'evaluate', 'assert', 'storage', 'visibility', 'drag', 'upload', 'download', 'print', 'listen', 'frames')
# What exercises the page (a passing QA test needs one) and what checks it (and one of these): finish_review, review_exercised, the runner.
INTERACTIONS = ('click', 'fill', 'press', 'hold', 'play', 'drag', 'upload', 'download')
CHECKS = ('text', 'count', 'visible', 'assert')
DOWNLOAD_PATH = '@download'   # upload's path for the file the latest download step captured
ACTION_ALIASES = {'type': 'fill', 'input': 'fill', 'enter': 'fill', 'tap': 'click', 'key': 'press', 'keypress': 'press', 'sleep': 'wait', 'pause': 'wait',
                  'exists': 'visible', 'present': 'visible', 'contains': 'text', 'eval': 'evaluate', 'js': 'evaluate', 'run': 'evaluate', 'script': 'evaluate',
                  'expect': 'assert', 'check': 'assert', 'equals': 'assert', 'resize': 'viewport',
                  'drag_and_drop': 'drag', 'draganddrop': 'drag', 'dnd': 'drag', 'drop': 'drag', 'attach': 'upload', 'set_input_files': 'upload', 'export': 'download'}
KEY_ALIASES = {'selector': ('target', 'css', 'element', 'locator'), 'expression': ('script', 'js', 'code', 'expr'), 'key': ('keys', 'button'), 'ms': ('timeout', 'delay', 'duration')}
# Values a model fills into slots it does not mean: one per JSON type.
FILLERS = (None, 'undefined', 'n/a', 'N/A', '', 0, [], {})
EXAMPLE = '{"action":"assert","expression":"document.title","expected":"My game"}'
UNASSERTED = 'no expected value given: evaluated, not asserted'

# What each action does and the keys it takes. This is the reference the model reads: the schema alone lists every
# key of every action in one flat object, which is how a model ends up sending reducedMotion inside an assert.
ACTION_KEYS = {
    'init': ('expression', 'JS run before the page loads (setup only); init steps come first'),
    'click': ('selector | role+name', 'click the element'),
    'fill': ('selector | role+name, value', 'type value into the field'),
    'press': ('key', 'press a keyboard key, e.g. Enter, ArrowRight'),
    'hold': ('key, ms', 'hold a key down for ms milliseconds; several keys at once joined by +, e.g. ArrowUp+Space to move while firing'),
    'repeat': ('last, times, until?', 'run the previous `last` press/hold/wait/click steps again, up to `times` rounds (max 60), until the JS expression `until` is true; '
               'fails if it never is. For playing: e.g. hold ArrowUp+Space, hold ArrowDown+Space, then {"action":"repeat","last":2,"times":40,"until":"game.boss.hp<=0"}'),
    'play': ('expression, until, ms?, times?, step?', 'play by looking: every ms (default 120) the expression about the page returns the keys to hold NOW, joined by + ("" for none), '
             'and real key events follow, until the expression `until` is true (at most `times` steps, default 1500; 300 s). Fails if it never is. This is how to finish a game or drive anything '
             'that reacts: decide from the product\'s state, e.g. {"action":"play","expression":"(()=>{const s=window.__state();return (s.player.y<s.target.y?\'ArrowDown\':\'ArrowUp\')+(Date.now()%400<200?\'+Space\':\'\')})()","until":"window.__state().screen===\'ending\'"}'
             ' With step (how the product advances its own clock, e.g. "step":"__step(30)") nothing waits: a game of ten minutes is played in seconds, by the same rules.'),
    'wait': ('ms', 'wait up to 5000 ms'),
    'visible': ('selector | role+name', 'wait until the element is visible'),
    'text': ('selector | role+name, value', 'the element text must contain value'),
    'count': ('selector, value', 'exactly value elements must match'),
    'evaluate': ('expression', 'run JS and return its value (no check)'),
    'assert': ('expression, expected', 'run JS; its value must equal expected exactly (false, 0 and null count); without expected it is only evaluated, never a check'),
    'storage': ('key, expected', 'localStorage item must equal expected'),
    'reload': ('', 'reload the page'),
    'viewport': ('width, height', 'resize the window (240–2560 × 200–1600)'),
    'media': ('reducedMotion', 'emulate prefers-reduced-motion: reduce or no-preference'),
    'listen': ('ms?', 'listen for ms (default 3000, at most 15000) to what the page\'s AudioContexts send to their outputs: contexts and their states, loudness (rms_mean, rms_max), silent_share, '
               'events (sudden loud moments: effects), fingerprint (eight geometric bands from 60 Hz to 16 kHz; two moments with the same music have close fingerprints, two stages with different music do not); '
               'how music and effects are observed, e.g. {"action":"listen","ms":4000} at the title, in play, at a boss. Media elements (an <audio> voice pool) are heard too: on http they are routed and measured; from a file origin they are not routed (opaque to Web Audio) and come back as media.audible_share (share of the window with one playing unmuted) and media.playing (source names): audible media from disk is sound, not silence'),
    'frames': ('ms?, every?', 'the eye for motion: capture frames for ms (default 3000, at most 15000), one every `every` ms (default 250, at most 60 frames), and report what moved: '
               'change_mean and change_max (share of the screen changed between frames), drift (first frame to last), moments, and the regions of a 4x4 grid that kept moving; '
               'still is true only when nothing moved or drifted anywhere; e.g. {"action":"frames","ms":4000} right after the moment that must move'),
    'print': ('', 'print the page to PDF as the Print command would (A4, the page\'s own @page size and print stylesheet): reports the PDF\'s pages and bytes and, under print media, the figures laid out; '
              'how a book, a report or a sheet is observed printed without a printer, e.g. {"action":"print"}'),
    'visibility': ('value', 'simulate the tab going hidden or visible'),
    'drag': ('selector, to, position?', 'real mouse drag onto to; position before|after|center, e.g. {"action":"drag","selector":"#c1","to":"#done li","position":"after"}'),
    'upload': ('selector, path', f'give a file input or picker button a project file, or {DOWNLOAD_PATH} for the last download, e.g. {{"action":"upload","selector":"#import","path":"{DOWNLOAD_PATH}"}}'),
    'download': ('selector | role+name, value?', 'click and capture the file; value: text it must contain; assert reads officeDownload().then(d=>d.text), e.g. {"action":"download","selector":"#export"}'),
}
KEY_USES = {
    'selector': 'CSS selector of the element (click, fill, visible, text, count, drag, upload, download; or use role+name)',
    'role': 'ARIA role of the element, with name (alternative to selector)',
    'name': 'accessible name, with role',
    'key': 'press/hold: the keyboard key (hold takes several joined by +, e.g. ArrowRight+Space); storage: the localStorage key',
    'value': 'fill: the text to type; text: expected text; count: expected number; visibility: hidden or visible',
    'expected': 'assert and storage only: the exact value the expression or item must equal (false, 0 and null count); an assert without it is only evaluated, never a check',
    'expression': 'init, evaluate, assert: the JavaScript to run in the page; play: JavaScript that returns the keys to hold now, joined by +',
    'width': 'viewport only', 'height': 'viewport only', 'ms': 'wait and hold: milliseconds; play: milliseconds between two looks (30 to 1000); listen: how long to listen (500 to 15000); frames: how long to watch (500 to 15000)',
    'reducedMotion': 'media only: reduce or no-preference',
    'last': 'repeat only: how many of the steps just before it to run again (1 to 6)', 'times': 'repeat: the most rounds to run (1 to 60); play: the most steps (up to 3000; with step up to 60000, default 20000)',
    'until': 'repeat and play: a JavaScript expression about the page; it stops when it is true',
    'step': 'play only: an expression that advances the product by its own clock, e.g. "__step(30)"; it runs after each look in place of waiting ms, so a long game is played in seconds by the same rules',
    'every': 'frames only: milliseconds between two frames (100 or more)',
    'to': 'drag only: CSS selector of the drop target',
    'position': 'drag only: before, after or center (default) of the target',
    'path': f'upload only: project-relative file, or {DOWNLOAD_PATH}',
}


def actions_reference():
    """One line per action for the tool's parameter description: action{keys}: what it does."""
    return ' '.join(f'{name}{{{keys}}}: {what}.' if keys else f'{name}: {what}.' for name, (keys, what) in ACTION_KEYS.items())


def _json_or_text(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in '\'"': return raw[1:-1]
    try: return json.loads(raw)
    except ValueError: return raw


def parse_command(text):
    """One action object from a command string, or None when the string has no reading.
    Grammar: `verb[:] rest` with rest per verb: viewport WxH; count SELECTOR [==] N; text|fill
    SELECTOR 'VALUE'; click|visible SELECTOR; press KEY; wait MS; evaluate EXPR;
    assert EXPR == JSON; reload; storage KEY [==] VALUE."""
    m = re.match(r'^\s*([a-zA-Z_]+)\s*:?\s*(.*)$', text, re.S)
    if not m: return None
    verb, rest = m.group(1).lower(), m.group(2).strip()
    verb = ACTION_ALIASES.get(verb, verb)
    if verb not in ACTIONS: return None
    if verb == 'viewport':
        size = re.match(r'^(\d+)\s*[x×,\s]\s*(\d+)$', rest)
        return dict(action='viewport', width=int(size.group(1)), height=int(size.group(2))) if size else None
    if verb in ('evaluate', 'init'): return dict(action=verb, expression=rest) if rest else None
    if verb == 'assert':
        parts = re.split(r'\s*(?:==|===|=>|->|\bis\b|\bequals\b)\s*', rest, maxsplit=1)
        return dict(action='assert', expression=parts[0].strip(), expected=_json_or_text(parts[1])) if len(parts) == 2 and parts[0].strip() else None
    if verb in ('reload', 'hold'): return dict(action=verb)
    if verb == 'wait':
        ms = re.match(r'^(\d+)\s*(ms)?$', rest)
        return dict(action='wait', ms=int(ms.group(1))) if ms else None
    if verb == 'press': return dict(action='press', key=rest.strip('\'"')) if rest else None
    if verb in ('click', 'visible'): return dict(action=verb, selector=rest.strip('\'"')) if rest else None
    if verb in ('count', 'text', 'fill', 'storage'):
        parts = re.split(r'\s*(?:==|===|=|:)\s*|\s+', rest, maxsplit=1) if verb in ('count', 'storage') else None
        if verb in ('count', 'storage'):
            if len(parts) != 2: return None
            value = _json_or_text(parts[1])
            if verb == 'count': return dict(action='count', selector=parts[0].strip('\'"'), value=value) if isinstance(value, int) else None
            return dict(action='storage', key=parts[0].strip('\'"'), expected=value)
        try: tokens = shlex.split(rest)
        except ValueError: return None
        if len(tokens) < 2: return None
        return dict(action=verb, selector=tokens[0], value=' '.join(tokens[1:]))
    if verb in ('media', 'visibility'): return dict(action=verb, value=rest) if rest else None
    return None


def _heal_keys(action, index, warnings):
    """Rename known aliases; resolve invented expected keys. Mutates and returns the action."""
    kind = action['action']
    if kind == 'drag':   # before the generic aliases, which read `target` as the selector
        for key, aliases in (('selector', ('source', 'from', 'element', 'item')), ('to', ('target', 'destination', 'onto', 'drop', 'into', 'target_selector'))):
            if key not in action:
                for alias in aliases:
                    if alias in action: action[key] = action.pop(alias); warnings.append(f'action {index}: read {alias} as {key}'); break
    if kind == 'upload' and 'path' not in action:
        for alias in ('file', 'files', 'filename', 'value'):
            if alias in action:
                value = action.pop(alias); action['path'] = value[0] if isinstance(value, list) and len(value) == 1 else value
                warnings.append(f'action {index}: read {alias} as path'); break
    for key, aliases in KEY_ALIASES.items():
        if key not in action:
            for alias in aliases:
                if alias in action: action[key] = action.pop(alias); warnings.append(f'action {index}: read {alias} as {key}'); break
    if kind in ('count', 'text', 'fill', 'media', 'visibility', 'download') and 'value' not in action:
        for alias in ('expected', 'expected_value', 'text', 'count', 'content', 'contains'):
            if alias in action: action['value'] = action.pop(alias); warnings.append(f'action {index}: read {alias} as value'); break
    if kind == 'viewport' and 'value' in action and isinstance(action['value'], str):
        size = re.match(r'^(\d+)\s*[x×,\s]\s*(\d+)$', action.pop('value').strip())
        if size: action.update(width=int(size.group(1)), height=int(size.group(2))); warnings.append(f'action {index}: read value as width×height')
    if kind in ('assert', 'storage'):
        if 'expected_value' in action:
            if 'expected' in action and json.dumps(action['expected'], sort_keys=True) != json.dumps(action['expected_value'], sort_keys=True):
                raise ValueError(f'browser_test action {index}: expected and expected_value conflict. Send only expected.')
            action['expected'] = action.pop('expected_value')
        if kind == 'assert' and 'expected' not in action:
            candidates = {k: action.pop(k) for k in list(action) if k not in ('action', 'expression') and k.lower().startswith('expect')}
            if candidates:
                meant = {}
                for key, value in candidates.items():
                    suffix = key.lower().rsplit('_', 1)[-1]
                    # `expected_value_true: true` and `expected_value_false: false` are slot names echoed as values.
                    if suffix in ('true', 'false') and value is (suffix == 'true'): continue
                    if value in FILLERS: continue
                    meant.setdefault(json.dumps(value, sort_keys=True), (key, value))
                if len(meant) == 1:
                    key, value = next(iter(meant.values())); action['expected'] = value
                    warnings.append(f'action {index}: read {key} as expected')
                elif len(meant) > 1:
                    action['expected_any'] = [value for _, value in meant.values()]
                    warnings.append(f'action {index}: several expected candidates ({", ".join(k for k, _ in meant.values())}); the assertion passes if the expression equals any of them')
                else:
                    # Only fillers: the model meant "the expression is true" in every observed case.
                    action['expected'] = True
                    warnings.append(f'action {index}: no usable value among {", ".join(candidates)}; asserting the expression is true')
    return action


def normalize_actions(actions):
    """(actions, warnings). Raises ValueError with the shape to send when an action has no reading."""
    warnings = []
    if isinstance(actions, str):
        try: actions = json.loads(actions)
        except ValueError:
            actions = [line for line in actions.splitlines() if line.strip()]
        warnings.append('decoded actions from a string')
    if isinstance(actions, dict): actions = [actions]
    if not isinstance(actions, list) or not actions or len(actions) > 30:
        raise ValueError('browser_test actions must be an array of 1 to 30 objects, e.g. [{"action":"viewport","width":960,"height":760}].')
    result = []
    for i, action in enumerate(actions, 1):
        if isinstance(action, str):
            raw = action
            try: action = json.loads(raw); warnings.append(f'action {i}: decoded a JSON-encoded object')
            except ValueError:
                action = parse_command(raw)
                if action is None:
                    raise ValueError(f'browser_test action {i} must be an object, not the string {raw[:80]!r}. Example: {EXAMPLE}.')
                warnings.append(f'action {i}: read the command string {raw[:60]!r} as {json.dumps(action)}')
        if not isinstance(action, dict):
            raise ValueError(f'browser_test action {i} must be an object. Example: {EXAMPLE}.')
        action = dict(action)
        name = action.get('action')
        if not isinstance(name, str):
            for alias in ('type', 'kind', 'op', 'step'):
                if isinstance(action.get(alias), str): name = action.pop(alias); warnings.append(f'action {i}: read {alias} as action'); break
        if not isinstance(name, str): raise ValueError(f'browser_test action {i} needs an action field. Example: {EXAMPLE}.')
        if name.lower() not in ACTIONS:
            if name.lower() in ACTION_ALIASES: warnings.append(f'action {i}: read {name} as {ACTION_ALIASES[name.lower()]}'); name = ACTION_ALIASES[name.lower()]
            else: raise ValueError(f'Unknown browser_test action {name!r}. Use one of: {", ".join(ACTIONS)}.')
        action['action'] = name.lower()
        action = _heal_keys(action, i, warnings)
        if action['action'] == 'assert' and 'expected' not in action and 'expected_any' not in action:
            if not isinstance(action.get('expression'), str) or not action['expression'].strip():
                raise ValueError(f'browser_test action {i}: assert needs expression, the page expression to check, and expected, the exact value it must equal. Example: {EXAMPLE}.')
            action['evaluate_only'] = True   # run as evaluate and reported as not asserted (0320)
        result.append(action)
    return result, warnings


def resolve_uploads(actions, project_file):
    """Each upload's path as the runner opens it: `project_file(path)` (the office's confinement: relative, inside the
    project, nothing hidden) gives the absolute file; the latest download is named, never a path. Mutates the actions."""
    for i, action in enumerate(actions, 1):
        if action.get('action') != 'upload': continue
        action.pop('file', None)   # only the office names the file the runner opens
        path = action.get('path')
        if not isinstance(path, str) or not path.strip():
            raise ValueError(f'browser_test action {i}: upload needs path, a project file such as "data/board.json", or "{DOWNLOAD_PATH}" for the file the last download step captured.')
        if path.strip() == DOWNLOAD_PATH: action['path'] = DOWNLOAD_PATH; continue
        try: file = project_file(path.strip())
        except ValueError as exc: raise ValueError(f'browser_test action {i}: upload path {path!r} is refused: {exc} Upload a file inside the project.') from None
        if not file.is_file(): raise ValueError(f'browser_test action {i}: upload path {path!r} is not a file in the project. Check it with list_files.')
        action['file'] = str(file)
    return actions


def motion_summary(paths, grid=4, threshold=12):
    """What moved between the frames the eye captured: the share of the screen that changed between consecutive frames (mean, max), the frames where it
    changed, the cells of a grid×grid map that changed in at least a quarter of the pairs, and the drift from the first frame to the last (a slow fade).
    A scene is still when nothing changed anywhere and nothing drifted; a small sprite that moves in place is not still (a review found a 64-pixel
    sprite called still by a share alone). Fewer than two frames measure nothing: still is None then."""
    from PIL import Image, ImageOps
    small = []
    for p in paths:
        try: small.append(ImageOps.grayscale(Image.open(p)).resize((192, 108)))
        except OSError: continue
    if len(small) < 2: return dict(frames=len(small), measured=False, change_mean=0.0, change_max=0.0, drift=0.0, moments=[], regions=[], still=None)
    import numpy as np
    arrays = [np.asarray(im, dtype=np.int16) for im in small]
    shares, cells = [], np.zeros((grid, grid))
    h, w = arrays[0].shape; ch, cw = h // grid, w // grid
    for a, b in zip(arrays, arrays[1:]):
        changed = np.abs(a - b) > threshold; shares.append(float(changed.mean()))
        for r in range(grid):
            for c in range(grid):
                if changed[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw].sum() >= 4: cells[r, c] += 1   # four pixels of a 48x27 cell: a 10-pixel dot on screen counts
    moving = [f'r{r + 1}c{c + 1}' for r in range(grid) for c in range(grid) if cells[r, c] >= max(1, len(shares) / 4)]
    moments = [i + 1 for i, s in enumerate(shares) if s > 0.001]
    drift = float((np.abs(arrays[0] - arrays[-1]) > threshold).mean())
    still = not moving and float(np.max(shares)) < 0.001 and drift < 0.001
    return dict(frames=len(small), measured=True, change_mean=round(float(np.mean(shares)), 4), change_max=round(float(np.max(shares)), 4), drift=round(drift, 4), moments=moments, regions=moving, still=still)


def to_runner(actions):
    """Actions for the browser runner: an assert with several candidate values runs as evaluate and is judged afterwards;
    an assert with no expected value runs as evaluate and stays unasserted."""
    sent = []
    for action in actions:
        if 'expected_any' in action or action.get('evaluate_only'): sent.append(dict(action='evaluate', expression=action['expression']))
        else: sent.append({k: v for k, v in action.items() if k != 'expected_any'})
    return sent


STEP_TEXT = 3000        # characters a step's value keeps in a report
REPORT_TEXT = 24000     # characters a whole report keeps, as JSON: it is resent on every later call of the run


def _cut(value, limit):
    if isinstance(value, str): return value if len(value) <= limit else value[:limit] + f'… [cut: {len(value) - limit:,} more characters]'
    if isinstance(value, list): return [_cut(v, limit) for v in value[:200]] + (['…'] if len(value) > 200 else [])
    if isinstance(value, dict): return {k: _cut(v, limit) for k, v in value.items()}
    return value


def bound(report):
    """(the report with every step's values cut to STEP_TEXT characters and the whole to about REPORT_TEXT, the warning
    to add or ''). A page's text or an evaluate result is not a thing to hand the model, the trace and the evidence whole."""
    before = len(json.dumps(report, ensure_ascii=False))
    if before <= REPORT_TEXT and not any(isinstance(v, str) and len(v) > STEP_TEXT for s in report.get('steps') or [] for v in s.values()): return report, ''
    out = dict(report); out['steps'] = [_cut(s, STEP_TEXT) for s in report.get('steps') or []]
    if len(json.dumps(out, ensure_ascii=False)) > REPORT_TEXT: out['steps'] = [_cut(s, 500) for s in out['steps']]
    return out, f'Results are cut (a step keeps {STEP_TEXT:,} characters, a report {REPORT_TEXT:,}; this one was {before:,}): evaluate a smaller expression or assert what you need.'


def judge(report, actions):
    """Apply the deferred assertions to the runner's report, in place. An assert sent without an expected value is
    reported as what it was: an evaluation (`asserted: false`, with its `actual`), never a check."""
    for i, action in enumerate(actions):
        if action.get('evaluate_only') and i < len(report.get('steps', [])):
            report['steps'][i].update(action='evaluate', requested='assert', asserted=False, note=UNASSERTED)
            report.setdefault('warnings', []).append(f'Action {i + 1}: {UNASSERTED}. To assert, send expected, the exact value the expression must equal: {EXAMPLE}.')
            continue
        if 'expected_any' not in action or i >= len(report.get('steps', [])): continue
        step = report['steps'][i]; step['action'] = 'assert'
        actual = json.dumps(step.get('actual'), sort_keys=True)
        step['expected_any'] = action['expected_any']
        step['passed'] = bool(step.get('passed')) and any(actual == json.dumps(v, sort_keys=True) for v in action['expected_any'])
        if not step['passed']:
            report.setdefault('errors', []).append(f'Action {i + 1}: expected one of {json.dumps(action["expected_any"])}; actual {actual}')
            report['passed'] = False
        elif 'coverage' in report: report['coverage']['assertion'] = True
    return report

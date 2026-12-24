"""Arguments a model sends in another tool's vocabulary, read where they have one reading.

A wrong argument name costs a whole model turn: the call fails, the model reads the signature and sends it again. On a
fast provider that is seconds; on a local model it was three to eight minutes each, about forty times in two rooms
(`validate_files(path=…)`, `read_file(offset=…)`, `browser_test(width=…)`). Only names with one reading are taken, and
what was read is said back with the result, so the model learns the tool's own words. Anything else stays an error.
"""
import inspect
import re
import typing


def _whole(value):
    try: return int(value) if not isinstance(value, bool) and float(value) == int(float(value)) else None
    except (TypeError, ValueError): return None


def read(name, args):
    """(the arguments as the tool takes them, what was read leniently as short phrases). `args` is not changed."""
    if not isinstance(args, dict): return args, []
    args, said = dict(args), []
    if name == 'read_file':
        # The convention of other file tools: offset is the first line, limit the number of lines.
        offset, limit = _whole(args.get('offset')), _whole(args.get('limit'))
        if 'offset' in args and offset is not None and 'start_line' not in args:
            args.pop('offset'); args['start_line'] = max(1, offset); said.append(f'offset={offset} as start_line={args["start_line"]}')
        if 'limit' in args and limit is not None and limit > 0 and 'end_line' not in args:
            args.pop('limit'); args['end_line'] = _whole(args.get('start_line', 1)) + limit - 1 if _whole(args.get('start_line', 1)) else limit
            said.append(f'limit={limit} as end_line={args["end_line"]}')
    elif name == 'validate_files':
        for alias in ('path', 'file', 'files'):
            if alias in args and 'paths' not in args:
                value = args.pop(alias); args['paths'] = value if isinstance(value, list) else [value]; said.append(f'{alias} as paths')
    elif name == 'browser_test':
        size = args.get('viewport') if isinstance(args.get('viewport'), dict) else args
        width, height = _whole(size.get('width')), _whole(size.get('height'))
        if any(k in args for k in ('width', 'height', 'viewport')) and isinstance(args.get('actions'), list):
            for key in ('width', 'height', 'viewport'): args.pop(key, None)
            if width and height:
                args['actions'] = [dict(action='viewport', width=width, height=height)] + list(args['actions'])
                said.append(f'width and height as a first action {{"action":"viewport","width":{width},"height":{height}}}')
            else: said.append('a window size without both width and height was left out: send {"action":"viewport","width":W,"height":H} as an action')
    elif name == 'run_check':
        for alias in ('environment', 'env'):
            if alias in args and isinstance(args[alias], dict) and 'environment_variables' not in args:
                args['environment_variables'] = args.pop(alias); said.append(f'{alias} as environment_variables')
    return args, said


def note(name, said):
    """The line added to a tool's result when its arguments were read leniently; '' when they were not."""
    return f'\n#FALLBACK {name} read its arguments leniently: ' + '; '.join(said) + '. Next time send them under the names in its signature.' if said else ''


LOWER_WORDS = ('status', 'action', 'purpose', 'verdict', 'course', 'enough', 'target', 'origin', 'shape', 'quality', 'delivery_scope', 'review_mode', 'deliverable_type', 'severity')
TASK_NUMBER = re.compile(r'\s*#?(\d+)\s*')


def _kind(annotation):
    """'bool', 'int', 'float', 'str', 'list', 'dict' or None, from a parameter's annotation (a type, a generic or its name)."""
    if annotation is inspect.Parameter.empty: return None
    if isinstance(annotation, str): name = annotation.split('[')[0].strip()
    else:
        origin = typing.get_origin(annotation) or annotation
        name = getattr(origin, '__name__', str(origin))
    return name if name in ('bool', 'int', 'float', 'str', 'list', 'dict') else None


def coerce(fn, args):
    """The arguments as the tool's signature types them, from the forms a model sends: "false" for a flag, "3" or "#3"
    for a task number, a number for text, None for a value left out. What cannot be read that way is refused with the
    expected form (ValueError), never a Python error from inside the tool. `args` is not changed."""
    if fn is None or not isinstance(args, dict): return args
    try: parameters = inspect.signature(fn).parameters
    except (TypeError, ValueError): return args
    out = dict(args)
    for name, value in args.items():
        p = parameters.get(name)
        if p is None: continue
        kind = _kind(p.annotation); default = p.default
        if kind is None: continue
        if value is None:
            if default is not inspect.Parameter.empty: out[name] = default; continue
            raise ValueError(f'{name} is required: send a value, not null.')
        if kind == 'bool':
            if isinstance(value, bool): continue
            word = str(value).strip().lower() if isinstance(value, (str, int, float)) else ''
            if word in ('true', 'yes', '1', '1.0'): out[name] = True
            elif word in ('false', 'no', '0', '0.0', ''): out[name] = False
            else: raise ValueError(f'{name} is true or false.')
        elif kind == 'int':
            if isinstance(value, bool): raise ValueError(f'{name} is a whole number, not true or false.')
            if isinstance(value, int): continue
            if isinstance(value, float) and value == int(value): out[name] = int(value); continue
            text = str(value).strip() if isinstance(value, str) else ''
            m = TASK_NUMBER.fullmatch(text) if name.endswith('task_id') or name.endswith('_id') else re.fullmatch(r'\s*(-?\d+)\s*', text)
            if m: out[name] = int(m.group(1))
            else: raise ValueError(f'{name} is a whole number' + (' (3 or "#3")' if name.endswith('_id') else '') + f', not {value!r}.')
        elif kind == 'float':
            if isinstance(value, bool): raise ValueError(f'{name} is a number, not true or false.')
            if isinstance(value, (int, float)): continue
            try: out[name] = float(str(value).strip())
            except ValueError: raise ValueError(f'{name} is a number, not {value!r}.')
        elif kind == 'str':
            if isinstance(value, str):
                if name in LOWER_WORDS: out[name] = value.strip().lower()
                continue
            if isinstance(value, bool): raise ValueError(f'{name} is text, not true or false.')
            if isinstance(value, (int, float)): out[name] = str(value); continue
            raise ValueError(f'{name} is text, not ' + ('a list' if isinstance(value, list) else 'an object') + '.')
        elif kind == 'list':
            if isinstance(value, (list, str)): continue      # a JSON string is read by the tools that take one
            if isinstance(value, tuple): out[name] = list(value); continue
            raise ValueError(f'{name} is a list, not ' + ('an object' if isinstance(value, dict) else 'a single value') + '.')
        elif kind == 'dict':
            if isinstance(value, (dict, str)): continue
            raise ValueError(f'{name} is an object, not ' + ('a list' if isinstance(value, list) else 'a single value') + '.')
    return out

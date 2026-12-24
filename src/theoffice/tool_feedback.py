"""Safe, actionable diagnostics for direct Office tool calls."""

import inspect
import os
import re
import traceback


class _Default:
    def __repr__(self):
        return '<default>'


def _signature(fn):
    if not callable(fn):
        return None
    try:
        signature = inspect.signature(fn)
        parameters = [p.replace(default=_Default() if p.default is not inspect.Parameter.empty else p.default,
                                annotation=inspect.Parameter.empty)
                      for p in signature.parameters.values()]
        return str(signature.replace(parameters=parameters, return_annotation=inspect.Signature.empty))
    except (TypeError, ValueError):
        return None


PATH_KEYS = frozenset({'path', 'entry', 'source_evidence', 'observe_files', 'input_paths', 'output_paths'})


def _plain_path(value):
    items = value if isinstance(value, list) else [value]
    return all(isinstance(v, str) and len(v) <= 512 and not re.search(r'[\s\x00-\x1f]', v.strip()) for v in items)


def _values(value, sensitive=False):
    if isinstance(value, dict):
        plan_row = {'kind', 'file', 'title'} <= set(value)   # a plan_items row: its title is a board label the refusal names back ("leaves 21 findings: defect, [redacted]")
        for key, item in value.items():
            if plan_row and key == 'title' and not sensitive and isinstance(item, str) and len(item) <= 160 and '\n' not in item: continue
            # Public control enums are diagnostic vocabulary, not payloads. Do
            # not erase words such as "pass" from the underlying validation error.
            public_enums = {'verdict': {'pass','changes_requested','blocked'},
                            'action': {'retry','retest','replan','hold','resume','postpone','cancel','supersede'},
                            'status': {'ready','blocked','working'}, 'purpose': {'question','handoff','invite'},
                            'delivery_scope': {'task','final'}, 'deliverable_type': {'application','document','design'},
                            'review_mode': {'independent','handoff'},
                            'owner': {'Theo','Ada','Linus','Mara','Riley'},
                            'recipient': {'Theo','Ada','Linus','Mara','Riley'}}
            if not sensitive and isinstance(item,str) and item in public_enums.get(str(key),set()):
                continue
            secret = bool(re.search(r'(?i)api.?key|token|password|passwd|secret|auth|key', str(key)))
            # A project path the model just sent names what the error is about ("File not found: design/a.svg");
            # it is not payload. Redacted, the message read "No occurrences of '[redacted]' found in '[redacted]'".
            if not sensitive and not secret and key in PATH_KEYS and _plain_path(item):
                continue
            # A control word the model sent ("false", "3", "passed", "motion", "effect") is what the guidance has to name
            # back; redacted, it read 'inspect_frame must be true or [redacted]'. Payload keys (title, content, pattern,
            # message…) and anything with whitespace stay redacted.
            if not sensitive and not secret and key not in CONTENT_KEYS and _controls(item):
                continue
            yield from _values(item, sensitive or secret)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _values(item, sensitive)
    elif isinstance(value, str) and value and (sensitive or len(value) >= 4):
        yield value


CONTENT_KEYS = frozenset({'title', 'context', 'content', 'pattern', 'replacement', 'diff', 'message', 'question', 'text', 'summary', 'prompt', 'build',
                          'observed', 'reason', 'instructions', 'expression', 'stdin', 'score', 'notes', 'description', 'acceptance_criteria', 'choices',
                          'what', 'where', 'steps', 'measured', 'expected', 'quotes', 'limits', 'defects', 'coverage_gaps', 'verified', 'thin', 'lines',
                          'keep', 'changes', 'findings', 'args', 'command', 'build_command', 'environment_variables', 'environment', 'design_comparison',
                          'independence_reason', 'decision', 'value', 'answer', 'body', 'criteria', 'why', 'better', 'test', 'asks', 'brief'})


def _controls(item):
    """True for a short single word or number, or a list of them: a control value, not payload."""
    items = item if isinstance(item, list) else [item]
    return bool(items) and all(isinstance(v, str) and 0 < len(v) <= 24 and not re.search(r'\s', v) for v in items)


def _redact(text, args):
    # The tool's own input may be echoed by exception messages (including file
    # contents and credentials). Never reproduce it in feedback.
    for value in sorted(set(_values(args)), key=len, reverse=True):
        text = text.replace(value, '[redacted]')
    # URL userinfo and HTTP authentication schemes can occur even when the
    # failing library did not receive credentials as tool arguments.
    text = re.sub(r'(?i)([a-z][a-z0-9+.-]*://)[^\s/@]+@', r'\1[redacted]@', text)
    text = re.sub(r'(?i)(\b(?:bearer|basic)\s+)[^\s,;\'"}]+', r'\1[redacted]', text)
    text = re.sub(r'''(?ix)(["']?(?:api[_-]?key|access[_-]?token|refresh[_-]?token|token|password|passwd|secret|authorization|auth|key)["']?\s*[:=]\s*)(?:["'][^"']*["']|[^\s,;}&]+)''', r'\1[redacted]', text)
    return text


def tool_error_feedback(name, fn, args, exc, context=None):
    """Format an error without serializing inputs, defaults, locals, or source.

    context may contain precomputed ``eligible_actions`` for resolve_stall.
    Callers must derive these from current state and only provide valid actions.
    """
    message = _redact(str(exc).replace('Office.tools_for.<locals>.', ''), args)
    result = 'ERROR: ' + message
    signature = _signature(fn)
    if signature is not None:
        result += '\nValid signature: ' + str(name) + signature
    result += '\nException: ' + type(exc).__name__
    if not isinstance(exc, (ValueError, TypeError)) and exc.__traceback__:
        frames = traceback.extract_tb(exc.__traceback__)
        result += '\nStack: ' + ' → '.join(f'{os.path.basename(frame.filename)}:{frame.lineno}' for frame in frames[-5:])
    if name == 'resolve_stall' and isinstance(context, dict):
        actions = context.get('eligible_actions')
        if isinstance(actions, (list, tuple)):
            allowed = [a for a in actions if a in ('retry', 'retest', 'replan', 'hold')]
            if allowed:
                result += '\nCurrently eligible recovery actions: ' + ', '.join(dict.fromkeys(allowed)) + '.'
    return result

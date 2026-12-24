"""What a request offers a model, and nothing else.

A model knows only the tools it is given, plus every tool NAME the request mentions. The team rules are written once
for every run kind, so they name tools a given run does not send: Theo's chat carried "Use run_check for disposable
environment probes" without `run_check`, and a quantized Qwen called it as text; the server returned the unparsed call
and the run ended on it. So:

- `sent_tools` is the single answer to "which tools does this request send" (the run loop and the Tools panel both
  read it, so they cannot drift);
- `offered_text` drops every sentence of OFFICE-AUTHORED instructions (rules, run guidance, tool descriptions) that
  names a tool the request does not send. Records and conversation are evidence and are never rewritten;
- `tool_access` tells the Tools panel, per tool, in which runs it is actually sent.
"""
from __future__ import annotations

import re
from functools import lru_cache

from theoffice.collaboration_policy import ARCHITECTURE_REVIEWERS, allowed_tools
from theoffice.customer_delegate import NAME as DELEGATE, RUN_KIND as DELEGATE_RUN

RUN_KINDS = ('chat', 'task', 'review', 'peer_review', 'dm', 'meeting', 'consultation', 'audit', 'orchestration', 'architecture_review', DELEGATE_RUN)
# Run kinds the office starts only for some teammates (engine scheduler): QA reviews are Riley's, the board audit and stall
# recovery Theo's, an architecture agreement round's reviews the ARCHITECTURE_REVIEWERS'. Other kinds can reach anyone
# on the team; the customer's delegate gets only her own runs (allowed_tools gives her nothing in any other).
RUN_AGENTS = {'review': ('Riley',), 'audit': ('Theo',), 'orchestration': ('Theo',), 'architecture_review': ARCHITECTURE_REVIEWERS, DELEGATE_RUN: (DELEGATE,)}
RUN_LABELS = {'chat': 'chat', 'task': 'tasks', 'review': 'QA reviews', 'peer_review': 'peer reviews', 'dm': 'conversations',
              'meeting': 'meetings', 'consultation': 'consultations', 'audit': 'board audits', 'orchestration': 'stall recovery',
              'architecture_review': 'architecture reviews', DELEGATE_RUN: 'her own runs'}
# Task shapes that open role-specific tools: customer feedback (Theo's delegate_feedback), a QA escalation (Mara's resolve_review).
TASK_SHAPES = (None, {'feedback_for': 1}, {'escalation_for': 1}, {'build_check': {'round': 1}})
SENTENCE = re.compile(r'(?<=[.!?])\s+')


def sent_tools(agent, run, task=None, available=None):
    """Tool names this request sends: the run's permission, in the order the customer arranged them."""
    permitted = allowed_tools(agent, run, task)
    if run['kind'] == 'orchestration': exposed = sorted(permitted)   # recovery always carries its bounded set
    # run_check goes with run_program; plan_items, finish_check and the delegate's two records belong to a kind of run, also in a room whose teammates were saved before they existed.
    else: exposed = list(agent['tools']) + [n for n in ('run_check','plan_items','finish_check','task_details','record_intent','delegate_verdict','answer_customer') if n in permitted and n not in agent['tools']]
    return [n for n in exposed if n in permitted and (available is None or n in available)]


@lru_cache(maxsize=64)
def _pattern(names):
    return re.compile(r'(?<![\w.])(' + '|'.join(sorted(map(re.escape, names), key=len, reverse=True)) + r')(?![\w])')


def offered_text(text, offered, known):
    """`text` without the sentences that name a known tool outside `offered`."""
    if not text: return text
    pattern = _pattern(frozenset(known))
    missing = frozenset(known) - set(offered)
    if not missing or not any(m in missing for m in pattern.findall(text)): return text
    kept = []
    for line in text.split('\n'):
        parts = SENTENCE.split(line)
        kept.append(' '.join(p for p in parts if not (set(pattern.findall(p)) & missing)))
    return '\n'.join(kept)


def offer_definitions(tools, offered, known):
    """Strip the sent tool definitions' descriptions of tools this request does not send (definitions are per run)."""
    for fn in tools:
        definition = getattr(fn, '_tool_definition', None)
        if definition is None: continue
        original = getattr(fn, '_office_original', None)
        if original is None:
            original = dict(description=definition.description, when_to_use=definition.when_to_use,
                            parameters={k: (v.get('description') if isinstance(v, dict) else None) for k, v in (definition.parameters or {}).items()})
            fn._office_original = original
        definition.description = offered_text(original['description'], offered, known)
        if original['when_to_use']: definition.when_to_use = offered_text(original['when_to_use'], offered, known)
        for key, text in original['parameters'].items():
            if text and isinstance(definition.parameters.get(key), dict): definition.parameters[key]['description'] = offered_text(text, offered, known)
    return tools


@lru_cache(maxsize=32)
def _access(name, catalog):
    everything = dict(name=name, tools=list(catalog))
    result = {}
    for tool in catalog:
        without = dict(name=name, tools=[t for t in catalog if t != tool])
        checked, unchecked = set(), set()
        for kind in RUN_KINDS:
            if name not in RUN_AGENTS.get(kind, (name,)): continue   # a run this teammate never gets sends them nothing
            for task in TASK_SHAPES:
                run = dict(kind=kind, task_id=1 if task else None)
                if tool in sent_tools(everything, run, task) or (tool == 'run_program' and 'run_check' in sent_tools(everything, run, task)): checked.add(kind)
                if tool in sent_tools(without, run, task): unchecked.add(kind)
        result[tool] = dict(runs=[k for k in RUN_KINDS if k in checked], always=[k for k in RUN_KINDS if k in unchecked])
    return result


def tool_access(name, catalog):
    """Per tool, for this teammate: `runs` it is sent in when checked, and `always` runs that send it regardless of the checkbox.
    Empty `runs` means the role never receives it, so the panel must not offer the checkbox."""
    return _access(name, tuple(catalog))


def unsent_tool_feedback(error, offered):
    """What the model reads after writing a call its request cannot run (AbstractCore's `tool_call_error`)."""
    what = ('a call to a tool this run does not offer' if error.get('code') == 'unavailable_tool'
            else 'tool-call syntax that could not be parsed into a call')
    tools = ', '.join(offered) if offered else 'none in this turn'
    return (f'That was not executed: you wrote {what}. Tools you can call now: {tools}. '
            'Call one of them with valid arguments, or answer in plain words. Work these tools cannot do belongs to the teammate who owns it.')


def role_tools(name, catalog):
    """The tools `name`'s role can receive: the only tools their list may hold (the default list is exactly these, minus
    opt-in ones). A tool no run sends is not part of the role; listing it would describe a role the agent does not have."""
    return {tool for tool, x in tool_access(name, catalog).items() if x['runs']}

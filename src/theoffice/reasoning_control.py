"""Which reasoning choices a model offers, and how a choice reaches the server.

Local and self-hosted servers (LM Studio, oMLX, llama-server, Strata, vLLM) name models after their files:
`Jundot--Qwen3.8-27B-oQ4e-mtp`, `qwen3.8-27b@iq4_xs`, `iq3_s`. An exact lookup in AbstractCore's registry
missed nearly all of them, so the Reasoning control said "Unavailable" for models that do reason. AbstractCore
resolves those names to a model family itself and drives that family's own switch (chat-template kwargs, effort
enum), so the choices here come from that same resolution.

A name that resolves to no family (`iq3_s`) is still a server the customer may know reasons: it is offered the
OpenAI-standard `reasoning_effort` levels, sent as that field verbatim. AbstractCore drops the field and retries
once when a server rejects it, so the run never fails on it.
"""
from __future__ import annotations

from functools import lru_cache

from abstractcore.architectures import detect_architecture, get_architecture_format, get_model_capabilities
from abstractcore.architectures.thinking_controls import resolve_thinking_control_surfaces

EFFORTS = ('off', 'on', 'none', 'minimal', 'low', 'medium', 'high', 'xhigh')
STANDARD_EFFORTS = ['low', 'medium', 'high']   # the OpenAI Chat Completions `reasoning_effort` enum


@lru_cache(maxsize=1024)
def _known(model):
    """(declared levels, thinking support, family known) as AbstractCore resolves this model name."""
    try: caps = get_model_capabilities(model) or {}
    except Exception: caps = {}
    try: family = detect_architecture(model)
    except Exception: family = 'generic'
    levels = caps.get('reasoning_levels')
    levels = tuple(x for x in levels if isinstance(x, str)) if isinstance(levels, list) else ()
    return levels, caps.get('thinking_support') is True, family != 'generic'


def known_reasoning(model):
    """True when AbstractCore can drive this model's reasoning switch from `thinking=`."""
    levels, thinking, _ = _known(str(model or ''))
    return bool(levels) or thinking


@lru_cache(maxsize=1024)
def template_switch(model):
    """True when the model's chat template has a thinking variable (`enable_thinking`, `thinking_budget`, an effort
    variable). Only then does Office send `chat_template_kwargs`, and only to a local server (engine.client):
    a strict hosted API rejects the unknown field, and a model like gpt-5.4 carries effort as `reasoning_effort`."""
    try:
        caps = get_model_capabilities(model) or {}
        s = resolve_thinking_control_surfaces(model_capabilities=caps, architecture_format=get_architecture_format(detect_architecture(model)))
    except Exception: return False
    return bool(s.template_kwarg or s.budget_template_kwarg or s.effort_template_kwarg or s.low_effort_template_kwarg)


def reasoning_choices(model, advertised=None):
    """The reasoning values the customer may pick for a model, and where they come from.

    `endpoint`: the server listed the levels. `model`: AbstractCore knows the family. `standard`: the family is
    unknown, so the OpenAI levels are offered with `off` (send nothing, the server decides) first and selected by
    default. `none`: the family is known not to reason.
    """
    levels, thinking, family = _known(str(model or ''))
    with_off = lambda xs: xs + ([] if {'off', 'none'} & set(xs) else ['off'])   # `none` already is the model's off
    if isinstance(advertised, list):
        return dict(reasoning_levels=with_off([x for x in advertised if isinstance(x, str)]), reasoning_source='endpoint')
    if levels: return dict(reasoning_levels=with_off(list(levels)), reasoning_source='model')
    if thinking: return dict(reasoning_levels=['on', 'off'], reasoning_source='model')
    if not family: return dict(reasoning_levels=['off'] + STANDARD_EFFORTS, reasoning_source='standard')
    return dict(reasoning_levels=[], reasoning_source='none')


def reasoning_kwargs(model, effort):
    """The `generate()` keywords that carry a reasoning choice for this model."""
    if not effort or effort == 'off': return dict(thinking=False)
    if effort == 'on': return dict(thinking=True)
    if known_reasoning(model): return dict(thinking=effort)
    # AbstractCore drops `thinking=` for a model it cannot identify; the standard field still reaches the server.
    return dict(reasoning_effort=effort)

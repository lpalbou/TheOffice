"""Endpoint/model input budgets, separate from provider output limits."""
from urllib.parse import urlsplit

PRESETS = (4096, 8192, 16384, 32768, 65536, 100000, 120000, 131072, 240000, 262144)
OUTPUT_RESERVE = 16384
DEFAULT_INPUT = 120000
AIRELAYS_INPUT = 240000


def default_input(endpoint):
    """The built-in AIRelays endpoint is also saved under the name Default provider."""
    if str(endpoint.get('name') or '').strip().casefold() in ('airelays', 'airrelays'):
        return AIRELAYS_INPUT
    try:
        url = urlsplit(str(endpoint.get('base_url') or ''))
        if (url.scheme in ('http', 'https') and url.hostname in ('localhost', '127.0.0.1', '::1')
                and url.port == 8317 and url.path.rstrip('/') in ('', '/v1')):
            return AIRELAYS_INPUT
    except ValueError:
        pass
    return DEFAULT_INPUT


def capacity_from(entry):
    for key in ('context_length', 'context_window', 'max_context_length', 'max_model_len'):
        value = entry.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return value


def native_capacities(data, models):
    """Loaded instance capacity takes precedence over architecture maximum."""
    result = {}
    for entry in data.get('models', []):
        if not isinstance(entry, dict) or entry.get('type') != 'llm':
            continue
        instances = entry.get('loaded_instances') or []
        loaded = [capacity_from(x.get('config') or {}) for x in instances]
        loaded = [x for x in loaded if x]
        capacity = min(loaded) if loaded else capacity_from(entry)
        # llama.cpp-style servers share the loaded window between their parallel slots.
        slots = [x['config']['parallel'] for x in instances if isinstance((x.get('config') or {}).get('parallel'), int) and x['config']['parallel'] > 0]
        names = {entry.get('key'), *(x.get('id') for x in instances)}
        for name in names.intersection(models):
            if capacity:
                result[name] = {'tokens': capacity, 'source': 'loaded instance' if loaded else 'model maximum'}
                if slots: result[name]['parallel'] = max(slots)
    return result


def context_config(endpoint, model):
    reported = endpoint.get('model_context_capacities', {}).get(model, {})
    configured = endpoint.get('model_limits', {}).get(model)
    values = [v for v in (reported.get('tokens'), configured) if v]
    capacity = min(values) if values else None
    default = default_input(endpoint)
    policy = endpoint.get('model_contexts', {}).get(model, default)
    available = max(0, capacity - OUTPUT_RESERVE) if capacity else None
    budget = (available if available is not None else default) if policy == 'max' else min(policy, available) if available is not None else policy
    result = dict(server_slots=endpoint.get('max_concurrent_requests'),context_policy=policy, input_context_tokens=budget, response_headroom_tokens=OUTPUT_RESERVE,
                  context_source=('configured ceiling' if configured and configured == capacity else reported.get('source')) or ('previously configured capacity' if capacity else 'not reported'))
    if capacity:
        result['context_tokens'] = capacity
    if reported.get('parallel'):
        result['shared_slots'] = reported['parallel']
    return result

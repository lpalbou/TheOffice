"""Input defaults apply to new requests. A ceiling or saved preference always takes precedence."""
import pytest
from theoffice.context_budget import Budgets
from theoffice.engine import Office
from theoffice.model_context import context_config, default_input, OUTPUT_RESERVE


@pytest.mark.parametrize('endpoint', [
    {'name': ' AIRelays ', 'base_url': 'https://proxy.example.invalid/v1'},
    {'name': 'AirRelays'},
    {'name': 'Default provider', 'base_url': 'http://127.0.0.1:8317/v1'},
    {'base_url': 'http://localhost:8317/v1/'},
    {'base_url': 'http://[::1]:8317'},
])
def test_air_relay_uses_240k_even_if_capacity_unknown(endpoint):
    for policy in ({}, {'model_contexts': {'m': 'max'}}):
        assert context_config(dict(endpoint, **policy), 'm')['input_context_tokens'] == 240_000


@pytest.mark.parametrize('url', [
    'http://other.invalid:8317/v1', 'http://127.0.0.1:8318/v1',
    'http://localhost:8317/custom', 'http://localhost:8317@other.invalid/v1',
    'http://other.invalid/?host=localhost:8317', 'http://[broken', '',
])
def test_a_substring_is_not_a_relay(url):
    endpoint = {'name': 'not AIRelays', 'base_url': url}
    assert default_input(endpoint) == 120_000
    assert context_config(endpoint, 'm')['input_context_tokens'] == 120_000


def test_capacities_and_explicit_choices_are_binding():
    endpoint = dict(name='AIRelays', model_context_capacities={'m': dict(tokens=262_144)})
    assert context_config(endpoint, 'm')['input_context_tokens'] == 240_000
    endpoint['model_limits'] = {'m': 131_072}
    assert context_config(endpoint, 'm')['input_context_tokens'] == 131_072 - OUTPUT_RESERVE
    endpoint['model_contexts'] = {'m': 100_000}
    assert context_config(endpoint, 'm')['input_context_tokens'] == 100_000
    endpoint['model_contexts']['m'] = 'max'
    assert context_config(endpoint, 'm')['input_context_tokens'] == 114_688
    assert context_config(endpoint, 'unrelated')['input_context_tokens'] == 240_000


def test_rejection_never_widens_a_smaller_or_zero_window(tmp_path):
    budgets = Budgets(tmp_path)
    cfg = dict(base_url='http://127.0.0.1:8317/v1', model='m')
    assert budgets.apply(cfg)['input_context_tokens'] == 240_000
    assert budgets.reject(cfg, 'maximum context length is 65536', 112_000)['input_context_tokens'] == 49_152
    assert budgets.apply(dict(cfg, input_context_tokens=0))['input_context_tokens'] == 0
    assert budgets.apply(dict(cfg, context_tokens=8_192))['input_context_tokens'] == 0
    assert budgets.apply(dict(cfg, model='other'))['input_context_tokens'] == 240_000
    assert budgets.reject(dict(cfg, input_context_tokens=0), 'maximum context length', 9_000) is None


def test_new_budgets_are_selectable_and_match_both_ui_and_run_config(tmp_path):
    office = Office(tmp_path, llm=object())
    try:
        office.new_project('Budget')
        endpoint = office.save_endpoint({'name': 'AIRelays', 'base_url': 'https://example.invalid/v1'})
        office.config['endpoints'][-1]['models'] = ['m']
        office.set_agent('Ada', endpoint_id=endpoint['id'], model='m')
        assert office.run_config(office.agents['Ada'])['input_context_tokens'] == 240_000
        assert office.public_config()['endpoints'][-1]['default_input_tokens'] == 240_000
        assert 'default_input_tokens' not in office.config['endpoints'][-1]
        for choice in (120_000, 240_000, 100_000, 8_192):
            office.save_endpoint({'id': endpoint['id'], 'model_contexts': {'m': choice}})
            assert office.run_config(office.agents['Ada'])['input_context_tokens'] == choice
    finally:
        office.pool.shutdown()

"""Adversarial provider-contract checks using isolated projects and fake responses."""
import copy
import json
from types import SimpleNamespace

import pytest

from theoffice.engine import Office


@pytest.mark.parametrize('finish,metadata', [('length', {}), ('stop', {'unparsed_tool_call': True})])
def test_incomplete_turn_preserves_all_evidence_and_executes_no_calls(tmp_path, finish, metadata):
    content = 'partial output\n' * 4000
    reasoning = 'provider reasoning\n' * 4000
    raw = {'choices': [{'message': {'content': content, 'tool_calls': [{'arguments': '{broken original'}]}}]}
    calls = [{'name': 'write_file', 'arguments': {'path': 'must-not-exist.txt', 'content': 'unsafe'}, 'call_id': 'partial'}]
    class Model:
        count = 0
        def generate(self, *args, **kwargs):
            self.count += 1
            self.last = kwargs['messages'][-1]['content']
            return SimpleNamespace(content=content, reasoning=reasoning, raw_response=raw,
                tool_calls=calls, metadata=metadata, usage={'completion_tokens': 6000}, finish_reason=finish)
    model = Model()
    office = Office(tmp_path, llm=model)
    office.new_project('Incomplete response')
    task = office.create_task('Write a complete file', owner='Linus')
    with office.lock:
        run = office._start(office.agents['Linus'], 'Implement task', 'task', task['id'])
    office.pool.shutdown(wait=True)
    # No blind repetition with the same limits. An answer cut at the output limit gets one request that says so and asks for
    # smaller calls; cut again, the run ends. An unparsed call is not repeated at all.
    assert model.count == (2 if finish == 'length' else 1)
    if finish == 'length': assert 'NOTHING in it was executed' in model.last and 'Do not send it again as it was' in model.last
    assert run['status'] == 'failed'
    assert not office.path('must-not-exist.txt').exists()
    saved = json.loads((office.workspace / '.office.json').read_text())
    persisted = saved['runs'][run['id']]
    diagnostic = next(e for e in persisted['trace'] if e['kind'] == 'incomplete_model_turn')
    assert diagnostic['content'] == content
    assert diagnostic['reasoning'] == reasoning
    assert diagnostic['tool_calls'] == calls
    assert diagnostic['raw_response'] == raw
    assert diagnostic['usage'] == {'completion_tokens': 6000}
    assert diagnostic['finish_reason'] == finish


def test_full_history_is_sent_without_silent_tail_selection(tmp_path):
    class Model:
        def generate(self, *args, **kwargs):
            self.messages = copy.deepcopy(kwargs['messages'])
            return SimpleNamespace(content='Complete', tool_calls=[], metadata={}, finish_reason='stop')
    model = Model()
    office = Office(tmp_path, llm=model)
    office.new_project('Full context')
    office.agents['Theo']['history'] = [{'kind': 'user' if i % 2 == 0 else 'agent', 'text': f'Original message {i}'} for i in range(30)]
    office.start_chat('Theo', 'Use original context')
    office.pool.shutdown(wait=True)
    for i in range(30):
        assert any(m['content'] == f'Original message {i}' for m in model.messages)

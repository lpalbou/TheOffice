"""Full evidence remains available without recursively injecting it into recovery."""
import json
import copy
from types import SimpleNamespace

from theoffice.engine import Office
from theoffice.context_packets import project_packet
try:
    from tests.test_project_info_paging import collect
except ModuleNotFoundError:
    from test_project_info_paging import collect


def test_project_delivery_manifests_are_indexed_and_retrievable_verbatim(tmp_path):
    office = Office(tmp_path, llm=object())
    office.new_project('Project metadata')
    manifest = {f'assets/exact-file-{i}.svg': str(i) * 64 for i in range(1000)}
    office.project['deliveries'] = [{'id': 'accepted', 'files': manifest}]
    try:
        packet = project_packet(office.project, office.tasks, office.agents)
        assert 'deliveries' not in packet['project']
        assert 'deliveries' in packet['project']['indexed_fields']
        assert 'exact-file-999.svg' not in json.dumps(packet)
        info = office.tools_for(office.agents['Theo'], {})['project_info']
        assert collect(info,project_field='deliveries') == [{'id': 'accepted', 'files': manifest}]
    finally:
        office.pool.shutdown(wait=True)


def test_task_media_is_selected_and_other_media_requires_explicit_read(tmp_path):
    class Model:
        calls = []
        def generate(self, *args, **kwargs):
            self.calls.append(copy.deepcopy(kwargs))
            tools = ([{'name': 'read_file', 'arguments': {'path': 'other.png'}, 'call_id': 'read-extra'}]
                     if len(self.calls) == 1 else [])
            return SimpleNamespace(content='' if tools else 'Inspected both selected images.',
                                   tool_calls=tools, finish_reason='stop', metadata={})

    model = Model()
    office = Office(tmp_path, llm=model)
    office.new_project('Media scope')
    for path in ('selected.png', 'other.png'):
        office.path(path).write_bytes(b'Fixture only: fake model checks media paths')
    office.project['attachments'] = [dict(id=name, path=name, type='image/png', name=name)
                                     for name in ('selected.png', 'other.png')]
    task = office.create_task('Inspect selected visual', input_paths=['selected.png'])
    try:
        with office.lock:
            run = office._start(office.agents['Linus'], 'Inspect the declared input, then the other image if needed.', 'task', task['id'])
        office.pool.shutdown(wait=True)
        assert run['status'] == 'completed', run.get('error')
        assert model.calls[0]['media'] == [str(office.path('selected.png'))]
        assert set(model.calls[1]['media']) == {str(office.path('selected.png')), str(office.path('other.png'))}
        assert run['requested_media'] == ['other.png']
    finally:
        office.pool.shutdown(wait=True)


def test_oversized_chat_uses_explicit_retrievable_history_without_losing_current_request(tmp_path):
    class Model:
        def generate(self, *args, **kwargs):
            self.messages = kwargs['messages']
            return SimpleNamespace(content='Focused reply', tool_calls=[], finish_reason='stop', metadata={})

    model = Model()
    office = Office(tmp_path, llm=model)
    office.new_project('Historical recall')
    original = 'Verbatim historical evidence.\n' * 6000
    office.agents['Theo']['history'] = [{'kind': 'user', 'text': original}]
    endpoint = office.config['endpoints'][0]
    endpoint['models'] = [office.run_config()['model']]
    office.save_endpoint({'id': endpoint['id'], 'model_limits': {endpoint['models'][0]: 32768}})
    current = 'Please inspect the relevant earlier conversation before answering.'
    try:
        rid = office.start_chat('Theo', current)
        office.pool.shutdown(wait=True)
        run = office.runs[rid]
        assert run['status'] == 'completed', run.get('error')
        assert model.messages[-1]['content'] == current
        assert original not in json.dumps(model.messages)
        assert 'Indexed recall' in model.messages[0]['content']
        assert 'history_index=N' in model.messages[0]['content']
        assert any(e['kind'] == 'context_selection' and e.get('history_index') for e in run['trace'])
        info = office.tools_for(office.agents['Theo'], {})['project_info']
        assert collect(info,agent_name='Theo',history_index=0)['text'] == original
        saved = json.loads((office.workspace / '.office.json').read_text())
        assert saved['agents']['Theo']['history'][0]['text'] == original
        assert run['context_usage']['estimated_input_tokens'] < run['context_usage']['input_context_tokens']
    finally:
        office.pool.shutdown(wait=True)


def test_manager_recovery_does_not_embed_prior_review_history(tmp_path):
    office = Office(tmp_path, llm=object())
    office.new_project('Indexed recovery')
    task = office.create_task('Repair the real implementation', state='backlog')
    verbatim = 'COMPLETE_REVIEW_RECORD\n' * 10000
    task['review_history'] = [{'text': verbatim}]
    office.runs['owner'] = {'id': 'owner', 'agent': 'Linus', 'kind': 'task', 'task_id': task['id'],
                            'task_version': task['version'], 'status': 'failed', 'error': 'context size exceeded'}
    prompts = []
    office._start = lambda agent, prompt, *args, **kwargs: prompts.append(prompt)
    try:
        office.recover_orchestration()
        assert len(prompts) == 1
        assert verbatim not in prompts[0]
        assert 'review_history' in prompts[0] and 'project_info' in prompts[0]
        info = office.tools_for(office.agents['Theo'], {})['project_info']
        assert collect(info,task_id=task['id'],field='review_history') == [{'text': verbatim}]
    finally:
        office.pool.shutdown(wait=True)


def test_capacity_tracks_specialist_endpoint_and_does_not_follow_later_edits(tmp_path):
    office = Office(tmp_path, llm=object())
    office.new_project('Capacity isolation')
    first = office.config['endpoints'][0]
    first['models'] = ['shared-name']
    office.configure({'model': 'shared-name', 'reasoning': 'off'})
    second = office.save_endpoint({'name': 'Second', 'base_url': 'http://second.local/v1'})
    office.config['endpoints'][-1]['models'] = ['shared-name']
    office.save_endpoint({'id': first['id'], 'model_limits': {'shared-name': 100000}})
    office.save_endpoint({'id': second['id'], 'model_limits': {'shared-name': 32000}})
    office.set_agent('Linus', endpoint_id=second['id'], model='shared-name')
    try:
        assert office.run_config(office.agents['Theo'])['context_tokens'] == 100000
        with office.lock:
            child = office._start(office.agents['Linus'], 'Prepared run', 'chat', defer=True)
        assert child['configuration']['context_tokens'] == 32000
        office.save_endpoint({'id': second['id'], 'model_limits': {'shared-name': None}})
        assert child['configuration']['context_tokens'] == 32000
        assert 'context_tokens' not in office.run_config(office.agents['Linus'])
    finally:
        office.pool.shutdown(wait=True)

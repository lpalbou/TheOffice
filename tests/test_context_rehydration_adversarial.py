"""Cold-start memory and provenance checks, independent of live Office state."""
import copy
import json

from theoffice.team_context import build_context


def fixture(tmp_path):
    (tmp_path / 'docs').mkdir()
    (tmp_path / 'docs/architecture.md').write_text('CURRENT_INTERFACE: one provider adapter; preserve streaming.\n')
    (tmp_path / 'docs/design.md').write_text('CURRENT_UX: Enter submits; Shift+Enter inserts newline.\n')
    member = {'name': 'Linus', 'role': 'Technical lead & engineer'}
    task = dict(id=2, title='Implement the actual terminal application', owner=member['name'],
                state='ongoing', version=3, dependencies=[1], input_paths=['docs/design.md'],
                acceptance_criteria=['REAL_JOURNEY: submit a request and see the provider response'],
                architecture_document='docs/architecture.md', context='Use TextArea for multiline input.')
    snapshot = dict(project=dict(id='room-a', title='Terminal product', brief='A usable terminal application',
                                 architecture=dict(path='docs/architecture.md', version=2),
                                 program_network_enabled=False),
                    tasks=[dict(id=1, title='Define terminal interaction', owner='Ada', state='done',
                                version=2, dependencies=[], output_paths=['docs/design.md']), task],
                    agents={member['name']: member}, runs={}, workspace=tmp_path)
    return snapshot, member


def add_source(snapshot, *, run_id='prior-research', project_id='room-a', task_id=2, text=None):
    text = text or 'PINNED_API_FACT: TextArea.insert_text(text) inserts at the cursor (library version 1.2.3).'
    snapshot['runs'][run_id] = dict(id=run_id, project_id=project_id, task_id=task_id,
        task_version=1, agent='Previous Engineer', kind='task', status='done',
        trace=[dict(kind='tool_call', name='fetch_url', tool_call_id='source',
                    arguments={'url': 'https://example.test/library/v1.2.3/textarea.py'}),
               dict(kind='tool_result', name='fetch_url', tool_call_id='source', text=text)])


def test_cold_replacement_gets_current_contract_and_old_primary_api_evidence(tmp_path):
    snapshot, member = fixture(tmp_path)
    member['name'] = 'Replacement Engineer'
    snapshot['agents'] = {member['name']: member}
    snapshot['tasks'][1]['owner'] = member['name']
    add_source(snapshot)
    # The useful API discovery must not disappear solely because many later reads happened.
    for index in range(40):
        add_source(snapshot, run_id=f'later-{index}', text=f'Unrelated formatting note {index}.')
    result = build_context(snapshot, member, task_id=2)
    assert 'REAL_JOURNEY' in result['text']
    assert 'CURRENT_INTERFACE' in result['text']
    assert 'CURRENT_UX' in result['text']
    assert 'PINNED_API_FACT' in result['text']
    assert 'prior-research' in json.dumps(result['manifest'])
    assert result['manifest']['selected']


def test_snapshot_and_current_files_refresh_without_mutating_memory(tmp_path):
    snapshot, member = fixture(tmp_path)
    add_source(snapshot)
    original = copy.deepcopy(snapshot)
    before = build_context(snapshot, member, task_id=2)
    assert before == build_context(snapshot, member, task_id=2)
    assert snapshot == original
    snapshot['tasks'][1]['acceptance_criteria'] = ['NEW_CRITERION: cancellation leaves the application usable']
    snapshot['tasks'][1]['version'] += 1
    (tmp_path / 'docs/architecture.md').write_text('UPDATED_INTERFACE: cancellation propagates to the provider.\n')
    after = build_context(snapshot, member, task_id=2)
    assert 'NEW_CRITERION' in after['text']
    assert 'UPDATED_INTERFACE' in after['text']
    assert 'CURRENT_INTERFACE' not in after['text']
    assert before['manifest']['revision'] != after['manifest']['revision']


def test_foreign_room_records_and_configuration_are_never_rehydrated(tmp_path):
    snapshot, member = fixture(tmp_path)
    add_source(snapshot, run_id='foreign', project_id='room-b', text='OTHER_ROOM_PRIVATE_EVIDENCE')
    snapshot['project']['configuration'] = {'api_key': 'SHOULD_NOT_ENTER_PROMPT'}
    result = build_context(snapshot, member, task_id=2)
    assert 'OTHER_ROOM_PRIVATE_EVIDENCE' not in result['text']
    assert 'SHOULD_NOT_ENTER_PROMPT' not in result['text']


def test_document_symlink_cannot_escape_project_workspace(tmp_path):
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    snapshot, member = fixture(workspace)
    outside = tmp_path / 'private.md'
    outside.write_text('OTHER_ROOM_DOCUMENT_CONTENT')
    (workspace / 'docs/leak.md').symlink_to(outside)
    snapshot['tasks'][1]['input_paths'].append('docs/leak.md')
    result = build_context(snapshot, member, task_id=2)
    assert 'OTHER_ROOM_DOCUMENT_CONTENT' not in result['text']


def test_soft_target_expands_for_relevant_contract_without_padding(tmp_path):
    snapshot, member = fixture(tmp_path)
    small = build_context(snapshot, member, task_id=2)
    assert small['manifest']['target_tokens'] == 50_000
    assert small['manifest']['max_tokens'] == 100_000
    assert small['manifest']['estimated_tokens'] < 50_000
    # Deliberately tiny target: essential task criteria still survive beyond it.
    expanded = build_context(snapshot, member, task_id=2, target_tokens=100, max_tokens=100_000)
    assert expanded['manifest']['over_target']
    assert 'REAL_JOURNEY' in expanded['text']
    assert expanded['manifest']['estimated_tokens'] <= 100_000


def test_old_success_is_evidence_to_inspect_not_current_product_verification(tmp_path):
    snapshot, member = fixture(tmp_path)
    snapshot['tasks'][1]['program'] = {'command': 'python current_app.py'}
    snapshot['runs']['previous-pass'] = dict(id='previous-pass', project_id='room-a',
        task_id=2, task_version=1, agent='Riley', kind='review', status='done',
        trace=[dict(kind='program_report', report=dict(command='python old_app.py',
                    passed=True, exit_code=0, stdout='OLD_PRODUCT_PASS', program_identity='old-product'))])
    result = build_context(snapshot, member, task_id=2)
    rows = [row for row in result['sections']['evidence'] if 'OLD_PRODUCT_PASS' in json.dumps(row)]
    assert rows, 'A replacement should retain the past observation for comparison.'
    assert all('historical' in row.get('authority', '').lower() for row in rows)
    assert 'python current_app.py' in result['text']


def test_omitted_evidence_index_cannot_overflow_final_bundle_budget(tmp_path):
    snapshot, member = fixture(tmp_path)
    for index in range(100):
        add_source(snapshot, run_id=f'observation-{index}', text=f'Observation {index}: ' + 'data ' * 1000)
    # Either a bounded context or an explicit unsatisfiable-budget error is valid;
    # returning an over-limit context as though it fits is not.
    try:
        result = build_context(snapshot, member, task_id=2, target_tokens=1500, max_tokens=4000)
    except ValueError as error:
        assert any(word in str(error).lower() for word in ('budget', 'context', 'capacity'))
    else:
        assert result['manifest']['estimated_tokens'] <= 4000


def test_relevant_primary_source_can_use_space_above_soft_target(tmp_path):
    snapshot, member = fixture(tmp_path)
    baseline = build_context(snapshot, member, task_id=2)
    add_source(snapshot, text='PINNED_API_FACT: TextArea.insert_text(text) is the actual API.\n' +
               '\n'.join(f'TextArea source line {index}: input cursor implementation' for index in range(50)))
    result = build_context(snapshot, member, task_id=2,
                           target_tokens=baseline['manifest']['estimated_tokens'] + 100,
                           max_tokens=100_000)
    assert 'PINNED_API_FACT' in result['text'], 'A soft target must not discard applicable source evidence despite ample headroom.'


def test_oversize_source_retains_exact_relevant_windows_with_original_offsets(tmp_path):
    snapshot, member = fixture(tmp_path)
    text = ('Unrelated external source line.\n' * 5000 +
            'PINNED_API_FACT: TextArea.insert_text(text) handles multiline input.\n' +
            'More unrelated external source.\n' * 5000)
    add_source(snapshot, text=text)
    result = build_context(snapshot, member, task_id=2, target_tokens=2000, max_tokens=5000)
    assert 'PINNED_API_FACT' in result['text']
    row = next(row for row in result['sections']['evidence'] if row['run_id'] == 'prior-research')
    assert row['excerpted']
    for excerpt in row['observation']['excerpts']:
        assert excerpt['text'] == text[excerpt['start_char']:excerpt['end_char']]
    assert result['manifest']['estimated_tokens'] <= 5000


def test_useful_source_knowledge_can_be_reused_from_a_sibling_research_task(tmp_path):
    snapshot, member = fixture(tmp_path)
    snapshot['tasks'].append(dict(id=7, title='Research input library', owner='Mara',
                                  state='done', version=1, dependencies=[]))
    add_source(snapshot, task_id=7, text='PINNED_API_FACT: TextArea accepts multiline input with insert_text.')
    result = build_context(snapshot, member, task_id=2)
    assert 'PINNED_API_FACT' in result['text']


def test_recent_attempts_and_experiments_are_bounded_timestamped_and_drillable(tmp_path):
    snapshot, member = fixture(tmp_path)
    task = snapshot['tasks'][1]
    task['attempts'] = [dict(run_id=f'work-{i}', time=f'2026-11-14T10:0{i}:00',
                             status='done', result=f'Owner claims attempt {i} worked', progress={'long': 'duplicate'})
                        for i in (5, 1, 4, 0, 3, 2)]
    task['experiments'] = [dict(id=f'run:{i}', run_id='run', trace_index=i, time=f'2026-11-14T10:0{i}:00',
                                kind='run_check', outcome='passed', summary=f'Diagnostic {i}',
                                diagnostics={'terminal': {'sent_enter': False, 'literal_enter_escape': True}})
                           for i in (0, 4, 1, 5, 2, 3)]
    result = build_context(snapshot, member, task_id=2)
    assert [r['run_id'] for r in result['sections']['attempts']] == ['work-3', 'work-4', 'work-5']
    assert [r['id'] for r in result['sections']['experiments']] == ['run:5', 'run:4', 'run:3']
    assert all('progress' not in r for r in result['sections']['attempts'])
    assert all('not a current product QA pass' in r['authority'] for r in result['sections']['experiments'])
    assert 'offset=3' in result['sections']['evidence_access']
    assert snapshot['tasks'][1]['experiments'][0]['id'] == 'run:0'


def test_late_reconciled_receipts_select_latest_finished_attempts(tmp_path):
    from theoffice.board_memory import record_attempt

    snapshot, member = fixture(tmp_path)
    task = snapshot['tasks'][1]
    # Reconciliation order is not completion order: an older saved run can be
    # discovered after recent work, including during restart repair.
    for minute in (4, 1, 5, 0):
        record_attempt(task, dict(id=f'work-{minute}', task_id=2, task_version=3,
                                 agent='Linus', kind='task', status='completed',
                                 finished=f'2026-11-14T10:0{minute}:00+00:00', trace=[]))
    before = copy.deepcopy(task['attempts'])

    result = build_context(snapshot, member, task_id=2)
    rows = result['sections']['attempts']
    assert [row['run_id'] for row in rows] == ['work-1', 'work-4', 'work-5']
    assert [row['finished'] for row in rows] == [
        f'2026-11-14T10:0{minute}:00+00:00' for minute in (1, 4, 5)]
    assert task['attempts'] == before
    assert 'field="attempts"' in result['sections']['evidence_access']


def test_attempt_completion_timestamp_preserves_legacy_aliases(tmp_path):
    snapshot, member = fixture(tmp_path)
    task = snapshot['tasks'][1]
    task['attempts'] = [
        dict(run_id='canonical', finished='2026-11-14T10:05:00+00:00'),
        dict(run_id='legacy-finished', finished_at='2026-11-14T10:04:00+00:00'),
        dict(run_id='legacy-time', time='2026-11-14T10:03:00+00:00'),
        dict(run_id='legacy-started', started_at='2026-11-14T10:02:00+00:00'),
        dict(run_id='old-late', finished='2026-11-14T10:01:00+00:00'),
    ]
    rows = build_context(snapshot, member, task_id=2)['sections']['attempts']
    assert [row['run_id'] for row in rows] == ['legacy-time', 'legacy-finished', 'canonical']
    assert rows[0]['time'] == task['attempts'][2]['time']
    assert rows[1]['finished_at'] == task['attempts'][1]['finished_at']
    assert rows[2]['finished'] == task['attempts'][0]['finished']


def test_terminal_observation_qualifications_survive_legacy_rehydration(tmp_path):
    snapshot, member = fixture(tmp_path)
    terminal = dict(sent_enter=False, literal_enter_escape=True,
                    observation_note='The shell echoed input; submission was not observed.',
                    exit_code_before_cleanup=None, termination_origin='cleanup', screen='visible text')
    snapshot['runs']['probe'] = dict(id='probe', task_id=2, task_version=3, project_id='room-a',
        trace=[dict(kind='diagnostic_report', report=dict(command='python app.py', terminal=terminal,
                    exit_code=0, exit_code_before_cleanup=None, termination_origin='cleanup'))])
    result = build_context(snapshot, member, task_id=2)
    row = next(row for row in result['sections']['evidence'] if row['run_id'] == 'probe')
    assert row['observation']['terminal'] == terminal
    assert row['observation']['termination_origin'] == 'cleanup'
    assert 'passed' not in row['observation']


def test_old_diagnostic_source_discovery_survives_recent_experiment_window(tmp_path):
    snapshot, member = fixture(tmp_path)
    snapshot['runs']['old-source'] = dict(id='old-source', task_id=2, task_version=1, project_id='room-a',
        trace=[dict(kind='diagnostic_report', report=dict(command='sed -n 1,80p dependency/source.py',
                    exit_code=0, stdout='PINNED_API_FACT: TextArea uses insert_text for multiline input.'))])
    for index in range(10):
        snapshot['runs'][f'later-{index}'] = dict(id=f'later-{index}', task_id=2, task_version=3,
            trace=[dict(kind='diagnostic_report', time=f'2026-11-14T10:{index:02}:00',
                        report=dict(command='python --version', exit_code=0, stdout='3.12'))])
    result = build_context(snapshot, member, task_id=2)
    assert 'PINNED_API_FACT' in result['text']
    assert len([row for row in result['sections']['evidence'] if row['kind'] == 'diagnostic_report']) <= 3


def test_one_common_keyword_does_not_expand_context_to_hard_ceiling(tmp_path):
    snapshot, member = fixture(tmp_path)
    for index in range(20):
        add_source(snapshot, run_id=f'weak-{index}', text=f'input {index}\n' + 'unrelated numeric appendix 12345\n' * 300)
    result = build_context(snapshot, member, task_id=2, target_tokens=10_000, max_tokens=20_000)
    assert result['manifest']['estimated_tokens'] <= 10_000


def test_unknown_markdown_input_keeps_its_body_without_guessing_its_authority(tmp_path):
    snapshot, member = fixture(tmp_path)
    (tmp_path/'library.md').write_text('# API reference\nLIBRARY_BODY_NOT_A_PROJECT_CONTRACT\n## TextArea input\nDetailed API body.\n')
    snapshot['tasks'][1]['input_paths'].append('library.md')
    result=build_context(snapshot,member,task_id=2)
    assert 'LIBRARY_BODY_NOT_A_PROJECT_CONTRACT' in result['text']
    assert 'CURRENT_INTERFACE' in result['text'] and 'CURRENT_UX' in result['text']


def test_current_contract_is_not_repeated_as_historical_file_read(tmp_path):
    snapshot,member=fixture(tmp_path)
    snapshot['runs']['read-contract']=dict(id='read-contract',project_id='room-a',task_id=2,task_version=1,trace=[
        dict(kind='tool_call',name='read_file',tool_call_id='read',arguments={'path':'docs/architecture.md'}),
        dict(kind='tool_result',name='read_file',tool_call_id='read',text='File: docs/architecture.md (1 lines)\n\n 1: CURRENT_INTERFACE: one provider adapter; preserve streaming.\n')])
    result=build_context(snapshot,member,task_id=2)
    assert result['text'].count('CURRENT_INTERFACE')==1
    original=next(x for x in result['manifest']['omitted'] if x.get('run_id')=='read-contract')
    assert original['trace_index']==1 and 'already supplied' in original['reason']


def test_obsolete_workspace_source_is_linked_without_replaying_old_code(tmp_path):
    snapshot,member=fixture(tmp_path)
    (tmp_path/'app.py').write_text('NEW_CURRENT_IMPLEMENTATION\n')
    snapshot['runs']['old-read']=dict(id='old-read',project_id='room-a',task_id=2,task_version=1,trace=[
        dict(kind='tool_call',name='read_file',tool_call_id='read',arguments={'path':'app.py'}),
        dict(kind='tool_result',name='read_file',tool_call_id='read',text='File: app.py (1 lines)\n\n 1: OLD_SUPERSEDED_IMPLEMENTATION\n')])
    result=build_context(snapshot,member,task_id=2)
    assert 'OLD_SUPERSEDED_IMPLEMENTATION' not in result['text']
    old=next(x for x in result['manifest']['omitted'] if x.get('run_id')=='old-read')
    assert old['trace_index']==1 and old['current_path']=='app.py' and old['current_sha256']
    assert snapshot['runs']['old-read']['trace'][1]['text'].endswith('OLD_SUPERSEDED_IMPLEMENTATION\n')



def add_read(snapshot, run_id, path, text, time, task_id=2):
    numbered = f'File: {path} ({len(text.splitlines())} lines)\n\n' + ''.join(f' {i}: {line}\n' for i, line in enumerate(text.splitlines(), 1))
    snapshot['runs'][run_id] = dict(id=run_id, project_id='room-a', task_id=task_id, task_version=1, trace=[
        dict(kind='tool_call', name='read_file', tool_call_id=run_id, arguments={'path': path}),
        dict(kind='tool_result', name='read_file', tool_call_id=run_id, text=numbered, time=time)])


def test_only_the_latest_read_of_a_file_is_selected(tmp_path):
    snapshot, member = fixture(tmp_path)
    snapshot['tasks'][1]['input_paths'] = ['docs/design.md', 'notes.py']
    (tmp_path/'notes.py').write_text('NOTE_ONE input terminal\nNOTE_TWO input terminal\n')
    add_read(snapshot, 'early', 'notes.py', 'NOTE_ONE input terminal', '2026-11-14T10:00:00')
    add_read(snapshot, 'late', 'notes.py', 'NOTE_ONE input terminal\nNOTE_TWO input terminal', '2026-11-14T11:00:00')
    result = build_context(snapshot, member, task_id=2)
    reads = [row for row in result['sections']['evidence'] if row['kind'] == 'read_file' and row['label'] == 'notes.py']
    assert [row['run_id'] for row in reads] == ['late']
    early = next(x for x in result['manifest']['omitted'] if x.get('run_id') == 'early')
    assert 'later read' in early['reason'] and early['trace_index'] == 1
    assert all(x.get('run_id') != 'early' for x in result['sections']['evidence_index'])


def test_a_current_file_outside_the_runs_inputs_is_named_not_repeated(tmp_path):
    snapshot, member = fixture(tmp_path)
    (tmp_path/'src').mkdir()
    (tmp_path/'src/other.py').write_text('OTHER_MODULE_BODY input terminal provider\n')
    (tmp_path/'src/mine.py').write_text('MY_INPUT_BODY input terminal provider\n')
    snapshot['tasks'][1]['input_paths'].append('src/mine.py')
    add_read(snapshot, 'other-read', 'src/other.py', 'OTHER_MODULE_BODY input terminal provider', '2026-11-14T10:00:00', task_id=1)
    add_read(snapshot, 'mine-read', 'src/mine.py', 'MY_INPUT_BODY input terminal provider', '2026-11-14T10:00:00', task_id=1)
    result = build_context(snapshot, member, task_id=2)
    assert 'OTHER_MODULE_BODY' not in result['text'] and 'MY_INPUT_BODY' in result['text']
    reference = next(row for row in result['sections']['evidence'] if row['label'] == 'src/other.py')
    assert reference['source_status'] == 'current' and reference['lines'] == 1 and reference['current_sha256']
    assert reference['observation_access'] == dict(tool='project_info', run_id='other-read', trace_index=1, start_char=0)
    assert reference['authority'].startswith('Historical source observation')
    # A file changed since the read is still left out as superseded, never shown as current.
    (tmp_path/'src/other.py').write_text('CHANGED\n')
    assert all(row['label'] != 'src/other.py' for row in build_context(snapshot, member, task_id=2)['sections']['evidence'])


def test_the_runs_own_task_comes_first_in_its_assignments(tmp_path):
    snapshot, member = fixture(tmp_path)
    result = build_context(snapshot, member, task_id=2)
    assert [a['id'] for a in result['sections']['assignments']] == [2, 1]


def test_architecture_access_says_the_text_is_in_context_when_it_is(tmp_path):
    from theoffice.context_packets import architecture_packet
    snapshot, member = fixture(tmp_path)
    result = build_context(snapshot, member, task_id=2)
    access = result['sections']['board']['project']['architecture']['access']
    assert 'already in this context' in access and 'docs/architecture.md' in access and 'read_file(path=' not in access
    assert architecture_packet(snapshot['project'])['access'].startswith('read_file(path="docs/architecture.md")')
    (tmp_path/'docs/architecture.md').unlink()   # no current text, no claim that the context holds it
    assert 'read_file(path=' in build_context(snapshot, member, task_id=2)['sections']['board']['project']['architecture']['access']

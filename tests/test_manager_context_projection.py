"""Managerial source references must retain contracts and actionable failures."""
import copy
import hashlib

import pytest

from theoffice.team_context import build_context


def memory(tmp_path):
    task = dict(id=1, title='Repair integrated application', owner='Linus', state='ongoing',
                version=2, dependencies=[], input_paths=[], output_paths=['src'],
                acceptance_criteria=['Show the real provider response in the terminal.'],
                attempts=[dict(run_id='owner-attempt', task_version=2, status='completed',
                               result='Owner claim: compiled; terminal rendering still unverified.')],
                experiments=[dict(id='test-run:0', run_id='test-run', trace_index=0, task_version=2,
                                  kind='run_program', outcome='failed', time='2026-11-14T10:00:00Z',
                                  diagnostics=dict(failure_class='product', failure_stage='run',
                                                   observation_note='Provider returned EARTH; screen did not show EARTH.',
                                                   sent_enter=True, literal_enter_escape=False,
                                                   exit_code_before_cleanup=None, termination_origin='runner_cleanup'))])
    return dict(project=dict(id='room', title='Harness', brief='A usable application'), tasks=[task],
                agents={}, runs={}, workspace=tmp_path)


def read(snapshot, path, text, rid='source'):
    p=snapshot['workspace']/path;p.parent.mkdir(parents=True, exist_ok=True);p.write_text(text)
    numbered='File: '+path+'\n'+'\n'.join(f'{i}: {line}' for i,line in enumerate(text.splitlines(),1))
    snapshot['runs'][rid]=dict(id=rid, task_id=1, task_version=2, project_id='room', trace=[
        dict(kind='tool_call',name='read_file',tool_call_id=rid,arguments={'path':path}),
        dict(kind='tool_result',name='read_file',tool_call_id=rid,text=numbered)])
    return numbered


def test_manager_preserves_precise_failure_and_exact_source_retrieval(tmp_path):
    snapshot=memory(tmp_path)
    original=read(snapshot,'src/main.rs','fn repair_terminal() { implementation_detail_7(); }\n')
    before=copy.deepcopy(snapshot)
    result=build_context(snapshot,dict(name='Theo',role='Product manager'),task_id=None,run_kind='audit')
    assert 'implementation_detail_7' not in result['text']
    assert 'Provider returned EARTH; screen did not show EARTH.' in result['text']
    assert result['sections']['experiments'][0]['diagnostics']==snapshot['tasks'][0]['experiments'][0]['diagnostics']
    assert 'Owner claim: compiled; terminal rendering still unverified.' in result['text']
    reference=next(row for row in result['sections']['evidence'] if row['label']=='src/main.rs')
    assert reference['observation_access']==dict(tool='project_info',run_id='source',trace_index=1,start_char=0)
    assert snapshot['runs'][reference['run_id']]['trace'][reference['trace_index']]['text']==original
    assert reference['authority'].startswith('Historical source observation')
    assert result['manifest']['implementation_references']==1
    assert snapshot==before


@pytest.mark.parametrize('role',['Technical lead & engineer','Architect','Quality assurance','Product designer'])
def test_specialists_keep_implementation_observation_body(tmp_path,role):
    snapshot=memory(tmp_path);read(snapshot,'src/main.rs','fn exact_api() { important_symbol_8(); }\n')
    result=build_context(snapshot,dict(name='Specialist',role=role),task_id=1)
    assert 'important_symbol_8' in result['text']
    assert all('observation_access' not in row for row in result['sections']['evidence'])


def test_manager_keeps_unknown_inputs_and_customer_documents(tmp_path):
    snapshot=memory(tmp_path)
    read(snapshot,'src/customer_template.py','CUSTOMER_RULE_9 = "must remain"\n','input')
    read(snapshot,'requirements.txt','CUSTOMER_REQUIREMENT_9: maintain sessions.\n','requirements')
    read(snapshot,'reference/library.rs','fn PINNED_LIBRARY_FACT_9() {}\n','library')
    snapshot['tasks'][0]['input_paths']=['src/customer_template.py','requirements.txt']
    result=build_context(snapshot,dict(name='Theo',role='Product manager'))
    for text in ('CUSTOMER_RULE_9','CUSTOMER_REQUIREMENT_9','PINNED_LIBRARY_FACT_9'):
        assert text in result['text']


def test_manager_keeps_design_and_project_architecture_contracts(tmp_path):
    snapshot=memory(tmp_path)
    read(snapshot,'src/specimen.html','<p>ACCEPTED_UX_10</p>\n','design')
    read(snapshot,'src/architecture.py','EXPLICIT_INTERFACE_10 = "contract"\n','architecture')
    snapshot['tasks'][0]['design_contract']={'presentation':'src/specimen.html'}
    snapshot['project']['architecture']={'files':['src/architecture.py']}
    result=build_context(snapshot,dict(name='Theo',role='Product manager'))
    assert 'ACCEPTED_UX_10' in result['text'] and 'EXPLICIT_INTERFACE_10' in result['text']


def test_manager_keeps_checkpoint_and_environment_observations(tmp_path):
    snapshot=memory(tmp_path)
    read(snapshot,'src/checkpoint.json','{"observed":"SCREEN_RESPONSE_MISSING_11"}\n','checkpoint')
    read(snapshot,'src/environment.md','ENVIRONMENT_FACT_11: actual Rust widget compiled.\n','environment')
    result=build_context(snapshot,dict(name='Theo',role='Product manager'))
    assert 'SCREEN_RESPONSE_MISSING_11' in result['text']
    assert 'ENVIRONMENT_FACT_11' in result['text']


def test_manager_preserves_input_directory_descendants_even_when_outputs_overlap(tmp_path):
    snapshot=memory(tmp_path)
    read(snapshot,'reference/api.py','UNKNOWN_INPUT_FACT_12 = "required"\n')
    snapshot['tasks'][0]['input_paths']=['reference']
    snapshot['tasks'][0]['output_paths']=['.']
    result=build_context(snapshot,dict(name='Theo',role='Product manager'))
    assert 'UNKNOWN_INPUT_FACT_12' in result['text']
    assert result['manifest']['implementation_references']==0


def test_manager_preserves_actionable_read_errors_for_implementation_paths(tmp_path):
    snapshot=memory(tmp_path)
    read(snapshot,'src/main.rs','fn exists() {}\n')
    snapshot['runs']['source']['trace'][1]['text']='ERROR: Permission denied while reading src/main.rs; repair filesystem access.'
    result=build_context(snapshot,dict(name='Theo',role='Product manager'))
    assert 'Permission denied while reading src/main.rs' in result['text']
    assert result['manifest']['implementation_references']==0


def test_source_hash_addresses_full_trace_even_when_selection_used_an_excerpt(tmp_path):
    snapshot=memory(tmp_path)
    original=read(snapshot,'src/main.rs',''.join(f'fn repair_terminal_{i}() {{ implementation_detail_{i}(); }} // repair terminal response\n' for i in range(700)))
    result=build_context(snapshot,dict(name='Theo',role='Product manager'))
    reference=next(row for row in result['sections']['evidence'] if row['label']=='src/main.rs')
    assert reference['observed_text_sha256']==hashlib.sha256(original.encode()).hexdigest()
    assert reference['excerpted'] is True
    assert 'next_start_char' in reference['presentation']
    assert 'implementation_detail_699' not in result['text']


def test_task_scoped_manager_preserves_sibling_input_contract(tmp_path):
    snapshot=memory(tmp_path)
    read(snapshot,'src/shared_api.py','SIBLING_INPUT_CONTRACT_13 = "preserve"\n')
    snapshot['tasks'].append(dict(id=2,title='Dependent integration',owner='Ada',state='todo',
                                 version=1,dependencies=[],input_paths=['src/shared_api.py'],output_paths=[]))
    result=build_context(snapshot,dict(name='Theo',role='Product manager'),task_id=1)
    assert 'SIBLING_INPUT_CONTRACT_13' in result['text']
    assert result['manifest']['implementation_references']==0

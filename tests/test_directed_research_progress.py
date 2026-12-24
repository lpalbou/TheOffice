"""A bounded new investigation may make progress without granting endless polling."""
import json
import pytest
from theoffice.collaboration_policy import MAX_DIRECTIONS, NO_PROGRESS_TURNS, RunWatch
from theoffice.engine import Office


def test_new_direction_grants_bounded_window_without_forgetting_seen_calls():
    w=RunWatch('task','application')
    old={'url':'https://example.invalid/tree'}
    w.tool('fetch_url',old,json.dumps({'success':True,'status_code':200}),False);w.end_turn('')
    for _ in range(w.budget): w.end_turn('')
    assert w.reading>w.budget
    w.checked(True,counted=False)  # periodic direction is not a new investigation allowance
    assert w.reading>w.budget and w.directions==0
    w.checked(True,counted=True)
    assert w.reading==0 and w.directions==1
    w.tool('fetch_url',old,json.dumps({'success':True,'status_code':200}),False)
    w.end_turn('');assert w.idle==1  # same polling remains seen
    w.tool('fetch_url',{'url':'https://example.invalid/wrong'},json.dumps({'success':False,'status_code':404}),False)
    w.end_turn('');assert w.idle==2
    w.tool('fetch_url',{'url':'https://example.invalid/textarea.rs'},json.dumps({'success':True,'status_code':200}),False)
    assert w.end_turn('') is None and w.idle==0 and w.progress_since_direction
    w.tool('edit_file',{'path':'ui.rs'},'saved',False)
    assert w.end_turn('') is None and w.reading==0


def test_direction_limit_grace_consumes_progress_latch(tmp_path):
    o=Office(tmp_path);o.new_project('Isolated watcher test')
    try:
        task=o.create_task('Test',owner='Linus',state='backlog');task['state']='ongoing'
        run={'id':'r','kind':'task','task_id':task['id'],'task_version':task['version'],
             'agent':'Linus','trace':[],'cancel':False,'configuration':o.run_config()}
        w=RunWatch('task');w.directions=MAX_DIRECTIONS;w.progress_since_direction=True
        signal={'turn':12,'signal':'no_progress','kind':'loop','text':'stalled'}
        o._checkin(o.agents['Linus'],run,[],w,signal,50)
        assert not w.progress_since_direction and run['trace'][-1]['decision']=='bound'
        for _ in range(NO_PROGRESS_TURNS): signal=w.end_turn('') or signal
        with pytest.raises(RuntimeError,match='Stopped after repeated check-ins'):
            o._checkin(o.agents['Linus'],run,[],w,signal,50)
        assert run['trace'][-1]['decision']=='stop'
    finally:o.pool.shutdown(wait=True);o.preview_sites.shutdown()

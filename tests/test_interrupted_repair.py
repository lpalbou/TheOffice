import pytest

import theoffice.programs as programs
from theoffice.delivery_process import _execution_identity
from theoffice.engine import Office


@pytest.fixture
def office(tmp_path):
    o=Office(tmp_path,llm=object()); o.new_project('Interrupted repair')
    yield o
    o.pool.shutdown(wait=True); o.preview_sites.shutdown()


def repair(o):
    t=o.create_task('Repair',audience='internal'); t['state']='ongoing'
    source=o.workspace/'app.py'; source.write_text('old')
    t['evidence'].append({'kind':'file','path':'app.py'})
    t['verification_recovery']={'status':'repair','epoch':0,'attempts':3,'repair_used':True,
        'source_files':o.review_sources(t),'program_identity':programs.identity({}),
        'execution_identity':_execution_identity(None)}
    run=o._start(o.agents['Linus'],'Repair','task',t['id'],defer=True)
    return t,run,source


@pytest.mark.parametrize('changed',[False,True])
def test_stopped_repair_is_reconciled_without_auto_retry(office,changed):
    o=office; t,run,source=repair(o)
    if changed: source.write_text('new')
    run['cancel']=True
    o._run(o.agents['Linus'],run,'Repair')
    assert run['status']=='stopped' and t['state']=='backlog' and t['resume_required']
    assert t['verification_recovery']['status']==('replanned' if changed else 'exhausted')
    assert t.get('recovery_epoch',0)==int(changed)
    assert not any(r.get('kind')=='review' for r in o.runs.values())


@pytest.mark.parametrize('changed',[False,True])
def test_restart_reconciles_interrupted_repair(office,changed):
    o=office; t,run,source=repair(o)
    if changed: source.write_text('new')
    o.pause_project(); o._save()
    restored=Office(o.root,llm=object())
    try:
        saved=restored.task(t['id'])
        assert restored.paused() and restored.runs[run['id']]['status']=='interrupted'
        assert saved['state']=='backlog' and saved['resume_required']
        assert saved['verification_recovery']['status']==('replanned' if changed else 'exhausted')
        assert saved.get('recovery_epoch',0)==int(changed)
    finally: restored.pool.shutdown(wait=True); restored.preview_sites.shutdown()


def test_parked_repair_keeps_same_continuation_across_restart(office):
    o=office; t,run,_=repair(o); run['status']='parked'; run['continuation']={'history':[],'next_step':0}
    o.pause_project(); o._save()
    restored=Office(o.root,llm=object())
    try:
        saved=restored.task(t['id'])['verification_recovery']
        assert saved['status']=='repair' and saved['repair_run_id']==run['id']
        assert restored.runs[run['id']]['status']=='parked'
    finally: restored.pool.shutdown(wait=True); restored.preview_sites.shutdown()

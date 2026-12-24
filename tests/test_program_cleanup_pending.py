import subprocess
from pathlib import Path

import pytest

import theoffice.programs as programs
import theoffice.terminal_script as terminal_script


@pytest.mark.parametrize('module',[programs,terminal_script])
def test_bounded_reap_reports_nonreaping_process(module):
    class Stuck:
        def __init__(self): self.waits=[]
        def wait(self, timeout=None):
            self.waits.append(timeout)
            raise subprocess.TimeoutExpired('process',timeout)
    proc=Stuck()
    assert module._bounded_reap(proc) is True
    assert proc.waits==[module.REAP_TIMEOUT]


@pytest.mark.parametrize('stage',['run','setup','preflight','build'])
def test_unreaped_process_retains_copy_even_on_stale_cleanup(tmp_path,monkeypatch,stage):
    site=tmp_path/'site';site.mkdir();(site/'app.py').write_text('print(1)')
    calls=[]
    def execute(argv,*args,**kwargs):
        calls.append(argv)
        return {'exit_code':None,'timed_out':True,'cleanup_pending':True,'stdout':'','stderr':''}
    monkeypatch.setattr(programs,'_execute',execute)
    program={'command':'python3 app.py'}
    if stage=='setup': program['environment']={'setup_command':'python3 app.py'}
    elif stage=='preflight': program['environment']={'toolchain':'python3 --version'}
    elif stage=='build': program['build_command']='python3 app.py'
    result=programs.run(site,program)
    retained=Path(result['scratch_path'])
    assert result['cleanup_pending'] and result['scratch_retained']
    assert result['failure_class']=='infrastructure' and result['failure_stage']==stage
    assert retained.is_dir() and (retained/'app.py').read_text()=='print(1)'
    programs.clear_stale_runs(site)
    assert retained.is_dir()
    assert len(calls)==1


def test_nonterminal_timeout_with_unreaped_child_returns_without_blocking(tmp_path,monkeypatch):
    import io
    class Sandbox:
        refuses=False
        label='test sandbox'
        def wrap(self,argv,cwd,env): return argv,env
    class Stuck:
        pid=123456
        returncode=None
        def __init__(self): self.stdin=io.BytesIO();self.stdout=io.BytesIO();self.stderr=io.BytesIO();self.waits=[]
        def wait(self,timeout=None):
            self.waits.append(timeout)
            raise subprocess.TimeoutExpired('process',timeout)
    proc=Stuck()
    monkeypatch.setattr(programs,'_rust_toolchain',lambda:None)
    monkeypatch.setattr(programs,'sandbox_for_tool_call',lambda stamp:Sandbox())
    monkeypatch.setattr(programs,'_isolate_network',lambda sandbox,wrapped:wrapped)
    monkeypatch.setattr(programs,'_sweep',lambda path:None)
    monkeypatch.setattr(programs.subprocess,'Popen',lambda *a,**k:proc)
    monkeypatch.setattr(programs.os,'killpg',lambda pid,sig:None)
    result=programs._execute(['python3','--version'],tmp_path,'',1)
    assert result['timed_out'] and result['cleanup_pending'] and result['exit_code'] is None
    assert proc.waits==[1,programs.REAP_TIMEOUT]


def test_stale_cleanup_never_follows_runs_directory_symlink(tmp_path):
    site=tmp_path/'site';site.mkdir();outside=tmp_path/'outside';outside.mkdir()
    (outside/'keep.txt').write_text('untouched')
    (site/'.runs').symlink_to(outside, target_is_directory=True)
    programs.clear_stale_runs(site)
    assert (outside/'keep.txt').read_text()=='untouched'
    assert not (site/'.runs').exists()

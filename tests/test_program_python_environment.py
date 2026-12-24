import json
import os
from pathlib import Path
import subprocess
import sys

import theoffice.programs as programs


def test_python3_uses_selected_interpreter_prefix_in_sandbox(tmp_path):
    report=programs._execute(['python3','-c','import sys; print(sys.prefix)'],tmp_path,'',20)
    assert report['exit_code']==0, report
    assert Path(report['stdout'].strip()).resolve()==Path(sys.prefix).resolve()
    base=Path(sys.base_prefix)/'bin'/'python3'
    if base.is_file():
        explicit=programs._execute([str(base),'-c','import sys; print(sys.prefix)'],tmp_path,'',20)
        assert explicit['exit_code']==0, explicit
        assert Path(explicit['stdout'].strip()).resolve()==Path(sys.base_prefix).resolve()


def test_office_virtualenv_python_and_abstractcore_match_when_available(tmp_path):
    venv=Path(__file__).resolve().parents[1]/'.venv'/'bin'/'python'
    if not venv.is_file(): return
    code='''import json, sys, tempfile
from pathlib import Path
import abstractcore
import theoffice.programs as programs
with tempfile.TemporaryDirectory() as d:
 r=programs._execute(["python3","-c","import json,sys,abstractcore; print(json.dumps([sys.prefix,abstractcore.__version__]))"],Path(d),"",20)
 print(json.dumps({"exit":r["exit_code"],"out":r["stdout"],"error":r.get("error"),"expected":[sys.prefix,abstractcore.__version__]}))
'''
    p=subprocess.run([str(venv),'-c',code],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True,timeout=30,check=True)
    result=json.loads(p.stdout)
    assert result['exit']==0, result
    assert json.loads(result['out'])==result['expected']


def test_prefix_allowlist_never_expands_home(monkeypatch):
    home=Path.home().resolve()
    monkeypatch.setattr(programs.sys,'prefix',str(home))
    monkeypatch.setattr(programs.sys,'base_prefix',str(home))
    roots={Path(row['path']) for row in programs._toolchains()}
    assert not roots.intersection({home,*home.parents})


def test_selected_interpreter_precedes_base_and_shims(monkeypatch,tmp_path):
    executable=tmp_path/'venv'/'bin'/'python3'
    monkeypatch.setattr(programs.sys,'executable',str(executable))
    parts=programs._interpreter_path('/some/shims:/usr/bin').split(os.pathsep)
    assert parts[0]==str(executable.parent)
    assert '/some/shims' not in parts


def test_the_offices_own_interpreter_starts_in_the_sandbox_through_its_links(tmp_path):
    # A uv or pyenv venv reaches its interpreter through links (the venv's python3, the runtime's version alias). The
    # sandbox allowed the release folder but refused the links, so every `python3` run failed with "Operation not
    # permitted". AbstractCore allows their metadata since 2.43.1 (the office carried its own rule until then).
    workspace=tmp_path/'site'; workspace.mkdir(); (workspace/'hello.py').write_text('print("started")\n')
    report=programs._execute([sys.executable,'-c','print("started")'],workspace,'',20)
    assert report['exit_code']==0 and report['stdout'].strip()=='started', report
    result=programs.run(workspace,{'command':'python3 hello.py'},timeout=20,expect_output='started')
    assert result['passed'] and 'Operation not permitted' not in (result.get('stderr') or ''), result


def test_node_loads_a_js_module_when_a_folder_above_the_project_has_a_package_file(tmp_path):
    """A room kept under the office's folder: Node looked for package.json above the project, reached the office's own,
    and the sandbox's refusal to read it was fatal. The run copy now has its own empty package scope."""
    import shutil, pytest
    if not shutil.which('node'): pytest.skip('node is not installed')
    office = tmp_path / 'office'; site = office / 'rooms' / 'game'; site.mkdir(parents=True)
    (office / 'package.json').write_text('{"name": "office", "type": "module"}')
    (site / 'lib.js').write_text('export const lives = 3;\n'); (site / 'main.mjs').write_text("import {lives} from './lib.js';\nconsole.log('LIVES', lives);\n")
    report = programs.run(site, dict(command='node main.mjs'))
    assert report['exit_code'] == 0 and 'LIVES 3' in report['stdout'], (report.get('stderr') or report.get('error'))[:400]
    assert 'package.json' not in [f if isinstance(f, str) else f.get('path') for f in report.get('files') or []], 'the scope file is not reported as written by the program'
    assert not (site / 'package.json').exists(), 'and the project itself is untouched'
    own = tmp_path / 'alone'; own.mkdir(); (own / 'a.mjs').write_text("console.log('OK');\n")
    added = []; original = programs._package_scope
    def spy(site_, copy): added.append(original(site_, copy)); return added[-1]
    programs._package_scope = spy
    try: assert programs.run(own, dict(command='node a.mjs'))['exit_code'] == 0
    finally: programs._package_scope = original
    assert added == [{}] or any((folder / 'package.json').is_file() for folder in own.resolve().parents), 'a project with no package file above it gets none added'

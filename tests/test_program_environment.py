import theoffice.programs as programs


def test_contract_runs_setup_in_same_copy_and_legacy_works(tmp_path):
    (tmp_path / 'main.py').write_text("from pathlib import Path\nprint(Path('ready').read_text())\n")
    (tmp_path / 'lock.txt').write_text('pinned')
    program = {'command': 'python3 main.py', 'environment': {'toolchain': 'python3 --version', 'setup_command': 'python3 -c "from pathlib import Path; Path(\'ready\').write_text(\'yes\')"', 'lock_files': ['lock.txt']}}
    report = programs.run(tmp_path, program, expect_output='yes')
    assert report['passed'], report
    assert not (tmp_path / 'ready').exists()
    (tmp_path / 'legacy.py').write_text('print("legacy")')
    assert programs.run(tmp_path, {'command': 'python3 legacy.py'}, expect_output='legacy')['passed']


def test_infrastructure_failure_cached_until_source_or_contract_changes(tmp_path):
    (tmp_path / 'main.py').write_text('print("ok")')
    program = {'command': 'python3 main.py', 'environment': {'lock_files': ['lock.txt']}}
    first = programs.run(tmp_path, program)
    again = programs.run(tmp_path, program)
    assert first['failure_class'] == 'infrastructure' and not first['infrastructure_cached']
    assert again['infrastructure_cached'] and again['failure_stage'] == 'preflight'
    (tmp_path / 'lock.txt').write_text('pin')
    assert programs.run(tmp_path, program)['passed']


def test_setup_failure_cached_and_product_failure_not_cached(tmp_path):
    (tmp_path / 'main.py').write_text('raise SystemExit(3)')
    program = {'command': 'python3 main.py', 'environment': {'setup_command': 'python3 -c "raise SystemExit(1)"'}}
    first = programs.run(tmp_path, program)
    assert first['failure_class'] == 'infrastructure' and first['failure_stage'] == 'setup'
    retry = programs.run(tmp_path, program)
    assert not retry['infrastructure_cached'] and retry['infrastructure_retryable']
    program['environment'] = {}
    assert programs.run(tmp_path, program)['failure_class'] == 'product'
    assert not programs.run(tmp_path, program)['infrastructure_cached']


def test_missing_tool_is_cached_until_tool_appears(tmp_path, monkeypatch):
    tool = tmp_path / 'local-tool'
    monkeypatch.setattr(programs, '_interpreter_path', lambda _: str(tmp_path))
    program = {'command': str(tool), 'environment': {'toolchain': str(tool)}}
    assert not programs.run(tmp_path, program)['infrastructure_cached']
    assert programs.run(tmp_path, program)['infrastructure_cached']
    tool.write_text('#!/bin/sh\necho ready\n')
    tool.chmod(0o755)
    assert not programs.run(tmp_path, program)['infrastructure_cached']


def test_failure_cache_is_scoped_to_site(tmp_path):
    a, b = tmp_path / 'a', tmp_path / 'b'
    a.mkdir(); b.mkdir()
    program = {'command': 'python3 main.py', 'environment': {'lock_files': ['missing.lock']}}
    assert not programs.run(a, program)['infrastructure_cached']
    assert programs.run(a, program)['infrastructure_cached']
    assert not programs.run(b, program)['infrastructure_cached']


def test_exit_127_is_product_failure_but_shell_launch_error_is_infrastructure(tmp_path):
    (tmp_path / 'exit.py').write_text('raise SystemExit(127)')
    product = programs.run(tmp_path, {'command': 'python3 exit.py'})
    assert product['failure_class'] == 'product'
    shell = {'command': "sh -c 'office3d_nonexistent_command_73531'"}
    failure = programs.run(tmp_path, shell)
    assert failure['failure_class'] == 'infrastructure'
    assert programs.run(tmp_path, shell)['infrastructure_cached']


def test_resource_limit_wrapper_launch_failure_is_infrastructure(tmp_path):
    entry = tmp_path / 'blocked-entry'
    entry.write_text('#!/bin/sh\necho should-not-start\n')
    entry.chmod(0o644)
    declaration = {'command': './blocked-entry'}
    failure = programs.run(tmp_path, declaration)
    assert failure['failure_class'] == 'infrastructure'
    assert failure['execution']['exit_code'] == 126
    assert 'could not be started' in failure['execution']['error']
    assert programs.run(tmp_path, declaration)['infrastructure_cached']
    expected_failure = programs.run(tmp_path, declaration, expect_exit=126)
    assert not expected_failure['passed'] and expected_failure['failure_class'] == 'infrastructure'
    entry.chmod(0o755)
    assert programs.run(tmp_path, declaration, expect_output='should-not-start')['passed']
    (tmp_path / 'product.py').write_text('raise SystemExit(126)')
    product = programs.run(tmp_path, {'command': 'python3 product.py'})
    assert product['failure_class'] == 'product'


def test_application_cannot_impersonate_launch_failure(tmp_path):
    (tmp_path / 'pretend.py').write_text('import sys\nprint("office-program-launch: exec: " + sys.executable + ": permission denied", file=sys.stderr)\nraise SystemExit(126)\n')
    declaration = {'command': 'python3 pretend.py'}
    for _ in range(2):
        result = programs.run(tmp_path, declaration)
        assert result['failure_class'] == 'product'
        assert not result['infrastructure_cached']


def test_proven_exec_denial_ignores_unrelated_changes_and_is_room_scoped(tmp_path, monkeypatch):
    first, second = tmp_path / 'first', tmp_path / 'second'
    first.mkdir(); second.mkdir()
    for site in (first, second):
        entry = site / 'blocked'
        entry.write_text('#!/bin/sh\necho started\n')
        entry.chmod(0o644)
    real_execute = programs._execute
    calls = []
    def counted(*args, **kwargs):
        calls.append(args[0])
        return real_execute(*args, **kwargs)
    monkeypatch.setattr(programs, '_execute', counted)
    declaration = {'command': './blocked'}
    assert programs.run(first, declaration)['failure_class'] == 'infrastructure'
    (first / 'unrelated.txt').write_text('new source')
    cached = programs.run(first, declaration, args=['changed'], stdin='different')
    assert cached['infrastructure_cached'] and 'Repair' in cached['next_action']
    assert len(calls) == 1
    assert not programs.run(second, declaration)['infrastructure_cached']
    assert len(calls) == 2
    (first / 'blocked').chmod(0o755)
    assert programs.run(first, declaration, expect_output='started')['passed']
    assert len(calls) == 3


def test_proven_exec_cache_changes_with_policy(tmp_path, monkeypatch):
    entry = tmp_path / 'blocked'
    entry.write_text('#!/bin/sh\nexit 0\n'); entry.chmod(0o644)
    declaration = {'command': './blocked'}
    assert not programs.run(tmp_path, declaration)['infrastructure_cached']
    assert programs.run(tmp_path, declaration)['infrastructure_cached']
    # A different network policy must re-evaluate the sandboxed launch.
    assert not programs.run(tmp_path, declaration, network_enabled=True)['infrastructure_cached']


def test_transient_exec_failure_is_not_launch_cached(tmp_path, monkeypatch):
    (tmp_path / 'entry').write_text('x')
    calls = []
    def transient(*args, **kwargs):
        calls.append(1)
        return dict(exit_code=126, timed_out=False, duration_s=0, stdout='', stderr='temporary',
                    error='entry could not be started.', launch_failed=True, launch_stage='exec', launch_errno=11, sandbox='test')
    monkeypatch.setattr(programs, '_execute', transient)
    declaration = {'command': './entry'}
    programs.run(tmp_path, declaration)
    assert not programs.run(tmp_path, declaration)['infrastructure_cached']
    assert len(calls) == 2


def test_setup_indirect_input_change_retries_denied_entry(tmp_path):
    (tmp_path / 'entry').write_text('#!/bin/sh\necho repaired\n')
    (tmp_path / 'entry').chmod(0o644)
    (tmp_path / 'mode.txt').write_text('no')
    (tmp_path / 'setup.py').write_text("from pathlib import Path\nif Path('mode.txt').read_text() == 'yes': Path('entry').chmod(0o755)\n")
    declaration = {'command': './entry', 'environment': {'setup_command': 'python3 setup.py'}}
    assert programs.run(tmp_path, declaration)['failure_class'] == 'infrastructure'
    assert not programs.run(tmp_path, declaration)['infrastructure_cached']
    (tmp_path / 'mode.txt').write_text('yes')
    result = programs.run(tmp_path, declaration, expect_output='repaired')
    assert result['passed'] and not result['infrastructure_cached'], result

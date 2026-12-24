"""Rust programs use the real toolchain without gaining access to the host home."""
import os
from pathlib import Path

import pytest

import theoffice.programs as programs


@pytest.mark.skipif(not programs._rust_toolchain(), reason='rustup toolchain unavailable')
def test_rust_build_in_private_sandbox(tmp_path):
    site = tmp_path / 'site'
    site.mkdir()
    (site / 'src').mkdir()
    (site / 'Cargo.toml').write_text('[package]\nname="sandbox_fixture"\nversion="0.1.0"\nedition="2021"\n')
    (site / 'src' / 'main.rs').write_text('fn main() { println!("sandbox rust works"); }\n')
    result = programs.run(site, {'command': './target/debug/sandbox_fixture',
                                 'build_command': 'cargo build --offline',
                                 'environment': {'toolchain': 'cargo --version'}},
                          expect_output='sandbox rust works')
    assert result['passed'], result
    assert not (site / 'target').exists()


@pytest.mark.skipif(not programs._rust_toolchain(), reason='rustup toolchain unavailable')
def test_rust_access_does_not_expose_host_home(tmp_path):
    secret = Path.home() / ('.office-rust-secret-' + os.urandom(8).hex())
    secret.write_text('private')
    try:
        script = tmp_path / 'probe.py'
        script.write_text('from pathlib import Path\np = Path(' + repr(str(secret)) + ')\ntry:\n print(p.read_text())\nexcept OSError:\n print("denied")\n')
        result = programs._execute(['python3', str(script)], tmp_path, '', 15)
        assert result['exit_code'] == 0, result
        assert result['stdout'].strip() == 'denied'
    finally:
        secret.unlink()

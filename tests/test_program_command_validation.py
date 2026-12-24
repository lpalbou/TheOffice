import pytest

import theoffice.programs as programs


@pytest.mark.parametrize('command',[
    'OPENAI_BASE_URL=http://127.0.0.1:1234 python3 app.py',
    'SOME_TOKEN=distinct-secret-4701 cargo run',
])
def test_leading_shell_assignment_is_not_misreported_as_missing_executable(command):
    with pytest.raises(ValueError,match='leading environment assignment') as exc:
        programs.parse_command(command)
    assert 'distinct-secret-4701' not in str(exc.value) and '127.0.0.1' not in str(exc.value)


def test_url_cannot_be_executable_but_can_be_argument():
    with pytest.raises(ValueError,match='URL is not an executable'):
        programs.parse_command('https://example.invalid/v1')
    assert programs.parse_command('python3 probe.py https://example.invalid/v1')[-1]=='https://example.invalid/v1'
    assert programs.parse_command('/usr/bin/env FOO=bar python3 app.py')==['/usr/bin/env','FOO=bar','python3','app.py']

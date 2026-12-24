"""Unsupported terminal protocols must not become application response evidence."""
import base64
import hashlib
import zlib

import pyte
import pytest

import theoffice.programs as programs
from theoffice.terminal_script import _ControlStringFilter


def filtered(parts):
    parser = _ControlStringFilter()
    return b''.join(parser.feed(part) for part in parts)


@pytest.mark.parametrize('intro', [b'\x1b_', b'\x1bP', b'\x1b^', b'\x1bX', b'\x90', b'\x98', b'\x9e', b'\x9f'])
@pytest.mark.parametrize('end', [b'\x1b\\', b'\x9c', b'\x18', b'\x1a'])
def test_control_strings_ignore_payload_at_every_chunk_boundary(intro, end):
    data = b'before' + intro + b'payload 42\x07 ordinary\x1b? text' + end + b'after42'
    for split in range(len(data) + 1):
        assert filtered([data[:split], data[split:]]) == b'beforeafter42'
    assert filtered([bytes([b]) for b in data]) == b'beforeafter42'


def test_unterminated_strings_are_bounded_and_never_leak():
    parser = _ControlStringFilter()
    assert parser.feed(b'visible\x1b_') == b'visible'
    for _ in range(100):
        assert parser.feed(b'42' * 10000) == b''
    assert parser.feed(b'\x1b\\end') == b'end'
    assert len(vars(parser)) == 3


@pytest.mark.parametrize('data', [
    'é 星 😟 Привет 42'.encode(),
    b'\x1b[31mred42\x1b[0m\r\n',
    b'\x1b]0;title42\x07visible',
    b'\x1b]8;;https://example.com/a\x1b\\link42\x1b]8;;\x1b\\',
    b'\x1b]0;title\x1b_nested\x07visible',
    '\u009fnot-a-raw-APC\u009c'.encode(),
])
def test_unicode_csi_and_osc_are_preserved_exactly(data):
    for split in range(len(data) + 1):
        assert filtered([data[:split], data[split:]]) == data
    assert filtered([bytes([b]) for b in data]) == data


def test_unicode_inside_control_string_cannot_end_it_early():
    data = b'\x1b_' + '\u009c 😟 42'.encode() + b'\x1b\\visible'
    assert filtered([bytes([b]) for b in data]) == b'visible'
    assert filtered([b'\x1b\x1b_42\x1b\\visible']) == b'visible'


# Exact saved D report307bd5aef53148ffaad6ac929a006839:46 startup transcript.
# Compressed only to keep the test readable; no credentials or user input.
CAPTURE = 'eJzNmN1u0zAUgO+R9gS5OQKEWtGW2E071qggVAG7QQJxwUUZS5q4jaXEzmxno2gXPAAXXPEIPBhPwonTn9GBYBObbKmyfWIff+fHR3K9KSm8ab9fnMVKcLHwpj7OSTGCJM5zMBKiXpJLwVrtCKSAGBSbM8VEwoALMBnXoLmpYsPxayqZBiFR2mjauwPg2RMOgqLbfQK1UKvkURFz0VN6RAejfb9etV123mzczOmgFux8h51WMK3jBdO0V5VpbFjrvDiHoldWOmtNsti8ar6PRpVmqnVSMV3zri3DFv4GYveQ6zVv7eEPq3bBHJRmLC9H6NRCnrLGnYqllUhjYWwI1m685KCLojGs44bOZ/V4hLpQ37JkEGmjok1ogBdlzgqG6qNJbX7UAS3tURg0iKxLbKijB3ZjIkuOW2t1m9B34CzjSbZVmkqIxdLGHQcpqhMwYyuz0r/DRvemdQK2hJTlccFMJtPjGql9ZFFmS0jZPK5ys3dnnRq/5iyqmMnabWrZnfOPplJoRGuGKXp3V363DQsmmMI0SYHASgm0VIU2J7FaSMCV0O3+fjd0S7h8FF6UuCzzJSrU1WLR5Fd7k8bUJtMLLrjOWGozIErZaQSlknOeM5hWQpaGF/wTQj1Ea2fVgou5PAKDRMy0dLu+b37PJ7rW+pT4wUGGPR3kdub3s6YfWqnvB6u57Ssro8P7pRUSO3jin9SzkIT+W+QcGu/4JR8HNKAdPSadU/zF45OOGaed+ZgG4TNs3ntvmnjTQzQh7D8OByEdDMLADvrBf7oxf7tPNCSH2K1Obe7SRKZ1EDMMJl51XEOvBLPR9q82YP41GzbWD4qN8BeXoHCHdyKFYEmdfZg1r/HWYIavwHvwXBimMIdmBTc6hIlR+cM3cFLhrHezmMEO5vXbjWIOaswbb1chGjpHtO8c0WPniA6cIyK+e0jEPSTqHlLfPaTAPST3Kjdxr3QT92o3ca94E/eqN3WvelP3qjd1r3pT96o3da96U/eqN72d6m2fnPvN48hykOH+Fu7Ht69bvOISP67dCgOy3fdOccMgXv9z9ePzd3sKJYcX1f1nM9b4SP3lT069nWJvnXqw8+J8y0R69cfjtc/v307FhtX/Xfa4n34uEpM='


@pytest.mark.parametrize('chunk_size', [1, 7, 128, 65536])
def test_captured_abstracttui_startup_never_proves_the_arithmetic_answer(chunk_size):
    raw = zlib.decompress(base64.b64decode(CAPTURE))
    assert hashlib.sha256(raw).hexdigest() == 'fea2d7259c4a0ebe787a68a6c7be873516aafb13bbd14ae9213f6c7bf38e055c'
    screen = pyte.Screen(100, 30)
    stream = pyte.ByteStream(screen)
    parser = _ControlStringFilter()
    for pos in range(0, len(raw), chunk_size):
        stream.feed(parser.feed(raw[pos:pos + chunk_size]))
        assert '42' not in '\n'.join(screen.display)
    assert 'Connected to Python harness' in '\n'.join(screen.display)
    stream.feed(parser.feed(b'\x1b[10;1H42'))
    assert '42' in '\n'.join(screen.display)


def test_saved_startup_reproduces_old_false_wait():
    raw = zlib.decompress(base64.b64decode(CAPTURE))
    screen = pyte.Screen(100, 30)
    stream = pyte.ByteStream(screen)
    observed = False
    for byte in raw:
        stream.feed(bytes([byte]))
        snapshot = '\n'.join(screen.display)
        observed |= '42' in snapshot and 'Connected to Python harness' in snapshot
    assert observed
    assert '42' not in '\n'.join(screen.display)


def test_real_pty_waits_for_post_input_response_not_startup_protocol(tmp_path):
    (tmp_path / 'app.py').write_text('''import sys, time
sys.stdout.write("\\x1b_Gi=4242,s=1,v=1,a=q,t=d,f=24;AAAA\\x1b\\\\READY\\n")
sys.stdout.flush()
input()
time.sleep(.35)
print("42", flush=True)
''')
    result = programs.run(tmp_path, {'command': 'python3 app.py'}, terminal_actions=[
        {'action': 'wait_for', 'text': 'READY', 'timeout': 3},
        {'action': 'send', 'text': 'compute six times seven\n'},
        {'action': 'wait_for', 'text': '42', 'timeout': 3},
        {'action': 'wait_exit', 'timeout': 3},
    ])
    assert result['passed'], result
    assert result['duration_s'] >= .35
    answer = result['terminal']['observations'][1]
    assert answer['passed'] and answer['after_input'] and not answer['matches_prior_input']
    assert 'Gi=' not in result['terminal']['screen']
    assert 'Gi=4242' in result['terminal']['transcript']  # Raw diagnostics unchanged.


def test_real_pty_protocol_only_cannot_satisfy_response_wait(tmp_path):
    (tmp_path / 'app.py').write_text('''import sys, time
sys.stdout.write("\\x1b_Gi=4242;AAAA\\x1b\\\\READY\\n")
sys.stdout.flush()
input()
time.sleep(3)
''')
    result = programs.run(tmp_path, {'command': 'python3 app.py'}, terminal_actions=[
        {'action': 'wait_for', 'text': 'READY', 'timeout': 2},
        {'action': 'send', 'text': 'compute six times seven\n'},
        {'action': 'wait_for', 'text': '42', 'timeout': .2},
    ])
    assert not result['passed']
    assert result['terminal']['failed_action']['index'] == 2
    assert result['terminal']['failed_action']['action'] == 'wait_for'
    assert '42' not in result['terminal']['screen']

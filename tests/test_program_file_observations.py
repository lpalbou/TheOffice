"""Final artifact observations use disposable fixtures, never live projects."""
import hashlib
import json
import os

import pytest

import theoffice.programs as programs


def by_path(report):
    return {row['path']: row for row in report['file_observations']}


def test_observes_unchanged_new_and_missing_files_before_cleanup(tmp_path):
    (tmp_path/'existing.txt').write_text('unchanged')
    (tmp_path/'app.py').write_text('from pathlib import Path\nPath("new.txt").write_text("new artifact")\n')
    result=programs.run(tmp_path,{'command':'python3 app.py'},observe_files=['existing.txt','new.txt','absent.txt'])
    assert result['passed'],result
    rows=by_path(result)
    assert rows['existing.txt']['text']=='unchanged'
    assert rows['new.txt']['text']=='new artifact' and rows['new.txt']['text_complete']
    assert rows['new.txt']['sha256']==hashlib.sha256(b'new artifact').hexdigest()
    assert rows['absent.txt']['exists'] is False and rows['absent.txt']['status']=='missing'
    assert 'existing.txt' not in [row['path'] for row in result['files']]
    assert not (tmp_path/'new.txt').exists()
    assert not list((tmp_path/'.runs').iterdir())


def test_large_binary_and_directory_do_not_claim_complete_text(tmp_path):
    (tmp_path/'large.txt').write_bytes(b'x'*(programs.OBSERVED_FILE_LIMIT+1))
    (tmp_path/'binary.dat').write_bytes(b'\xff\x00binary')
    (tmp_path/'folder').mkdir()
    rows={r['path']:r for r in programs.capture_file_observations(tmp_path,['large.txt','binary.dat','folder'])}
    assert rows['large.txt']['text_omission']=='size_limit' and 'sha256' not in rows['large.txt']
    assert rows['binary.dat']['text_omission']=='binary' and rows['binary.dat']['sha256']
    assert rows['folder']['type']=='directory'
    assert all(not row['text_complete'] and 'text' not in row for row in rows.values())


def test_symlink_ancestors_and_special_files_are_not_read(tmp_path):
    root=tmp_path/'workspace';root.mkdir()
    outside=tmp_path/'outside';outside.mkdir();(outside/'secret').write_text('OUTSIDE_SECRET')
    (root/'leaf').symlink_to(outside/'secret')
    (root/'parent').symlink_to(outside,target_is_directory=True)
    os.mkfifo(root/'pipe')
    rows=programs.capture_file_observations(root,['leaf','parent/secret','pipe'])
    assert all(row['status']=='refused' for row in rows)
    assert 'OUTSIDE_SECRET' not in json.dumps(rows)
    assert rows[0]['type']=='symlink' and rows[2]['type']=='special'


def test_external_hardlink_is_refused_without_reading(tmp_path,monkeypatch):
    root=tmp_path/'workspace';root.mkdir()
    outside=tmp_path/'outside.txt';outside.write_text('OUTSIDE_HARDLINK_CONTENT')
    os.link(outside,root/'linked.txt')
    monkeypatch.setattr(os,'read',lambda *args:pytest.fail('Hard-linked content was read'))
    row=programs.capture_file_observations(root,['linked.txt'])[0]
    assert row['status']=='refused' and not row['text_complete']
    assert 'text' not in row and 'sha256' not in row


def test_hardlink_added_between_stat_and_open_is_refused(tmp_path,monkeypatch):
    target=tmp_path/'out.txt';target.write_text('content')
    original_open=os.open
    def link_before_open(path,*args,**kwargs):
        if path=='out.txt':os.link(target,tmp_path/'second-link.txt')
        return original_open(path,*args,**kwargs)
    monkeypatch.setattr(os,'open',link_before_open)
    monkeypatch.setattr(os,'read',lambda *args:pytest.fail('New hard-linked content was read'))
    row=programs.capture_file_observations(tmp_path,['out.txt'])[0]
    assert row['status']=='refused' and 'text' not in row


def test_hardlink_added_during_read_does_not_return_content(tmp_path,monkeypatch):
    target=tmp_path/'out.txt';target.write_text('content')
    original_read=os.read
    def link_after_read(fd,size):
        data=original_read(fd,size)
        if data:os.link(target,tmp_path/'second-link.txt')
        return data
    monkeypatch.setattr(os,'read',link_after_read)
    row=programs.capture_file_observations(tmp_path,['out.txt'])[0]
    assert row['status']=='unavailable' and 'text' not in row and 'sha256' not in row


@pytest.mark.parametrize('paths',["file.txt",{},[None],['../outside'],['/etc/passwd'],['.secret'],
    ['dir/.secret'],['a//b'],['a/./b'],['a\\b'],['x\x00y'],['\ud800'],['same','same'],['x'*513],list(map(str,range(21)))])
def test_invalid_requests_fail_before_any_execution(tmp_path,monkeypatch,paths):
    monkeypatch.setattr(programs,'_execute',lambda *a,**k:pytest.fail('Invalid observation request executed application'))
    with pytest.raises(ValueError):programs.run(tmp_path,{'command':'python3 missing.py'},observe_files=paths)
    assert not (tmp_path/'.runs').exists()


def test_observed_secrets_are_redacted_and_marked(tmp_path):
    (tmp_path/'app.py').write_text('import os\nopen("out.txt","w").write(os.environ["TOKEN"])\n')
    result=programs.run(tmp_path,{'command':'python3 app.py'},observe_files=['out.txt'],environment_variables={'TOKEN':'private-value-125'})
    assert result['passed'],result
    row=by_path(result)['out.txt']
    assert row['text_redacted'] and row['text']=='[REDACTED]'
    assert 'private-value-125' not in json.dumps(result)


def test_compact_report_marks_shortened_observation_incomplete(tmp_path):
    (tmp_path/'long.txt').write_text('z'*3000)
    full={'file_observations':programs.capture_file_observations(tmp_path,['long.txt'])}
    compact=programs.compact_report(full,'run',2)
    assert full['file_observations'][0]['text_complete']
    assert not compact['file_observations'][0]['text_complete']
    assert compact['full_report']['trace_index']==2


def test_replaced_path_during_read_does_not_claim_stable_contents(tmp_path,monkeypatch):
    target=tmp_path/'out.txt';target.write_text('first')
    original_read=os.read
    def replace_after_read(fd,size):
        data=original_read(fd,size)
        if data:
            replacement=tmp_path/'replacement';replacement.write_text('second');replacement.replace(target)
        return data
    monkeypatch.setattr(os,'read',replace_after_read)
    row=programs.capture_file_observations(tmp_path,['out.txt'])[0]
    assert row['status']=='unavailable' and not row['text_complete'] and 'text' not in row

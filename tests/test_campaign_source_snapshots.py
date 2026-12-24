import json
import os
from pathlib import Path

import pytest

from scripts.campaign_acceptance import capture_source_snapshot
import theoffice.programs as programs


def test_private_snapshot_omits_endpoint_and_reuses_identical_source(tmp_path):
    site=tmp_path/'site';site.mkdir();(site/'references').mkdir()
    (site/'references'/'application-endpoint.json').write_text('private-credential')
    source=site/'run.sh';source.write_text('#!/bin/sh\necho ok\n');source.chmod(0o755)
    original=programs.manifest(site);parent=tmp_path/'receipts'
    receipt=capture_source_snapshot(site,parent,original);snapshot=Path(receipt['path'])
    assert programs.manifest(site)==original
    assert not (snapshot/'files/references/application-endpoint.json').exists()
    assert receipt['omitted']=={'references/application-endpoint.json':original['references/application-endpoint.json']}
    assert (snapshot/'files/run.sh').read_text()==source.read_text()
    assert (snapshot/'files/run.sh').stat().st_mode & 0o777 == 0o700
    assert (snapshot/'metadata.json').stat().st_mode & 0o777 == 0o600
    assert json.loads((snapshot/'metadata.json').read_text())['original_modes']['run.sh']==0o755
    assert capture_source_snapshot(site,parent,original)==receipt
    (snapshot/'files/run.sh').write_text('tampered')
    with pytest.raises(ValueError,match='modified'):capture_source_snapshot(site,parent,original)


def test_snapshot_rejects_symlinks_traversal_and_unexpected_files(tmp_path):
    site=tmp_path/'site';site.mkdir();(site/'a').write_text('a')
    parent=tmp_path/'receipts';hashes=programs.manifest(site)
    result=capture_source_snapshot(site,parent,hashes);snap=Path(result['path'])
    (snap/'files'/'hidden-extra').symlink_to(site/'a')
    with pytest.raises(ValueError,match='symlink'):capture_source_snapshot(site,parent,hashes)
    with pytest.raises(ValueError,match='unsafe'):capture_source_snapshot(site,tmp_path/'other',{'../escape':'a'})


def test_snapshot_refuses_changed_source_and_receipt_inside_project(tmp_path):
    site=tmp_path/'site';site.mkdir();file=site/'a';file.write_text('before');hashes=programs.manifest(site);file.write_text('after')
    with pytest.raises(ValueError,match='changed'):capture_source_snapshot(site,tmp_path/'receipts',hashes)
    with pytest.raises(ValueError,match='outside'):capture_source_snapshot(site,site/'receipt',programs.manifest(site))


def test_snapshot_nested_directories_are_private(tmp_path):
    site=tmp_path/'site';(site/'one'/'two').mkdir(parents=True)
    (site/'one'/'two'/'code.py').write_text('print(1)\n')
    snapshot=Path(capture_source_snapshot(site,tmp_path/'receipts',programs.manifest(site))['path'])
    for rel in ('files','files/one','files/one/two'):
        assert (snapshot/rel).stat().st_mode & 0o777 == 0o700
    assert (snapshot/'files/one/two/code.py').read_text()=='print(1)\n'


def test_snapshot_preserves_read_only_owner_permissions(tmp_path):
    site=tmp_path/'site';site.mkdir();source=site/'reference.txt'
    source.write_text('read only');source.chmod(0o444)
    result=capture_source_snapshot(site,tmp_path/'receipts',programs.manifest(site))
    snapshot=Path(result['path'])/'files'/'reference.txt'
    assert snapshot.stat().st_mode & 0o777 == 0o400
    assert not snapshot.stat().st_mode & 0o200
    assert snapshot.read_text() == source.read_text()
    assert capture_source_snapshot(site,tmp_path/'receipts',programs.manifest(site)) == result

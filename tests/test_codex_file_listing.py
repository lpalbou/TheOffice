"""Directory drill-down on list_files must preserve the whole visible tree."""
from collections import Counter
import json

import pytest

from theoffice.workfiles import file_listing
from theoffice.engine import Office


def read_all(paths, directory=''):
    found = []
    start = 0
    while True:
        response = file_listing(iter(paths), directory, start)
        assert len(response) <= 8450
        data = json.loads(response)
        if isinstance(data, list):
            assert start == 0
            found.extend(data)
            break
        for row in data['entries']:
            if isinstance(row, str):
                found.append(row)
                continue
            inside = read_all(paths, row['directory'])
            assert len(inside) == row['files']
            found.extend(inside)
        if data['next_start_index'] is None:
            break
        assert data['next_start_index'] > start
        start = data['next_start_index']
    assert len(set(found)) == len(found)
    return found


def test_small_listing_keeps_exact_json_and_snapshot_access():
    paths = ['index.html', 'accepted-builds/v1/index.html', 'dossier/reference.jpg', 'src/é.js']
    assert file_listing(iter(paths)) == json.dumps(paths)
    assert json.loads(file_listing(paths, 'accepted-builds/v1/')) == [paths[1]]
    assert file_listing([], 'unused') == '[]'


def test_saved_builds_leave_every_working_path_and_user_attachment_on_page_one():
    active = ['index.html', 'content/stage.js', 'src/accepted-builds/test.js', 'dossier/reference.jpg']
    past = [f'accepted-builds/{i}-v0-12345678/content/f{i2}.js' for i in range(120) for i2 in range(64)]
    paths = active + past + ['approved-designs/1/a.svg', 'node_modules/lib/index.js', 'run-output/check-7/shot-1.png']
    first = json.loads(file_listing(paths))
    assert first['total_files'] == len(paths)
    assert all(p in first['entries'] for p in active)
    assert {'directory': 'accepted-builds', 'files': len(past)} in first['entries']
    assert Counter(read_all(paths)) == Counter(paths)


def test_large_working_tree_and_one_very_wide_folder_are_paged_in_order():
    paths = [f'src/locale/étage-{i:04d}✨.txt' for i in range(1100)]
    paths += [f'materials-{i:04d}/x.json' for i in range(430)]
    paths += [f'work-{i:03d}.md' for i in range(550)]
    assert Counter(read_all(paths)) == Counter(paths)
    assert read_all(paths, 'src/locale/') == paths[:1100]
    assert json.loads(file_listing(paths, 'materials-000')) == []


@pytest.mark.parametrize('folder, index', [('/tmp', 0), ('..', 0), ('a/../b', 0), (False, 0), ('', True), ('', -1), ('', 4)])
def test_bad_directory_and_page(folder, index):
    with pytest.raises(ValueError):
        file_listing(['index.html'], folder, index)


def test_real_tool_hides_symlinks_and_hidden_files_and_does_not_change_qa(tmp_path):
    office = Office(tmp_path / 'room', llm=object())
    try:
        office.new_project('File lists')
        root = office.workspace
        hidden = root / '.private'
        hidden.write_text('note')
        (root / 'index.html').write_text('entry')
        (root / 'outside').symlink_to(tmp_path, target_is_directory=True)
        for i in range(200):
            p = root / f'accepted-builds/v{i}/src/a-long-name-for-the-screen.js'
            p.parent.mkdir(parents=True)
            p.write_text('saved')
        before = office.source_manifest()
        run = dict(id='l', agent='Linus', kind='task', task_id=None, cancel=False, trace=[])
        api = office.tools_for(office.agents['Linus'], run)['list_files']
        page = json.loads(api())
        assert 'index.html' in page['entries']
        assert {'directory': 'accepted-builds', 'files': 200} in page['entries']
        assert json.loads(api(directory='accepted-builds/v10')) == ['accepted-builds/v10/src/a-long-name-for-the-screen.js']
        assert json.loads(api(directory='outside')) == []
        assert '.private' not in api()
        assert office.source_manifest() == before
    finally:
        office.pool.shutdown(wait=True)
        office.preview_sites.shutdown()

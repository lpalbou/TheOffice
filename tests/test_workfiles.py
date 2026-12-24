"""One definition of the project's working files, shared by snapshots, runs, QA bindings and the IDE."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.workfiles import DEPENDENCY_DIRS, RESERVED_DIRS, SNAPSHOT_DIRS, iter_working_files, manifest
from theoffice.engine import Office


def tree(root, files):
    for rel, text in files.items():
        p = Path(root) / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)


class WorkingFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'ws'; self.outside = Path(self.tmp.name) / 'outside'
        tree(self.outside, {'secret.txt': 'outside the project'})
        tree(self.root, {
            'index.html': 'app', 'js/main.js': 'main',
            '.office.json': 'hidden file', '.qa/frame.png': 'hidden folder', 'js/.cache': 'nested hidden file',
            'accepted-builds/1-v1-aa/index.html': 'snapshot', 'approved-designs/d-v1-x/p.html': 'design',
            'dossier/brief.pdf': 'attachment',
            'src/accepted-builds/a.js': 'nested folder named like a snapshot', 'src/dossier/b.js': 'nested folder named dossier',
            'node_modules/lib/index.js': 'dependency', 'pkg/node_modules/dep.js': 'nested dependency',
        })
        os.symlink(self.outside / 'secret.txt', self.root / 'escape.txt')
        os.symlink(self.root / 'index.html', self.root / 'alias.html')
        os.symlink(self.outside, self.root / 'linked-dir')
        os.symlink(self.root / 'js', self.root / 'js-alias')

    def paths(self, **kwargs):
        return [rel for rel, _ in iter_working_files(self.root, **kwargs)]

    def test_default_set_is_regular_visible_files_outside_reserved_folders(self):
        self.assertEqual(self.paths(), ['index.html', 'js/main.js', 'node_modules/lib/index.js', 'pkg/node_modules/dep.js',
                                        'src/accepted-builds/a.js', 'src/dossier/b.js'])

    def test_hidden_files_and_folders_never_count(self):
        everything = self.paths(skip=())
        self.assertFalse([p for p in everything if any(part.startswith('.') for part in p.split('/'))], everything)

    def test_symlinks_are_never_followed_or_listed(self):
        everything = self.paths(skip=())
        for link in ('escape.txt', 'alias.html'): self.assertNotIn(link, everything)
        self.assertFalse([p for p in everything if p.startswith(('linked-dir/', 'js-alias/'))], everything)

    def test_skip_is_top_level_only_and_prune_is_any_depth(self):
        self.assertEqual(RESERVED_DIRS, SNAPSHOT_DIRS + ('dossier', 'run-output'))   # run-output: files a program run wrote and the team asked to keep
        snapshots_kept_out = self.paths(skip=SNAPSHOT_DIRS)
        self.assertIn('dossier/brief.pdf', snapshots_kept_out)
        self.assertFalse([p for p in snapshots_kept_out if p.startswith(SNAPSHOT_DIRS)])
        self.assertIn('src/accepted-builds/a.js', snapshots_kept_out)   # a folder that only shares the name
        everything = self.paths(skip=())
        for p in ('accepted-builds/1-v1-aa/index.html', 'approved-designs/d-v1-x/p.html', 'dossier/brief.pdf'): self.assertIn(p, everything)
        pruned = self.paths(prune=DEPENDENCY_DIRS)
        self.assertFalse([p for p in pruned if 'node_modules' in p.split('/')], pruned)
        self.assertIn('js/main.js', pruned)

    def test_paths_are_posix_relative_in_a_stable_order_and_files_are_real_paths(self):
        found = list(iter_working_files(self.root, skip=()))
        self.assertEqual(found, list(iter_working_files(self.root, skip=())))   # each folder's files, then its sorted subfolders
        self.assertEqual(self.paths(skip=())[:3], ['index.html', 'accepted-builds/1-v1-aa/index.html', 'approved-designs/d-v1-x/p.html'])
        for rel, p in found:
            self.assertFalse(rel.startswith('/') or '\\' in rel)
            self.assertEqual(p, self.root.resolve() / rel)

    def test_manifest_hashes_the_same_files_as_the_listing(self):
        m = manifest(self.root)
        self.assertEqual(list(m), self.paths())
        self.assertEqual(m['index.html'], hashlib.sha256(b'app').hexdigest())
        self.assertEqual(set(manifest(self.root, skip=(), prune=DEPENDENCY_DIRS)), set(self.paths(skip=(), prune=DEPENDENCY_DIRS)))
        (self.root / 'js/main.js').write_text('changed')
        self.assertNotEqual(manifest(self.root)['js/main.js'], m['js/main.js'])
        self.assertEqual(manifest(Path(self.tmp.name) / 'missing'), {})


class OfficeConsumers(unittest.TestCase):
    """Each consumer states which working files it means; one tree shows all of them at once."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.o = Office(self.tmp.name, llm=object()); self.o.new_project('Files')
        self.addCleanup(self.o.preview_sites.shutdown); self.addCleanup(self.o.pool.shutdown, wait=True)
        tree(self.o.workspace, {'index.html': 'app', 'dossier/brief.txt': 'brief', 'accepted-builds/1-v1-aa/index.html': 'saved',
                                'node_modules/lib.js': 'dependency', '.notes': 'hidden'})

    def test_qa_binding_ide_and_team_listing(self):
        self.assertEqual(set(self.o.source_manifest()), {'index.html', 'node_modules/lib.js'})   # what QA verdicts bind to
        listed = {f['path'] for f in self.o.file_index()['files']}
        self.assertEqual(listed, {'index.html', 'dossier/brief.txt'})                              # the IDE: inputs, no snapshots or dependencies
        run = dict(id='t1', kind='task', task_id=None, agent='Linus', cancel=False, trace=[])
        team = set(json.loads(self.o.tools_for(self.o.agents['Linus'], run)['list_files']()))
        self.assertTrue({'index.html', 'dossier/brief.txt', 'accepted-builds/1-v1-aa/index.html'} <= team)
        self.assertNotIn('.notes', team)

    def test_file_index_is_capped(self):
        tree(self.o.workspace, {f'many/{i:03}.txt': 'x' for i in range(5)})
        index = self.o.file_index(limit=3)
        self.assertTrue(index['truncated']); self.assertEqual(len(index['files']), 3)


if __name__ == '__main__':
    unittest.main()

"""One task per piece of work (0290): a task created with create_task that repeats an open task is refused, naming
that task and the two ways forward (add to it, or make the new one distinct); tasks the office creates itself are
never refused as repeats. The shapes are the Snake room's: #23 redid the specimen #18 had published, #15 re-ran #8."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theoffice.engine as engine
from theoffice.engine import Office
from theoffice.collaboration_policy import similar_task, mentioned_paths, is_artifact, produced_artifacts, DUPLICATE_TITLE
from test_engine import Fake


def board(*tasks):
    return [dict(id=i + 1, state='todo', **t) for i, t in enumerate(tasks)]


class SimilarTask(unittest.TestCase):
    def test_the_same_title_once_normalised_repeats_any_owner(self):
        tasks = board(dict(title='Research current Dragon Snake contract drift', owner='Mara'))
        self.assertEqual(similar_task('research current dragon-snake contract drift!', tasks, owner='Linus'), tasks[0])
        self.assertIsNone(similar_task('', tasks))

    def test_a_title_sharing_most_words_repeats_the_same_owner_only(self):
        tasks = board(dict(title='Create Dragon Snake visual specimen sheet', owner='Ada'), dict(title='Build the input module', owner='Linus'))
        self.assertEqual(DUPLICATE_TITLE, 0.6)
        self.assertEqual(similar_task('Create the Dragon Snake visual specimen', tasks, owner='Ada'), tasks[0])   # 5 of 6 words
        self.assertIsNone(similar_task('Create the Dragon Snake visual specimen', tasks, owner='Linus'))   # a teammate's work on the same thing
        self.assertEqual(similar_task('Create the Dragon Snake visual specimen', tasks), tasks[0])   # every owner when none is given
        # Small words aside: two modules of one owner are distinct ("build", "module" shared; "input" and "state" are not).
        self.assertIsNone(similar_task('Build the state module', tasks, owner='Linus'))
        self.assertIsNone(similar_task('Create standalone dragon HUD asset specimen', tasks, owner='Ada'))   # 3 of 9 words
        # The closest of several is named.
        tasks.append(dict(id=3, state='todo', title='Create Dragon Snake visual specimen', owner='Ada'))
        self.assertEqual(similar_task('Create Dragon Snake visual specimen page', tasks, owner='Ada')['id'], 3)

    def test_paths_and_artifacts(self):
        self.assertEqual(mentioned_paths('Revise only ./design/dragon-specimen.html, e.g. its HUD; read docs/architecture.md.', 'keep index.html v1.2'),
                         ['design/dragon-specimen.html', 'e.g', 'docs/architecture.md', 'index.html'])
        self.assertEqual([p for p in ('design/a.html', 'docs/notes.txt', 'assets/hero.svg', 'README.md', 'index.html', 'src/game.js', 'styles.css') if is_artifact(p)],
                         ['design/a.html', 'docs/notes.txt', 'assets/hero.svg', 'README.md'])
        task = dict(evidence=[dict(kind='file', path='index.html'), dict(kind='render', path='design/x.svg'), dict(kind='file', path='design/hud.svg')], preview='design/specimen.html')
        self.assertEqual(produced_artifacts(task), ['design/hud.svg', 'design/specimen.html'])


class Refusals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=Fake()); self.o.new_project('Snake')
        self.o.create_architecture_task('Theo')   # implementation tasks may be planned

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def create(self, title, owner, kind='audit', agent='Theo', **fields):
        run = dict(id='plan-' + kind, agent=agent, kind=kind, cancel=False)
        return json.loads(self.o.tools_for(self.o.agents[agent], run)['create_task'](title, owner, **fields))

    def produced(self, task, *paths, preview=''):
        for p in paths:
            self.o.path(p).parent.mkdir(parents=True, exist_ok=True); self.o.path(p).write_text('x')
            task['evidence'].append(dict(kind='file', path=p, time=engine.now()))
        if preview: task['preview'] = preview

    def test_a_near_identical_title_is_refused_naming_the_open_task(self):
        sheet = self.create('Create Dragon Snake visual specimen sheet', 'Ada', deliverable_type='design')
        before = len(self.o.tasks)
        with self.assertRaises(ValueError) as refused: self.create('Create the Dragon Snake visual specimen', 'Ada', deliverable_type='design')
        self.assertEqual(str(refused.exception),
                         f'Refused: “Create the Dragon Snake visual specimen” repeats open task #{sheet["id"]} “Create Dragon Snake visual specimen sheet” (Ada, todo): '
                         "its title shares 5 of 6 words with it, the same owner's. One task per piece of work: add what is new to "
                         f'#{sheet["id"]} instead: send_dm(recipient="Ada", task_id={sheet["id"]}, purpose="handoff", message="<the added acceptance criteria>") '
                         f'puts it in the brief of #{sheet["id"]}; if this is later work that builds on #{sheet["id"]}, list {sheet["id"]} in dependencies; '
                         f'otherwise make this task distinct: a title, and files, that say what it delivers that #{sheet["id"]} does not.')
        # The same title for another owner is still the same work; a task in review is added to after its review.
        self.o.task(sheet['id'])['state'] = 'review'
        with self.assertRaisesRegex(ValueError, rf'repeats open task #{sheet["id"]} .*\(Ada, review\): the same title\. .*#{sheet["id"]} is in review, and its review or the customer\'s decision returns it to Ada'):
            self.create('Create Dragon Snake visual specimen sheet', 'Linus', independent_of_architecture=True, independence_reason='A spike')
        self.assertEqual(len(self.o.tasks), before)   # nothing was created
        # The tool says so before anyone is refused.
        tool = self.o.tools_for(self.o.agents['Theo'], dict(id='t', agent='Theo', kind='chat', cancel=False))['create_task']
        self.assertIn('a title that repeats an open task, or a file the same owner\'s open task already produces, is refused', tool._tool_definition.parameters['title']['description'])

    def test_distinct_and_finished_work_is_accepted(self):
        sheet = self.create('Create Dragon Snake visual specimen sheet', 'Ada', deliverable_type='design')
        self.create('Create standalone dragon HUD asset specimen', 'Ada', deliverable_type='design')   # distinct
        self.create('Create the Dragon Snake visual specimen', 'Mara', deliverable_type='document')   # similar, another owner's
        self.create('Build the input module', 'Linus', independent_of_architecture=True, independence_reason='A scaffold')
        self.create('Build the state module', 'Linus', independent_of_architecture=True, independence_reason='A scaffold')
        # A finished or cancelled task is not open work: the Snake room's #25 repeated #21's title after #21 was done.
        self.o.task(sheet['id'])['state'] = 'done'
        again = self.create('Create Dragon Snake visual specimen sheet', 'Ada', deliverable_type='design')
        self.o.task(again['id'])['state'] = 'cancelled'
        self.create('Create Dragon Snake visual specimen sheet', 'Ada', deliverable_type='design')

    def test_naming_a_design_or_document_an_open_task_of_the_same_owner_produces_is_refused(self):
        # The Snake room's #23: Linus's #18 published design/dragon-specimen.html; a new Linus task to revise that file.
        specimen = self.o.create_task('Created reviewable visual specimen at design/dragon-specimen.html', owner='Linus'); specimen['state'] = 'review'
        self.produced(specimen, preview='design/dragon-specimen.html'); self.o.path('design').mkdir(exist_ok=True); self.o.path('design/dragon-specimen.html').write_text('x')
        with self.assertRaisesRegex(ValueError, rf'^Refused: “Make Dragon Snake visual specimen more original” repeats open task #{specimen["id"]} .*: '
                                                rf'#{specimen["id"]} already produces design/dragon-specimen.html, which this task names, and both are Linus\'s\.'):
            self.create('Make Dragon Snake visual specimen more original', 'Linus', independent_of_architecture=True, independence_reason='Design follow-up',
                        input_paths=['design/dragon-specimen.html'])
        # Named in the context only, it is the same.
        with self.assertRaisesRegex(ValueError, 'already produces design/dragon-specimen.html'):
            self.create('Give the specimen a stronger concept', 'Linus', independent_of_architecture=True, independence_reason='Design follow-up',
                        context='Revise only design/dragon-specimen.html.')
        # The Snake room's #15: Mara re-ran #8 ("Verify architecture compliance", open) on the review #8 wrote.
        audit = self.o.create_task('Verify architecture compliance and regression coverage', owner='Mara', deliverable_type='document')
        self.produced(audit, 'docs/architecture-compliance-review.md')
        with self.assertRaisesRegex(ValueError, 'already produces docs/architecture-compliance-review.md'):
            self.create('Re-run architecture compliance review for current Dragon Snake', 'Mara', deliverable_type='document',
                        input_paths=['docs/architecture.md', 'docs/architecture-compliance-review.md'])
        # Later work on the file that lists the task in its dependencies builds on it: accepted.
        self.create('Summarise the compliance findings for Linus', 'Mara', deliverable_type='document', dependencies=[audit['id']],
                    input_paths=['docs/architecture-compliance-review.md'])
        # Another owner reading the file is a consumer, not a repeat.
        self.create('Fix the contract drift the review found', 'Linus', independent_of_architecture=True, independence_reason='Small fix',
                    input_paths=['docs/architecture-compliance-review.md'])

    def test_code_is_shared_implementation_and_never_a_repeat_by_itself(self):
        # The Snake room's #17 and #22: harness scaffolds that read index.html while Linus's #3 (which wrote it) was open.
        upgrade = self.o.create_task('Upgrade Snake into dragon evolution gameplay', owner='Linus')
        self.produced(upgrade, 'index.html', 'src/game.js', preview='index.html')
        self.create('Scaffold deterministic Snake QA harness module', 'Linus', independent_of_architecture=True, independence_reason='A scaffold',
                    input_paths=['index.html', 'src/game.js'], context='Do not modify index.html.')

    def test_tasks_the_office_creates_are_exempt(self):
        original = self.create('Create Dragon Snake visual specimen sheet', 'Ada', deliverable_type='design')
        self.o.create_task('Create Dragon Snake visual specimen sheet', owner='Ada', deliverable_type='design')   # engine-internal creation
        # A manager message cannot bypass canonical duplicate checking by creating work implicitly.
        self.o.create_task('Implement the specimen HUD', owner='Linus')
        with self.assertRaisesRegex(ValueError,'Use create_task'):
            self.o.send_dm('Theo', 'Linus', 'Implement the specimen HUD.', task_id=original['id'], purpose='handoff')
        self.assertEqual([t['title'] for t in self.o.tasks if t['owner'] == 'Linus'], ['Implement the specimen HUD'])
        # An escalation for a task and version is the office's too.
        t = self.o.task(original['id']); t.update(state='review', review={'status': 'blocked'})
        self.o.escalate_review(t, 'QA could not test it')
        self.assertTrue(any(x.get('escalation_for') == t['id'] for x in self.o.tasks))


if __name__ == '__main__':
    unittest.main()

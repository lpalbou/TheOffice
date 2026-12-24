"""Customer feedback must remain current, complete, and decision-gated; feedback from the prototype goes to the owner of the work (0340)."""
import json
import pytest
from theoffice.engine import Office
from theoffice.context_packets import task_packet


def setup_feedback(tmp_path):
    office = Office(tmp_path, llm=object())
    office.new_project('Feedback race')
    target = office.create_task('Application', state='backlog')
    feedback = office.create_task('Customer feedback', owner='Theo', state='backlog',
                                 deliverable_type='document', audience='internal', context='Make heading green')
    feedback.update(state='ongoing', feedback_for=target['id'], feedback_target_version=target['version'])
    run = dict(id='coordination', agent='Theo', kind='task', task_id=feedback['id'],
               task_version=feedback['version'], cancel=False)
    return office, target, feedback, run


def test_unanswered_feedback_question_blocks_handoff(tmp_path):
    office, target, feedback, run = setup_feedback(tmp_path)
    office.project['customer_questions'] = [dict(id='question', question='Which color?',
        feedback_task_id=feedback['id'], feedback_task_version=feedback['version'])]
    try:
        with pytest.raises(ValueError, match='(?i)answer|question|decision'):
            office.delegate_feedback(run, 'Change the color without the requested answer')
        assert target['state'] == 'backlog' and not target['revisions']
    finally:
        office.pool.shutdown(wait=True)


def test_cancelled_target_is_not_resurrected(tmp_path):
    office, target, feedback, run = setup_feedback(tmp_path)
    office.update_task(target['id'], {'state': 'cancelled', 'cancellation_reason': 'Do not build this now'})
    try:
        with pytest.raises(ValueError):
            office.delegate_feedback(run, 'Apply older feedback')
        assert target['state'] == 'cancelled' and not target['revisions']
    finally:
        office.pool.shutdown(wait=True)


def test_target_changed_since_feedback_requires_reconciliation(tmp_path):
    office, target, feedback, run = setup_feedback(tmp_path)
    office.update_task(target['id'], {'context': 'A later customer decision changed this requirement'})
    try:
        with pytest.raises(ValueError, match='(?i)changed|version|reconcil|stale'):
            office.delegate_feedback(run, 'Apply the superseded requirement')
        assert target['state'] == 'backlog' and not target['revisions']
    finally:
        office.pool.shutdown(wait=True)


def test_two_queued_feedback_handoffs_preserve_both_active_requirements(tmp_path):
    office, target, first, run = setup_feedback(tmp_path)
    try:
        office.delegate_feedback(run, 'First requirement: green heading')
        second = office.create_task('Second feedback', owner='Theo', state='backlog',
                                    deliverable_type='document', audience='internal', context='Enlarge start button')
        second.update(state='ongoing', feedback_for=target['id'], feedback_target_version=target['version'])
        second_run = dict(id='second', agent='Theo', kind='task', task_id=second['id'],
                          task_version=second['version'], cancel=False)
        office.delegate_feedback(second_run, 'Second requirement: large start button')
        active = json.dumps(task_packet(target, brief=True))
        assert 'First requirement: green heading' in active
        assert 'Second requirement: large start button' in active
    finally:
        office.pool.shutdown(wait=True)


# ── Feedback from the prototype goes to the owner (0340) ──
# Blue at the audit: a bug report on #19 became Theo's task #20, 5 runs and 66 minutes later it had not reached Linus.

import base64
import threading
import urllib.error
import urllib.request
from functools import partial

PNG = 'data:image/png;base64,' + base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'\0' * 32).decode()


def room(tmp_path):
    office = Office(tmp_path, llm=object())
    office.new_project('Feedback to the owner')
    office.path('index.html').write_text('<button>Jump</button>')
    target = office.create_task('Platformer prototype', owner='Linus', state='backlog')
    target.update(state='review', preview='index.html', review={'status': 'complete', 'verdict': 'pass', 'source_files': office.source_manifest()})
    return office, target


def no_feedback_task(office):
    return not any(t.get('feedback_for') is not None or t['title'].startswith('Respond to customer feedback') for t in office.tasks)


def test_feedback_on_a_result_in_review_is_a_revision_for_its_owner_at_once(tmp_path):
    office, target = room(tmp_path)
    try:
        result = office.screen_feedback(target['id'], 'The hero falls through the floor after the second jump.', PNG, {'width': 960, 'height': 540}, target['version'])
        assert (result['owner'], result['action']) == ('Linus', 'revision') and 'Riley tests the change' in result['note']
        assert target['state'] == 'todo' and no_feedback_task(office)
        revision = target['revisions'][-1]
        assert (revision['author'], revision['status'], revision['screenshot']) == ('You', 'queued', result['screenshot'])
        assert revision['feedback'].startswith('The hero falls through the floor after the second jump.\nScreenshot: feedback/')
        assert '"width": 960' in revision['feedback'] and office.path(result['screenshot']).read_bytes().startswith(b'\x89PNG')
        assert result['screenshot'] in target['input_paths']                     # the owner's and Riley's runs see it
        [notice] = office.project['notices']
        assert notice['to'] == 'Theo' and 'went straight to Linus' in notice['text'] and notice['task_id'] == target['id']
        assert any(e['kind'] == 'feedback' and e['text'].startswith(f'Feedback on #{target["id"]}') and e['owner'] == 'Linus' for e in office.events)
        assert not [d for d in office.dms if d.get('recipient') == 'Theo']          # a notice, not a message
    finally:
        office.pool.shutdown(wait=True); office.preview_sites.shutdown()


def test_feedback_on_an_accepted_result_reopens_it_and_keeps_the_delivery(tmp_path):
    office, target = room(tmp_path)
    try:
        office.update_task(target['id'], {'state': 'done'})
        delivery = target['delivery_id']; assert office.project['deliveries'][-1]['id'] == delivery
        result = office.screen_feedback(target['id'], 'Now the jump is too floaty.', PNG, {}, target['version'])
        assert (result['action'], target['state'], target['revisions'][-1]['author']) == ('reopened', 'todo', 'You')
        assert target['reopened'][-1]['delivery_id'] == delivery and target['reopened'][-1]['accepted_by'] == 'customer'
        assert [d['id'] for d in office.project['deliveries']] == [delivery]           # the accepted build stays in the deliveries
        assert 'accepted_by' not in target and no_feedback_task(office)
    finally:
        office.pool.shutdown(wait=True); office.preview_sites.shutdown()


def test_feedback_on_work_under_way_joins_its_brief_and_reaches_the_run_at_its_next_turn(tmp_path):
    office, target = room(tmp_path)
    try:
        office.request_changes(target['id'], 'Add a double jump.')
        target['state'] = 'ongoing'
        run = dict(id='linus', agent='Linus', kind='task', task_id=target['id'], task_version=target['version'], created='2026-01-01T00:00:00+00:00')
        version = target['version']
        result = office.screen_feedback(target['id'], 'The double jump also needs a dust puff.', PNG, {}, version)
        assert (result['action'], target['state'], target['version']) == ('brief', 'ongoing', version)   # the run under way is not stopped
        assert 'Customer feedback (' in target['context'] and 'The double jump also needs a dust puff.' in target['context']
        assert 'reads them in the run under way' in result['note']
        news = office._customer_news(run)
        assert news.startswith('CUSTOMER FEEDBACK ON THIS TASK') and 'dust puff' in news
        assert office._customer_news(run) == ''                                  # once
        assert len(target['revisions']) == 1 and no_feedback_task(office)
        target['state'] = 'todo'
        assert office.screen_feedback(target['id'], 'And a sound.', PNG, {}, version)['note'].endswith('works on them in the next run on it.')
    finally:
        office.pool.shutdown(wait=True); office.preview_sites.shutdown()


def test_feedback_on_cancelled_work_goes_to_theo_who_decides(tmp_path):
    office, target = room(tmp_path)
    try:
        office.update_task(target['id'], {'state': 'cancelled', 'cancellation_reason': 'Replaced by the 3D prototype'})
        office._start = lambda a, prompt, kind, task_id=None, extra=None, defer=False: office.runs.setdefault('chat', dict(id='chat', agent=a['name'], kind=kind, prompt=prompt, status='queued'))
        result = office.screen_feedback(target['id'], 'I still want this one.', PNG, {}, target['version'])
        assert (result['action'], result['owner'], target['state']) == ('theo', 'Theo', 'cancelled')
        assert office.runs['chat']['agent'] == 'Theo' and 'which is cancelled' in office.runs['chat']['prompt'] and result['screenshot'] in office.runs['chat']['prompt']
        assert no_feedback_task(office)
    finally:
        office.pool.shutdown(wait=True); office.preview_sites.shutdown()


def test_the_route_sends_feedback_to_the_owner_and_refuses_a_stale_capture(tmp_path):
    from theoffice.server import Handler, OfficeHTTPServer
    office, target = room(tmp_path)
    saved = Handler.office, Handler.manager
    Handler.office, Handler.manager = office, None
    server = OfficeHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(tmp_path)))
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    def post(data):
        request = urllib.request.Request(f'http://127.0.0.1:{server.server_port}/api/screen-feedback', data=json.dumps(data).encode(), headers={'Content-Type': 'application/json'})
        try: return json.load(urllib.request.urlopen(request))
        except urllib.error.HTTPError as exc: return json.load(exc)
    try:
        stale = post(dict(project_id=office.project['id'], task_id=target['id'], task_version=target['version'] - 1, message='Old view', image=PNG))
        assert stale['error'] == 'The task changed since this preview was opened. Reopen it before sending feedback.'
        assert post(dict(project_id=office.project['id'], task_id=target['id'], task_version=None, message='No version', image=PNG))['error'] == stale['error']
        sent = post(dict(project_id=office.project['id'], task_id=target['id'], task_version=target['version'], message='Make the jump higher.', image=PNG, viewport={'width': 800}))
        assert sent['ok'] and (sent['result']['owner'], sent['result']['action']) == ('Linus', 'revision')
        assert target['revisions'][-1]['author'] == 'You' and no_feedback_task(office)
    finally:
        server.shutdown(); server.server_close(); thread.join()
        Handler.office, Handler.manager = saved
        office.pool.shutdown(wait=True); office.preview_sites.shutdown()

from theoffice.engine import Office


def test_recovery_does_not_dispatch_after_program_declaration_changes(tmp_path):
    office = Office(tmp_path, llm=object())
    try:
        office.new_project('Recovery contract')
        office.path('cli.py').write_text('print("ok")')
        task = office.create_task('CLI', owner='Linus', state='backlog', audience='internal')
        task.update(state='review', program={'command': 'python3 cli.py'}, review={'status': 'blocked'}, team_hold='Need verification')
        office.recover_verification()
        meeting = office.meetings[0]
        meeting['status'] = 'first'
        office._complete(office.agents['Theo'], {'kind': 'meeting', 'meeting': meeting}, 'Use old setup')
        task['program']['command'] = 'python3 cli.py --new-mode'
        meeting['status'] = 'second'
        office._complete(office.agents['Linus'], {'kind': 'meeting', 'meeting': meeting}, 'Proceed')
        assert task['state'] == 'review'
        assert task['verification_recovery']['status'] == 'failed'
    finally:
        office.pool.shutdown(wait=True)
        office.preview_sites.shutdown()


def test_pause_and_cancel_during_recovery_do_not_dispatch(tmp_path):
    office = Office(tmp_path, llm=object())
    try:
        office.new_project('Recovery stops')
        task = office.create_task('CLI', owner='Linus', state='backlog', audience='internal')
        task.update(state='review', program={'command': 'python3 cli.py'}, review={'status': 'blocked'}, team_hold='Needs verification')
        office.recover_verification()
        meeting = office.meetings[0]
        meeting['status'] = 'first'
        office._complete(office.agents['Theo'], {'kind': 'meeting', 'meeting': meeting}, 'Plan')
        meeting['status'] = 'second'
        office.project['paused_at'] = '2026-11-14T00:00:00+00:00'
        office._complete(office.agents['Linus'], {'kind': 'meeting', 'meeting': meeting}, 'Proceed')
        assert task['state'] == 'review'
        office.project.pop('paused_at')
        office.meetings.clear()
        office.recover_verification()
        meeting = office.meetings[0]
        meeting['status'] = 'second'
        office._complete(office.agents['Linus'], {'kind': 'meeting', 'meeting': meeting, 'cancel': True}, 'Proceed')
        assert task['state'] == 'review'
    finally:
        office.pool.shutdown(wait=True)
        office.preview_sites.shutdown()

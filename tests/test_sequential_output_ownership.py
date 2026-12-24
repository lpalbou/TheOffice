import pytest

from theoffice.engine import Office


@pytest.fixture
def office(tmp_path):
    o=Office(tmp_path,llm=object());o.new_project('Sequential ownership')
    yield o
    o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def revise(o,t):
    return o.revise_delivery_task('Theo',t['id'],'Deliver the next usable increment',
                                  ['The current increment works'],[],t['owner'],t['version'],
                                  output_paths=['src'])


@pytest.mark.parametrize('state',['todo','backlog'])
def test_waiting_transitive_consumer_does_not_block_upstream_revision(office,state):
    upstream=office.create_task('First increment',owner='Linus',state='backlog',output_paths=['src'])
    middle=office.create_task('Input handoff',owner='Mara',state='backlog',dependencies=[upstream['id']])
    consumer=office.create_task('Later increment',owner='Linus',state='backlog',dependencies=[middle['id']],output_paths=['src'])
    consumer['state']=state
    updated=revise(office,upstream)
    assert updated['output_paths']==['src'] and consumer['dependencies']==[middle['id']]


@pytest.mark.parametrize('state',['ongoing','review'])
def test_started_consumer_still_blocks_upstream_revision(office,state):
    upstream=office.create_task('First increment',state='backlog',output_paths=['src'])
    consumer=office.create_task('Later increment',state='backlog',dependencies=[upstream['id']],output_paths=['src'])
    consumer['state']=state
    with pytest.raises(ValueError,match='overlaps'): revise(office,upstream)


def test_unrelated_waiting_owner_still_blocks_overlap(office):
    upstream=office.create_task('First increment',state='backlog',output_paths=['src'])
    office.create_task('Other work',state='backlog',output_paths=['other'])
    with pytest.raises(ValueError,match='overlaps'):
        office.revise_delivery_task('Theo',upstream['id'],'Do work',['Works'],[],'Linus',upstream['version'],output_paths=['other'])

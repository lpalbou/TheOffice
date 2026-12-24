import base64
from concurrent.futures import ThreadPoolExecutor
import pytest
from theoffice.engine import Office


def test_dossier_is_persistent_and_isolated(tmp_path):
    office=Office(tmp_path)
    office.new_project('First','brief')
    first=office.project['id']
    with ThreadPoolExecutor(max_workers=4) as pool:
        items=list(pool.map(lambda i: office.add_attachment(f'{i}.txt',base64.b64encode(str(i).encode()).decode()),range(8)))
    assert len({x['id'] for x in items})==8
    office.new_project('Second')
    with pytest.raises(ValueError): office.attachment_paths([items[0]['id']])
    office.open_project(first)
    assert len(office.project['attachments'])==8
    assert open(office.attachment_paths([items[0]['id']])[0]).read()=='0'
    with pytest.raises(ValueError): office.add_attachment('../bad.txt','YQ==')
    with pytest.raises(ValueError): office.add_attachment('bad.pdf','YQ==')
    office.pool.shutdown()


def test_kickoff_is_idempotent_and_theme_persists(tmp_path):
    office=Office(tmp_path)
    office.new_project('Test','brief')
    office.project['delegate']=False   # Theo's kickoff itself: the delegate's intake before it has its own tests (test_customer_delegate.py)
    calls=[]
    office.start_chat=lambda *args: calls.append(args) or 'run'
    assert office.kickoff()==office.kickoff()=='run'
    assert len(calls)==1
    office.configure({'theme':'midnight'})
    first=office.project['id']
    assert Office(tmp_path).project['theme']=='midnight'
    office.new_project('Another')
    assert office.project['theme']=='atelier'
    office.open_project(first)
    assert office.project['theme']=='midnight'
    with pytest.raises(ValueError): office.configure({'theme':'invalid'})
    office.pool.shutdown()


def test_dossier_excluded_from_review_and_delivery(tmp_path):
    office=Office(tmp_path); office.new_project('Private')
    office.path('index.html').write_text('public')
    before=office.source_manifest()
    office.add_attachment('secret.txt','c2VjcmV0')
    assert office.source_manifest()==before
    t=office.create_task('app',state='backlog'); t.update(state='review',preview='index.html',review={'status':'complete','verdict':'pass','source_files':before})
    office.update_task(t['id'],{'state':'done'})
    delivery=office.project['deliveries'][0]
    assert not (office.workspace/'accepted-builds'/delivery['id']/'dossier').exists()
    office.pool.shutdown()


def test_docx_readable_and_kickoff_retry(tmp_path):
    import io, zipfile
    office=Office(tmp_path); office.new_project('Docs','brief')
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>Shared words</w:t></w:r></w:p></w:document>')
    item=office.add_attachment('brief.docx',base64.b64encode(buf.getvalue()).decode())
    for agent in office.agents.values():
        read=office.tools_for(agent,{})['read_file']
        assert 'Shared words' in read(item['path'])
    calls=[]
    def start(*args):
        run=f'run{len(calls)}'; calls.append(run); office.runs[run]={'id':run,'status':'failed'}; return run
    office.start_chat=start
    office.project['delegate']=False   # Theo's kickoff itself (see test_customer_delegate.py for the intake before it)
    assert office.kickoff()=='run0'
    office._save()
    assert office.projects()[0]['can_start']
    assert office.projects()[0]['kickoff_retryable']
    assert office.kickoff()=='run1'
    office.pool.shutdown()


def test_http_scoping_and_inactive_delivery(tmp_path):
    import json, threading, urllib.request, urllib.error, zipfile, io
    from functools import partial
    from theoffice.server import Handler, OfficeHTTPServer
    office=Office(tmp_path); office.new_project('First')
    first=office.project['id']; office.path('index.html').write_text('public')
    office.add_attachment('private.txt','c2VjcmV0')
    t=office.create_task('app',state='backlog'); t.update(state='review',preview='index.html',review={'status':'complete','verdict':'pass','source_files':office.source_manifest()})
    office.update_task(t['id'],{'state':'done'}); delivery=office.project['delivery_id']
    attachment=office.project['attachments'][0]['id']
    office.new_project('Second'); second=office.project['id']
    Handler.office=office
    server=OfficeHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(tmp_path)))
    thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        blob=urllib.request.urlopen(base+f'/api/archive?project_id={first}&delivery={delivery}').read()
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            assert any(x.endswith('index.html') for x in z.namelist())
            assert not any('dossier/' in x for x in z.namelist())
        with pytest.raises(urllib.error.HTTPError): urllib.request.urlopen(base+f'/api/attachment?id={attachment}&project_id={first}')
        req=urllib.request.Request(base+'/api/settings',data=json.dumps({'project_id':first,'theme':'loft'}).encode(),headers={'Content-Type':'application/json'})
        with pytest.raises(urllib.error.HTTPError): urllib.request.urlopen(req)
        assert office.project['theme']=='midnight'  # Second's own default (the theme no room used yet), untouched
        req=urllib.request.Request(base+'/api/attachments',data=json.dumps({'project_id':second,'name':'note.txt','data':'aGk='}).encode(),headers={'Content-Type':'application/json'})
        result=json.load(urllib.request.urlopen(req))['result']
        assert urllib.request.urlopen(base+f"/api/attachment?project_id={second}&id={result['id']}").read()==b'hi'
    finally:
        server.shutdown(); server.server_close(); thread.join(); office.pool.shutdown()


def test_chat_and_kickoff_keep_private_prompt_out_of_history(tmp_path):
    office=Office(tmp_path); office.new_project('Test','Make a game')
    office.project['delegate']=False   # Theo's kickoff itself (see test_customer_delegate.py for the intake before it)
    item=office.add_attachment('reference.txt','aGk=')
    prompts=[]
    def start(agent,prompt,kind,task_id=None,extra=None):
        prompts.append(prompt); return {'id':f'run{len(prompts)}'}
    office._start=start
    office.start_chat('Ada','Please use this',[item['id']])
    history=office.agents['Ada']['history'][-1]
    assert history['text']=='Please use this'
    assert history['attachments']==[{'id':item['id'],'name':'reference.txt'}]
    assert item['path'] in prompts[-1]
    office.kickoff()
    assert office.agents['Theo']['history'][-1]['text']=='Make a game'
    assert 'Start or resume the product requested below' in prompts[-1] and item['path'] in prompts[-1]
    office.pool.shutdown()


def test_pending_initial_attachments_survive_reload(tmp_path):
    office=Office(tmp_path); office.new_project('Pending','Build it',initial_attachment_names=['one.txt','two.txt'])
    office.project['delegate']=False   # Theo's kickoff itself (see test_customer_delegate.py for the intake before it)
    office.add_attachment('one.txt','aGk=')
    with pytest.raises(ValueError,match='two.txt'): office.kickoff()
    office.pool.shutdown()
    reopened=Office(tmp_path)
    assert reopened.project['pending_attachments']==['two.txt']
    with pytest.raises(ValueError,match='two.txt'): reopened.kickoff()
    reopened.add_attachment('two.txt','aGk=')
    reopened.start_chat=lambda *args: 'started'
    assert reopened.kickoff()=='started'
    reopened.pool.shutdown()


def test_legacy_work_cannot_be_started_again(tmp_path):
    office=Office(tmp_path)
    office.new_project('Existing', 'Build an app')
    office.create_task('Already planned', state='backlog')
    assert not office.projects()[0]['can_start']
    with pytest.raises(ValueError,match='already has work'):
        office.kickoff()

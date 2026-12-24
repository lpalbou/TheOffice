import json, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch
import pytest
from theoffice.engine import Office


def test_browser_tool_schema_on_actual_provider_wire(tmp_path):
    captured=[]
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            captured.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            body=json.dumps({'id':'local','object':'chat.completion','created':0,'model':'qwen/qwen3.8-27b','choices':[{'index':0,'message':{'role':'assistant','content':'OK'},'finish_reason':'stop'}],'usage':{'prompt_tokens':1,'completion_tokens':1,'total_tokens':2}}).encode()
            self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def log_message(self,*args):pass
    server=HTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    office=Office(tmp_path);office.new_project('Wire');office.configure({'base_url':f'http://127.0.0.1:{server.server_port}/v1','model':'qwen/qwen3.8-27b','reasoning':'off'})
    try:
        browser=office.tools_for(office.agents['Ada'],{})['browser_test']
        info=office.tools_for(office.agents['Theo'],{})['project_info']
        tools=office.tools_for(office.agents['Theo'],{})
        pty_tools=office.tools_for(office.agents['Linus'],{})
        office.client().generate('Inspect a page',tools=[browser,info,tools['create_task'],tools['resolve_stall'],pty_tools['run_program'],pty_tools['run_check'],pty_tools['edit_file']],thinking=False)
        tool=next(x for x in captured[0]['tools'] if x['function']['name']=='browser_test')
        schema=tool['function']['parameters']['properties']['actions']['items']
        assert schema['type']=='object' and schema['required']==['action']
        assert schema['properties']['action']['enum'] and 'selector' in schema['properties']
        info_schema=next(x for x in captured[0]['tools'] if x['function']['name']=='project_info')['function']['parameters']['properties']
        assert info_schema['trace_index']['type']=='integer' and info_schema['include_trace']['type']=='boolean'
        create_schema=next(x for x in captured[0]['tools'] if x['function']['name']=='create_task')['function']['parameters']['properties']
        decision_schema=next(x for x in captured[0]['tools'] if x['function']['name']=='resolve_stall')['function']['parameters']['properties']
        assert create_schema['dependencies']['items']['type']=='integer'
        assert create_schema['acceptance_criteria']['items']['type']=='string' and create_schema['input_paths']['items']['type']=='string'
        assert create_schema['delivery_scope']['enum']==['task','final']
        assert create_schema['review_mode']['enum']==['independent','handoff']
        assert set(create_schema['deliverable_type']['enum'])=={'application','design','document'}
        assert set(create_schema['owner']['enum'])==set(office.team())=={'Theo','Ada','Linus','Mara','Riley'}   # a task has an owner on the team; the customer's delegate owns none
        assert create_schema['output_paths']['items']['type']=='string'
        assert 'project root' in create_schema['output_paths']['description'] and 'overlap' in create_schema['output_paths']['description']
        assert decision_schema['replacement_ids']['items']['type']=='integer'
        for name in ('run_program','run_check'):
            wire_tool=next(x for x in captured[0]['tools'] if x['function']['name']==name)
            keys=wire_tool['function']['parameters']['properties']['terminal_actions']['items']['properties']['key']['enum']
            assert all('Ctrl+'+chr(c) in keys for c in range(ord('A'),ord('Z')+1))
            assert set(('Enter','Tab','Escape','Backspace','Up','Down','Left','Right'))<=set(keys)
            actions=wire_tool['function']['parameters']['properties']['terminal_actions']
            assert 'ANY substring of sent text' in actions['description'] and 'quoted in the prompt' in actions['description']
        edit_schema=next(x for x in captured[0]['tools'] if x['function']['name']=='edit_file')['function']['parameters']['properties']
        assert 'numbered' in edit_schema['diff']['description'] and 'pattern' in edit_schema['diff']['description']
    finally:office.pool.shutdown();server.shutdown();server.server_close();thread.join()


def test_browser_arguments_decode_only_unambiguous_json_and_reject_before_launch(tmp_path):
    office=Office(tmp_path);office.new_project('Inputs');task=office.create_task('Screen',state='backlog');task['preview']='index.html';office.path('index.html').write_text('<svg></svg>')
    run={'id':'abc','task_id':task['id'],'task_version':task['version'],'kind':'task','cancel':False}
    browser=office.tools_for(office.agents['Ada'],run)['browser_test']
    with patch('theoffice.engine.subprocess.run') as process:
        with pytest.raises(ValueError,match='object, not the string'):browser(['frobnicate the page'])
        with pytest.raises(ValueError,match='must be an object'):browser(['null'])
        with pytest.raises(ValueError,match='assert needs expression'):browser([{'action':'assert','reducedMotion':'reduce'}])
        with pytest.raises(ValueError,match='conflict'):browser([{'action':'assert','expression':'0','expected':0,'expected_value':False}])
        process.assert_not_called()
        process.return_value.returncode=0;process.return_value.stdout=json.dumps({'passed':True,'steps':[]});process.return_value.stderr=''
        browser(['{"action":"count","selector":"svg","value":1}'])
        sent=json.loads(process.call_args.kwargs['input'])
        assert sent['actions']==[{'action':'count','selector':'svg','value':1}]
        assert any('#FALLBACK' in e['text'] for e in office.events)
        browser([{'action':'assert','expression':'undefined'}])   # no expected value: evaluated, not asserted (0320)
        assert json.loads(process.call_args.kwargs['input'])['actions']==[{'action':'evaluate','expression':'undefined'}]
        for value in (False,0,None):
            browser([{'action':'assert','expression':json.dumps(value),'expected_value':value}])
            assert json.loads(process.call_args.kwargs['input'])['actions']==[{'action':'assert','expression':json.dumps(value),'expected':value}]
    office.pool.shutdown()


def test_live_runner_compatibility_uses_real_assertions(tmp_path):
    import subprocess
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from pathlib import Path
    root=tmp_path/'project';root.mkdir();(root/'index.html').write_text('<html><body><svg></svg></body></html>')
    # Previews are sites served at the root of their own origin (preview.py).
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(root)))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    runner=Path(__file__).resolve().parents[1]/'src'/'theoffice'/'browser'/'browser-check.mjs';url=f'http://127.0.0.1:{server.server_port}/index.html'
    def check(actions):
        proc=subprocess.run(['node',str(runner)],input=json.dumps({'url':url,'actions':actions}),text=True,capture_output=True,check=True)
        return json.loads(proc.stdout)
    try:
        passed=check(['{"action":"count","selector":"svg","value":1}'])
        assert passed['passed'] and passed['steps'][0]['passed'] and '#FALLBACK' in passed['warnings'][0]
        assert passed['coverage']=={'browser_interaction':False,'assertion':True}
        assert 'press' in passed['review_hint']
        interactive=check([{'action':'press','key':'Tab'},{'action':'count','selector':'svg','value':1}])
        assert interactive['passed'] and interactive['coverage']=={'browser_interaction':True,'assertion':True}
        assert 'review_hint' not in interactive
        failed=check(['{"action":"count","selector":"svg","value":2}'])
        assert not failed['passed'] and not failed['steps'][0]['passed']
        for value in (False, 0, None, "TITLE"):
            result=check([{'action':'assert','expression':json.dumps(value),'expected_value':value}])
            assert result['passed'], result
        missing=check([{'action':'assert','expression':'undefined'}])
        assert missing['error_kind']=='invalid_arguments' and not missing['steps']
        conflict=check([{'action':'assert','expression':'0','expected':0,'expected_value':False}])
        assert conflict['error_kind']=='invalid_arguments'
        mismatch=check([{'action':'assert','expression':'1','expected_value':0}])
        assert not mismatch['passed'] and mismatch['steps'][0]['actual']==1
        invalid=check(['count:svg:5'])
        assert not invalid['passed'] and invalid['error_kind']=='invalid_arguments' and 'object' in invalid['errors'][0]
    finally:server.shutdown();server.server_close();thread.join()


def test_live_runner_listens_to_the_page_sound(tmp_path):
    """The ear: a page that starts an oscillator on Enter is heard by the listen step (loudness, no silence, a fingerprint); a silent page is reported silent."""
    import subprocess
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from pathlib import Path
    root=tmp_path/'project';root.mkdir()
    (root/'index.html').write_text('<html><body><p>press Enter</p><script>let ctx;document.addEventListener("keydown",e=>{if(e.key!=="Enter"||ctx)return;ctx=new AudioContext();'
                                   'const o=ctx.createOscillator();o.frequency.value=440;const g=ctx.createGain();g.gain.value=0.3;o.connect(g);g.connect(ctx.destination);o.start();ctx.resume();});</script></body></html>')
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(root)))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    runner=Path(__file__).resolve().parents[1]/'src'/'theoffice'/'browser'/'browser-check.mjs';url=f'http://127.0.0.1:{server.server_port}/index.html'
    def check(actions):
        proc=subprocess.run(['node',str(runner)],input=json.dumps({'url':url,'actions':actions}),text=True,capture_output=True,check=True)
        return json.loads(proc.stdout)
    try:
        quiet=check([{'action':'listen','ms':600}])
        assert quiet['steps'][0]['passed'] and quiet['steps'][0]['sound']['contexts']==0, quiet['steps'][0]
        assert quiet['first_screen']=='press Enter', quiet.get('first_screen')   # the screen the entry opened on, as text, in every report
        heard=check([{'action':'press','key':'Enter'},{'action':'listen','ms':1500}])
        sound=heard['steps'][1]['sound']
        assert sound['contexts']==1 and sound['samples']>=10, sound
        assert sound['rms_mean']>0.05 and sound['silent_share']<0.3, sound
        assert len(sound['fingerprint'])==8 and max(sound['fingerprint'])>0, sound
        # A voice pool of <audio> elements playing a generated clip (Aurora · art 2 made its sound this way) is heard too.
        import math, struct, base64
        rate=8000; frames=b''.join(struct.pack('<h', int(12000*math.sin(2*math.pi*330*i/rate))) for i in range(rate))
        wav=b'RIFF'+struct.pack('<I',36+len(frames))+b'WAVEfmt '+struct.pack('<IHHIIHH',16,1,1,rate,rate*2,2,16)+b'data'+struct.pack('<I',len(frames))+frames
        (root/'media.html').write_text('<html><body><p>press Enter</p><script>const a=new Audio("data:audio/wav;base64,%s");a.loop=true;document.addEventListener("keydown",e=>{if(e.key==="Enter")a.play();});</script></body></html>' % base64.b64encode(wav).decode())
        proc=subprocess.run(['node',str(runner)],input=json.dumps({'url':url.replace('index.html','media.html'),'actions':[{'action':'press','key':'Enter'},{'action':'listen','ms':1500}]}),text=True,capture_output=True,check=True)
        media=json.loads(proc.stdout)['steps'][1]['sound']
        assert media['media']['plays']>=1 and media['media']['tapped']==1, media
        assert media['rms_mean']>0.02 and media['silent_share']<0.3, media
        # A file-origin page (origin="file": a product opened by double-click) is heard too: a media element from disk is opaque to Web Audio (routed, it read exact
        # zeros and a room was told four rounds running that its offline audio was silent: Aurora art 3, 22 December), so it is counted as audible, by name, not routed.
        (root/'tone.wav').write_bytes(wav)
        (root/'media-file.html').write_text('<html><body><p>press Enter</p><script>let a;document.addEventListener("keydown",e=>{if(e.key!=="Enter"||a)return;a=new Audio("tone.wav");a.loop=true;a.play().catch(()=>{});});</script></body></html>')
        proc=subprocess.run(['node',str(runner)],input=json.dumps({'url':'file://'+str(root/'media-file.html'),'file_root':str(root),'upload_root':str(root),'actions':[{'action':'press','key':'Enter'},{'action':'wait','ms':400},{'action':'listen','ms':1500}]}),text=True,capture_output=True,check=True)
        offline=json.loads(proc.stdout)['steps'][2]['sound']
        assert offline['media']['plays']>=1 and offline['media']['unrouted']==1 and offline['media']['audible_share']>0.5 and 'tone.wav' in offline['media']['playing'], offline
        assert 'play audibly from disk' in offline.get('note',''), offline
    finally:
        server.shutdown();server.server_close()

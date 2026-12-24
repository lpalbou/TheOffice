"""Isolated browser fixture; never contacts a model endpoint.

`--wall` adds the left wall's state: Mara's architecture (a real docs/architecture.md and its three diagrams, agreed by
the three reviewers), `consulting: None` on every agent, and two of Ada's designs that the office itself lists in
`state.designs` from their real files: an approved one (its presentation page, whose first picture is the palette, and
two images, in its frozen copy under approved-designs/) and a proposal (four images under assets/ and a page the office
has drawn with render_file). design/notes.md is there for tests that add a document, and design/sheets/ holds six more
sketches for tests that fill the board. Two of Ada's designs are off the wall (0310), each through the office's own
path: "Moor biome, first take", superseded (Moor biome art wrote its sky again), and "Fog study", which Theo retired with
a reason; `POST /api/design` restores them through the office. Tests change the state per poll when they need other
values.

`--power` makes the room dark: `state.power` as the engine reports an unreachable model endpoint (TheForge, every
teammate affected), and `POST /api/power {project_id, action: "probe"}` answers like the office's probe without
contacting anything: the first probe finds the endpoint still down, the next one finds it back and relights the room.
`--brownout` is the same with low power: the endpoint answers but its loaded context window (8,192 tokens) is smaller
than the team's requests (about 9,300), `state.power.kind` "brownout", with the engine's reason.

`--closed` adds a closed room, "Old studio", beside the room under test, and closing or reopening it through
`POST /api/project {id, action: "close"|"reopen"}` works like the office's (the single-room fixture keeps the other
room on disk, so the route toggles its saved state).

`--paused` adds a room the office paused, "Quiet studio", beside the room under test. In every mode `POST /api/project
{id, action: "pause"|"resume"}` pauses or resumes any open room: the room under test through the office itself, another
room through its saved state (the single-room fixture keeps it on disk), so `state.projects` reports `paused` and status
"paused" as the office computes them.
`--paused-here` pauses the room under test as the engine does (`pause_project`: `state.projects[i].status` "paused");
`POST /api/project {id, action: "resume"}` resumes it through the office's own route. `--delivered` accepts "Review sample" as the customer
does (its build saved under accepted-builds/, the room's status "delivered", no other open task) and leaves no
celebration, as an acceptance from more than ten minutes ago; `--celebration` is the same acceptance just made, so
`state.project.celebration` is the engine's record of it ({delivery_id, task_id, title, at}).

`--heavy` is a room after days of work (0350), served as the office serves its rooms (server.py's OfficeRooms, so a
click on a room in the office selects it): the room under test carries 1,000 history entries per teammate (the oldest
says "HEAVY-OLDEST <name>"), 150 finished runs of 200 trace entries each (`heavy-run-000` to `heavy-run-149`, the last
entry says "HEAVY-TRACE-END <n>"; each of Linus's 30 runs has Theo's check-in "HEAVY-CHECKIN <n>") and 4,000 events (the oldest says "HEAVY-EVENT 0000"), about 20 MB saved (its
polled state used to be as large); a light room, "Second studio", stands beside it.

In every mode the room has usage statistics (0300), recorded through the engine's own paths: model turns of each
teammate (`Office._count_usage`; 1,782,900 tokens in and 372,620 out for the room, Linus 1,170,000 / 339,500 over two
runs), and the tasks' creators: QA cards 01–10 and "Review sample" by Theo, 11–12 by Mara, 13–15 by the customer, the
rest by the office. `state.project.elapsed_seconds` counts from the fixture's start."""
import math
import struct
from datetime import datetime, timedelta, timezone
import sys
import tempfile
import threading
import time
import zlib
import json
from pathlib import Path
from urllib.parse import urlparse
from functools import partial
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from theoffice.server import Handler, HERE, OfficeHTTPServer
from theoffice.engine import Office, OfficeRooms, now
from test_engine import response,call
class Model:
    def generate(self,*args,**kw):
        messages=kw.get('messages',[])
        if messages and messages[-1]['role']=='user' and '\n\nREVIEW task' in messages[-1]['content']:   # after the PROJECT STATUS (0330)
            return response(calls=[call('browser_test',actions=[{'action':'click','role':'button','name':'Try me'},{'action':'text','selector':'button','value':'Works'}])])
        if messages and messages[-1].get('name')=='browser_test':
            return response(calls=[call('finish_review',verdict='pass',summary='Clicked Try me and asserted Works.')])
        if messages and messages[-1]['role']=='user' and 'walk' in messages[-1]['content'].lower():
            return response(calls=[call('whiteboard_write',text='Browser test: a real board note.')])
        return response('Ready to help.')

DIAGRAMS=[
 ('Modules and data flow','flowchart LR\n  subgraph UI["Browser"]\n    View["Board view"] --> Store["State store"]\n  end\n  subgraph Core["Game core"]\n    Rules["Rules engine"] --> Score["Scoring"]\n  end\n  Store -- "moves" --> Rules\n  Score -- "events" --> Store\n  Rules --> Save[("Saved games")]'),
 ('A turn, step by step','sequenceDiagram\n  participant P as Player\n  participant V as Board view\n  participant R as Rules engine\n  P->>V: drags a piece\n  V->>R: propose move\n  R-->>V: legal, new state\n  V-->>P: animates the move'),
 ('Game states','stateDiagram-v2\n  [*] --> Setup\n  Setup --> Playing: start\n  Playing --> Paused: pause\n  Paused --> Playing: resume\n  Playing --> Finished: last move\n  Finished --> [*]'),
]
PALETTE='''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400"><rect width="640" height="400" fill="#f6f1e4"/>
<text x="40" y="64" font-family="Helvetica, Arial, sans-serif" font-size="30" font-weight="700" fill="#1f2d2b">Palette and type</text>
<g font-family="Helvetica, Arial, sans-serif" font-size="15" fill="#1f2d2b">
<rect x="40" y="96" width="120" height="150" rx="14" fill="#2f5d50"/><text x="40" y="276">Forest #2F5D50</text>
<rect x="184" y="96" width="120" height="150" rx="14" fill="#e3a54a"/><text x="184" y="276">Amber #E3A54A</text>
<rect x="328" y="96" width="120" height="150" rx="14" fill="#d9644a"/><text x="328" y="276">Clay #D9644A</text>
<rect x="472" y="96" width="120" height="150" rx="14" fill="#a9c6d8"/><text x="472" y="276">Sky #A9C6D8</text></g>
<text x="40" y="340" font-family="Georgia, serif" font-size="34" fill="#1f2d2b">Aa Display · Georgia</text></svg>'''
PRESENTATION='''<!doctype html><title>Brand palette and type</title><style>body{margin:0;font:16px/1.5 Helvetica,Arial,sans-serif;color:#1f2d2b;background:#f6f1e4}header{padding:40px 48px;background:#2f5d50;color:#f6f1e4}main{padding:32px 48px}img{max-width:100%}</style>
<header><h1 id="presentation-title">Brand palette and type</h1><p>Four colours and one display face for the whole product.</p></header><main><img src="palette.svg" alt="Palette"></main>'''
def heavy(office):
    """A day of work's records in `office`'s room (0350, `--heavy`), as the engine writes them: chat runs whose traces read
    and answer, each teammate's conversation with the tool calls and results of those runs, the room's events."""
    # The day's work is the team's: the customer's delegate, in a room that has her, takes no chat and no check-in.
    start=datetime.now(timezone.utc)-timedelta(days=3);names=list(office.team())
    stamp=lambda seconds:(start+timedelta(seconds=seconds)).isoformat(timespec='seconds')
    source=lambda n:''.join(f'{i:3}: const value{i} = load("level-{i}.json"); // a line of a file the agent read\n' for i in range(n))
    for i in range(150):
        rid=f'heavy-run-{i:03}';agent=names[i%len(names)];base=i*400
        trace=[dict(kind='request',time=stamp(base),text=f'HEAVY-REQUEST {i}: continue the level loader.')]
        for j in range(1,199):
            if j%3==1: trace.append(dict(kind='tool_call',time=stamp(base+j),name='read_file',arguments={'path':f'js/module{j%17}.js'},tool_call_id=f'{rid}-{j}'))
            elif j%3==2: trace.append(dict(kind='tool_result',time=stamp(base+j),name='read_file',text=source(12),tool_call_id=f'{rid}-{j-1}'))
            elif j==99 and agent=='Linus': trace.append(dict(kind='checkin',agent='Theo',time=stamp(base+j),text=f'HEAVY-CHECKIN {i}: split the loader by level.',decision='direction'))
            else: trace.append(dict(kind='response',time=stamp(base+j),text=f'Step {j}: module {j%17} reads its level as planned; next one.'))
        trace.append(dict(kind='response',time=stamp(base+199),text=f'HEAVY-TRACE-END {i}'))
        office.runs[rid]=dict(id=rid,agent=agent,kind='chat',status='completed',created=stamp(base),finished=stamp(base+199),steps=66,cancel=False,trace=trace,
                              configuration=dict(model='fixture',reasoning='off',turn_limit=50),usage=dict(input_tokens=90000,output_tokens=4000,turns=66))
    for n,name in enumerate(names):
        entries=[];run=f'heavy-run-{n:03}'
        for k in range(1000):
            t=stamp(n*7+k*170);entry=dict(id=f'heavy-{name}-{k:04}',time=t)
            if k==0: entry.update(kind='user',text=f'HEAVY-OLDEST {name}: where does the level loader stand?')
            elif k%4==1: entry.update(kind='tool',text=f'Calling read_file · {{"path": "js/module{k%17}.js"}}',run_id=run,tool_call_id=f'h{k}',tool_kind='tool_call',name='read_file',arguments={'path':f'js/module{k%17}.js'})
            elif k%4==2: entry.update(kind='tool',text='read_file → '+source(12),run_id=run,tool_call_id=f'h{k-1}',tool_kind='tool_result',name='read_file',result=source(12))
            else: entry.update(kind='agent',text=f'{name} · note {k}: module {k%17} loads its level; the next module follows.')
            entries.append(entry)
        office.agents[name]['history'][:0]=entries
    for k in range(4000):
        agent=names[k%len(names)]
        office.events.append(dict(id=f'heavy-event-{k:04}',time=stamp(k*60),agent=agent,kind='tool' if k%4 else 'agent',
                                  text=f'HEAVY-EVENT {k:04}' if k==0 else ('read_file → '+source(8) if k%4 else f'{agent}: step {k} of the loader is done.')))
    office.events.sort(key=lambda e:e['time'])


def png(width,height,pixel):
    rows=b''.join(b'\x00'+bytes(c for x in range(width) for c in pixel(x,y)) for y in range(height))
    chunk=lambda kind,data:struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(rows,9))+chunk(b'IEND',b'')
def scene(x,y):
    if (x-330)**2+(y-90)**2<44**2: return (243,196,92)
    if y>240+18*math.sin(x/31+1): return (47,93,80)
    if y>210+28*math.sin(x/55): return (63,112,92)
    t=y/320; return (169+60*t,198+30*t,216+20*t)
def hero(x,y):
    samples=[scene(x+dx,y+dy) for dx in (.25,.75) for dy in (.25,.75)]
    return tuple(int(sum(c[i] for c in samples)/4) for i in range(3))
def sky(x,y):
    t=y/160; return (int(222-90*t),int(150+20*t),int(120+90*t)) if y<110+10*math.sin(x/19) else (58,74,70)
def fog(x,y):
    v=int(130+90*math.sin(x/23)*math.cos(y/17)); return (v,v,min(255,v+16))
SKETCH='''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300"><rect width="400" height="300" fill="{bg}"/>
<path d="M0 220 Q100 {peak} 200 210 T400 200 V300 H0Z" fill="{ink}"/><circle cx="{sun}" cy="70" r="32" fill="#f3c45c"/>
<text x="20" y="40" font-family="Helvetica, Arial, sans-serif" font-size="24" font-weight="700" fill="#1f2d2b">{title}</text></svg>'''
BIOME='''<!doctype html><title>Moor biome</title><style>body{margin:0;font:16px/1.5 Helvetica,Arial,sans-serif;background:#26332f;color:#eef}
header{padding:28px 40px;background:linear-gradient(#556e63,#26332f)}main{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;padding:20px 40px}
main div{height:120px;border-radius:10px}</style><header><h1 id="biome-title">Moor biome</h1><p>Sky, hills, trees and fog: four layers.</p></header>
<main><div style="background:#d88a6f"></div><div style="background:#4f6b5c"></div><div style="background:#2f4a3f"></div><div style="background:#c9cbd6"></div></main>'''
NOTES='# Moor notes\n\nThe moor is ash and ember: low hills under a burning sky.\n\n## Layers\n\n- Sky gradient, warm at the horizon\n- Hills in two greens\n'

with tempfile.TemporaryDirectory() as tmp:
    app=Office(tmp,llm=Model());app.new_project('Interaction checks','An isolated workspace for browser testing.')
    WALL={}
    if '--wall' in sys.argv:
        docs=app.workspace/'docs';docs.mkdir(parents=True,exist_ok=True);design=app.workspace/'design';design.mkdir(parents=True,exist_ok=True)
        (docs/'architecture.md').write_text('# Architecture\n\n'+''.join(f'## {title}\n\n```mermaid\n{source}\n```\n\n' for title,source in DIAGRAMS))
        (design/'palette.svg').write_text(PALETTE);(design/'presentation.html').write_text(PRESENTATION);(design/'hero.png').write_bytes(png(480,320,hero))
        biome=app.workspace/'assets'/'biome';biome.mkdir(parents=True)
        (biome/'sky.png').write_bytes(png(240,160,sky));(biome/'fog.png').write_bytes(png(240,160,fog))
        (biome/'hills.svg').write_text(SKETCH.format(bg='#e9dcc3',ink='#4f6b5c',peak=120,sun=310,title='Hills'));(biome/'trees.svg').write_text(SKETCH.format(bg='#dfe8e4',ink='#2f4a3f',peak=150,sun=90,title='Trees'))
        (design/'biome.html').write_text(BIOME);(design/'notes.md').write_text(NOTES)
        sheets=design/'sheets';sheets.mkdir()
        for i,(bg,ink) in enumerate((('#f1e3c8','#7a5a3a'),('#dfe9f1','#3a5a7a'),('#e9f1df','#4a7a3a'),('#f1dfe9','#7a3a5a'),('#efe9d6','#5a4a2a'),('#dde4e2','#2a4a44'))):
            (sheets/f'sheet-{i+1}.svg').write_text(SKETCH.format(bg=bg,ink=ink,peak=110+12*i,sun=60+50*i,title=f'Sheet {i+1}'))
        (sheets/'fog-study.svg').write_text(SKETCH.format(bg='#e6e8ec',ink='#8a93a0',peak=140,sun=320,title='Fog study'))
    DELIVERED='--delivered' in sys.argv or '--celebration' in sys.argv
    if not DELIVERED:
        for i in range(45):app.create_task(f'QA card {i+1:02}',state='backlog',created_by='Theo' if i<10 else 'Mara' if i<12 else 'customer' if i<15 else 'office')
    t=app.create_task('Review sample',state='backlog',created_by='Theo');t.update(state='review',solution='The team added a Try me button with a visible confirmation.',review={'status':'complete','verdict':'pass','text':'Ready for a human.'},preview='index.html')
    (app.workspace/'index.html').write_text('<button onclick="this.textContent=\'Works\'">Try me</button>');t['review']['source_files']=app.source_manifest();app._save()
    # Usage statistics (0300): each teammate's model turns, counted as the engine counts a run's turns (runs of their own,
    # kept out of state.runs so no workstation shows them).
    USAGE={'Theo':[[(182_400,6_120)],[(240_000,4_300)]],'Ada':[[(96_000,12_400)]],'Linus':[[(1_020_000,301_500)],[(150_000,38_000)]],'Mara':[[(64_000,8_200)]],'Riley':[[(30_500,2_100)]]}
    with app.lock:
        for name,runs in USAGE.items():
            for turns in runs:
                run={}
                for inp,out in turns: app._count_usage(name,{'prompt_tokens':inp,'completion_tokens':out},run)
        app._save()
    if '--wall' in sys.argv:
        # Ada's work as her runs record it: each written file in the task's evidence, the published page as its preview.
        start=datetime.now(timezone.utc)-timedelta(hours=1);clock=iter(range(100))
        def wrote(task,*paths):
            for rel in paths: task['evidence'].append({'kind':'file','path':rel,'time':(start+timedelta(minutes=next(clock))).isoformat(timespec='seconds')})
        brand=app.create_task('Brand palette and type',owner='Ada',deliverable_type='document',state='backlog')
        wrote(brand,'design/hero.png','design/palette.svg','design/presentation.html');brand.update(state='done',version=2,preview='design/presentation.html',solution='Four colours and one display face.')
        app.attach_design_contract(brand,app.create_task('Implement the brand look',state='backlog'))
        # The first take on the moor drew its sky before Moor biome art drew it again: superseded by it (0310).
        first_take=app.create_task('Moor biome, first take',owner='Ada',deliverable_type='design',state='backlog');wrote(first_take,'assets/biome/sky.png');first_take['state']='done'
        moor=app.create_task('Moor biome art',owner='Ada',deliverable_type='application',state='backlog')
        wrote(moor,'assets/biome/sky.png','assets/biome/hills.svg','assets/biome/trees.svg','assets/biome/fog.png','design/biome.html');moor['preview']='design/biome.html'
        # The page as the office draws it for the team (render_file), so its print is that picture.
        app.tools_for(app.agents['Ada'],dict(id='fixture-render',agent='Ada',kind='task',task_id=moor['id'],task_version=moor['version'],cancel=False))['render_file']('design/biome.html',width=1200,height=900)
        # A study Theo's board audit retired: off the wall, with his reason, until the customer restores it.
        study=app.create_task('Fog study',owner='Ada',deliverable_type='design',state='backlog');wrote(study,'design/sheets/fog-study.svg');study['state']='done'
        app.retire_design('Theo',task_id=study['id'],reason='The fog study fed the Moor biome art; nothing uses it now.')
        app.agents['Ada']['consulting']=None;app._save()
        WALL.update(architecture=dict(path='docs/architecture.md',version=3,agreed_by=['Linus','Ada','Riley'],agreed_at=now(),changed_at=None,task_id=t['id'],diagrams=[dict(title=title,mermaid=source) for title,source in DIAGRAMS]))
        office_snapshot=app.snapshot
        def snapshot():
            state=office_snapshot();state.update(WALL)
            for a in state['agents']: a.setdefault('consulting',None)
            return state
        app.snapshot=snapshot
    if DELIVERED:
        t.update(delivery_scope='final',acceptance_criteria=['Clicking Try me confirms Works.'])
        # The customer's acceptance, through the office's own path: the build is saved and the room is delivered.
        app.update_task(t['id'],{'state':'done'})
        if '--celebration' not in sys.argv: app.project.pop('celebration',None)
        app._save()
    if '--paused-here' in sys.argv: app.pause_project()
    POWER={}
    if '--power' in sys.argv or '--brownout' in sys.argv:
        clock=datetime.now(timezone.utc);probes=['dark','light'];low='--brownout' in sys.argv
        reason=("The model service at http://192.168.1.7:1234/v1 (TheForge) answers, but its loaded context window is 8,192 tokens and the team's requests need about 9,300. Reload the model with a larger context window, or pick another endpoint." if low
                else 'The model service at http://192.168.1.7:1234/v1 (TheForge) cannot be reached: [Errno 51] Network is unreachable.')
        POWER.update(dark=True,kind='brownout' if low else 'outage',since=(clock-timedelta(minutes=4)).isoformat(timespec='seconds'),reason=reason,endpoint=dict(name='TheForge',base_url='http://192.168.1.7:1234/v1'),
                     affected=list(app.agents),probed_at=(clock-timedelta(seconds=20)).isoformat(timespec='seconds'),next_probe_in=40,context_tokens=8192 if low else None,needed_tokens=9300 if low else None)
        power_snapshot=app.snapshot
        def snapshot():
            state=power_snapshot();state['power']=dict(POWER);return state
        app.snapshot=snapshot
    if '--closed' in sys.argv:
        current=app.project['id'];app.new_project('Old studio','A room the team finished with.');app.close_project();app.open_project(current)
    if '--paused' in sys.argv:
        current=app.project['id'];app.new_project('Quiet studio','A room the owner paused.');app.pause_project();app.open_project(current)
    rooms=None
    if '--heavy' in sys.argv:
        current=app.project['id'];app.new_project('Second studio','A light room beside the busy one.');app.open_project(current)
        with app.lock: heavy(app);app._save()
        # Served as the office serves its rooms: each room is held in memory and a click on a room selects it (no reload).
        rooms=OfficeRooms(tmp,llm=Model())
    class FixtureHandler(Handler):
        def do_POST(self):
            if urlparse(self.path).path=='/api/project':
                data=json.loads(self.rfile.read(int(self.headers.get('Content-Length',0))) or b'{}')
                if data.get('action') in ('pause','resume') and data.get('id')!=app.project['id']:
                    saved=Path(app.root)/str(data.get('id'))/'.office.json'
                    if not saved.is_file(): return self._send(400,{'ok':False,'error':'Project not found.'})
                    room=json.loads(saved.read_text());project=room['project']
                    if project.get('closed_at'): return self._send(400,{'ok':False,'error':'This room is closed. Reopen it to continue the work.'})
                    if data['action']=='pause': project.setdefault('paused_at',now())
                    else: project.pop('paused_at',None)
                    saved.write_text(json.dumps(room))
                    return self._send(200,{'ok':True,'result':dict(id=project['id'],title=project['title'],paused=bool(project.get('paused_at')),paused_at=project.get('paused_at'))})
                if '--closed' in sys.argv and data.get('action') in ('close','reopen') and data.get('id')!=app.project['id']:
                    saved=Path(app.root)/str(data.get('id'))/'.office.json'
                    if not saved.is_file(): return self._send(400,{'ok':False,'error':'Project not found.'})
                    room=json.loads(saved.read_text());project=room['project']
                    if data['action']=='close': project.setdefault('closed_at',now())
                    else: project.pop('closed_at',None)
                    saved.write_text(json.dumps(room))
                    return self._send(200,{'ok':True,'result':dict(id=project['id'],title=project['title'],closed=bool(project.get('closed_at')),closed_at=project.get('closed_at'))})
                self.rfile=__import__('io').BytesIO(json.dumps(data).encode());self.headers.replace_header('Content-Length',str(len(json.dumps(data).encode())))
                return super().do_POST()
            if not POWER or urlparse(self.path).path!='/api/power': return super().do_POST()
            data=json.loads(self.rfile.read(int(self.headers.get('Content-Length',0))) or b'{}')
            if data.get('project_id')!=app.project['id'] or data.get('action')!='probe': return self._send(400,{'ok':False,'error':'Probe this room with action "probe".'})
            outcome=probes.pop(0) if probes else 'light';stamp=datetime.now(timezone.utc).isoformat(timespec='seconds')
            if outcome=='dark': POWER.update(probed_at=stamp,next_probe_in=40)
            else: POWER.update(dark=False,kind=None,since=None,reason='',affected=[],probed_at=stamp,next_probe_in=60,context_tokens=None,needed_tokens=None)
            return self._send(200,{'ok':True,'result':{'dark':POWER['dark'],'reason':POWER['reason']}})
    Handler.office=app
    if rooms: Handler.manager=rooms
    server=OfficeHTTPServer(('127.0.0.1',0),partial(FixtureHandler,directory=str(HERE)))
    (rooms.base if rooms else app).preview_sites.office_origins[:]=[f'http://127.0.0.1:{server.server_port}']
    def tick():
        while True: time.sleep(.05);(rooms or app).tick(.05)
    threading.Thread(target=tick,daemon=True).start()
    print(server.server_port,flush=True);server.serve_forever()

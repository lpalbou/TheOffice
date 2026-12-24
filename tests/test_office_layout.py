import copy
import json
import tempfile
import unittest
from pathlib import Path
from theoffice.engine import OfficeRooms, Office

class Layout(unittest.TestCase):
    def test_room_addresses_floor_organization_and_lessons_survive_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            office=Office(tmp,llm=object())
            try:
                for i in range(11):office.new_project('Project '+str(i),defer_kickoff=True)
                state=office.snapshot()
                self.assertEqual(len(state['office']['floors']),2)
                addresses={p['id']:(p['floor_id'],p['office_slot'],p['room_number']) for p in state['projects']}
                first=state['projects'][0]
                office.open_project(first['id']);office.pause_project();office.close_project()
                self.assertNotIn(first['id'],office.snapshot()['office']['rooms'])
                self.assertEqual(office.project['archived_room']['room_number'],addresses[first['id']][2])
                office.office_layout.update({'action':'add-floor','name':'Research'},office.projects())
                office.office_layout.update({'action':'edit-floor','floor_id':'floor-3','name':'Research','specialty':'Experiments & models','theme':'midnight'},office.projects())
                office.reopen_project()
                office.office_layout.update({'action':'move-room','target_project_id':first['id'],'floor_id':'floor-3'},office.projects())
                office.office_layout.update({'action':'add-lesson','target_project_id':first['id'],'text':'Record the loaded model context before a run.'},office.projects())
                office.event('Theo','A real recorded decision.','info')
                office._save()
                history=office.office_history()
                self.assertEqual(history['lessons'][0]['text'],'Record the loaded model context before a run.')
                self.assertEqual(history['timeline'][-1]['text'],'A real recorded decision.')
                (office.workspace/'docs').mkdir(exist_ok=True);(office.workspace/'docs'/'lessons.md').write_text('A'*20010)
                excerpt=office.office_history()['lessons'][-1]
                self.assertTrue(excerpt['truncated']);self.assertEqual(len(excerpt['text']),20000)
            finally:office.pool.shutdown();office.preview_sites.shutdown()
            restored=Office(tmp,llm=object())
            try:
                state=restored.snapshot();moved=next(p for p in state['projects'] if p['id']==first['id'])
                self.assertEqual((moved['floor_id'],moved['room_number'],moved['office_slot']),('floor-3','301',18))
                for p in state['projects']:
                    if p['id']!=first['id']:self.assertEqual(addresses[p['id']],(p['floor_id'],p['office_slot'],p['room_number']))
                self.assertEqual(restored.office_history()['lessons'][0]['source'],'Your archive note')
            finally:restored.pool.shutdown();restored.preview_sites.shutdown()

    def test_full_floor_and_invalid_updates_leave_layout_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            office=Office(tmp,llm=object())
            try:
                for i in range(10):office.new_project(str(i))
                state=office.snapshot();layout=office.office_layout
                source=next(p for p in state['projects'] if p['floor_id']=='floor-2')
                before=copy.deepcopy(layout.data)
                with self.assertRaises(ValueError):layout.update({'action':'move-room','target_project_id':source['id'],'floor_id':'floor-1'},office.projects())
                self.assertEqual(layout.data,before)
                title=office.project['title']
                with self.assertRaises(ValueError):office.configure({'title':'Must not change','floor_id':'floor-1'})
                self.assertEqual(office.project['title'],title);self.assertEqual(layout.data,before)
                for data in ({'action':'edit-floor','floor_id':'floor-1','name':''},{'action':'add-lesson','target_project_id':'missing','text':'No'},{'action':'add-floor','name':''}):
                    with self.assertRaises(ValueError):layout.update(data,office.projects())
                    self.assertEqual(layout.data,before)
            finally:office.pool.shutdown();office.preview_sites.shutdown()

    def test_scoped_archive_reads_closed_room_without_switching_working_room(self):
        import threading
        from functools import partial
        from urllib.request import urlopen
        from theoffice.server import Handler,HERE,OfficeHTTPServer
        with tempfile.TemporaryDirectory() as tmp:
            rooms=OfficeRooms(tmp,llm=object());previous=Handler.manager
            first=rooms.create('Archived project','',defer_kickoff=True)['id']
            a=rooms.room(first);a.event('Theo','Remember this decision.','info');a.close_project()
            second=rooms.create('Current project','',defer_kickoff=True)['id']
            Handler.manager=rooms
            server=OfficeHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(HERE)))
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                with urlopen(f'http://127.0.0.1:{server.server_port}/api/office-history?project_id={first}',timeout=3) as response:
                    history=json.load(response)
                self.assertEqual(history['title'],'Archived project')
                self.assertTrue(any(e['text']=='Remember this decision.' for e in history['timeline']))
                self.assertEqual(rooms.selected,second)
                for i in range(140):a.event('Theo','Later record '+str(i),'info')
                a._save()
                with urlopen(f'http://127.0.0.1:{server.server_port}/api/office-history?project_id={first}',timeout=3) as response:newest=json.load(response)
                self.assertEqual(len(newest['timeline']),100);self.assertGreater(newest['timeline_before'],0)
                with urlopen(f'http://127.0.0.1:{server.server_port}/api/events?project_id={first}&before={newest["timeline_before"]}&limit=100',timeout=3) as response:older=json.load(response)
                self.assertTrue(any(e['text']=='Remember this decision.' for e in older['events']))
                self.assertFalse(older['more'])
                self.assertEqual(rooms.selected,second)
                self.assertTrue(a.closed())
            finally:
                server.shutdown();server.server_close();Handler.manager=previous;rooms.shutdown()

if __name__=='__main__':unittest.main()


class Commission(unittest.TestCase):
    def test_exact_address_creation_collision_validation_and_restart(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as tmp:
            manager=OfficeRooms(tmp,llm=object())
            try:
                first=manager.create('Existing room')['id']
                layout=manager.base.office_layout
                layout.update({'action':'add-floor','name':'Research'},manager.base.projects())
                layout.update({'action':'edit-floor','floor_id':'floor-2','specialty':'Systems research','theme':'midnight'},manager.base.projects())
                created=manager.create('Research notebook',floor_id='floor-2',room_slot=5)
                pid=created['id'];self.assertEqual(created['theme'],'midnight')
                address=manager.snapshot()['office']['rooms'][pid]
                self.assertEqual((address['floor_id'],address['slot'],address['room_number']),('floor-2',5,'206'))
                selected=manager.selected;count=len(manager.base.projects())
                for fid,slot in [('floor-2',5),('missing',0),('floor-1',True),('floor-1',9),('floor-1',-1)]:
                    with self.assertRaises(ValueError):manager.create('Must not be created',floor_id=fid,room_slot=slot)
                    self.assertEqual(manager.selected,selected);self.assertEqual(len(manager.base.projects()),count)
                manager.room(pid).close_project()
                replacement=manager.create('Reused archived room',floor_id='floor-2',room_slot=5)
                self.assertNotEqual(replacement['id'],pid)
                def claim(title):
                    try:return manager.create(title,floor_id='floor-2',room_slot=7)['id']
                    except ValueError:return None
                with ThreadPoolExecutor(2) as pool:claims=list(pool.map(claim,['First applicant','Second applicant']))
                self.assertEqual(sum(bool(p) for p in claims),1)
                self.assertEqual(manager.snapshot()['office']['rooms'][first]['room_number'],'101')
            finally:manager.shutdown()
            restored=OfficeRooms(tmp,llm=object())
            try:
                self.assertNotIn(pid,restored.snapshot()['office']['rooms'])
                self.assertEqual(restored.snapshot()['office']['rooms'][replacement['id']]['room_number'],'206')
            finally:restored.shutdown()

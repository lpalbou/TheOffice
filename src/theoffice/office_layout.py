"""Stable room addresses and floor organization, shared by the installation."""
import copy
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

CAPACITY=9
THEMES=('atelier','midnight','daylight','forge','greenhouse','loft')


class OfficeLayout:
    def __init__(self,root,lock):
        self.path=Path(root)/'.office-layout.json'
        self.lock=lock
        self.data=json.loads(self.path.read_text()) if self.path.exists() else dict(version=1,floors=[],rooms={},lessons={})

    def _save(self):
        temporary=self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps(self.data,ensure_ascii=False,indent=2))
        temporary.replace(self.path)

    def _floor(self):
        index=len(self.data['floors'])+1
        floor=dict(id='floor-'+str(index),name='Floor '+str(index),specialty='',theme=THEMES[(index-1)%len(THEMES)])
        self.data['floors'].append(floor)
        return floor

    def ensure(self,projects):
        with self.lock:
            changed=False
            if not self.data['floors']: self._floor();changed=True
            # Addresses belong to current occupants, not to project history.
            # This also releases reservations made by older closed-room versions.
            occupants={p['id'] for p in projects if not (p.get('closed') or p.get('closed_at'))}
            for pid in list(self.data['rooms']):
                if pid not in occupants:
                    del self.data['rooms'][pid];changed=True
            for p in sorted(projects,key=lambda p:(p.get('created',''),p['id'])):
                if p['id'] not in occupants: continue
                if p['id'] in self.data['rooms']: continue
                previous=p.get('archived_room') or {}
                available=[f for f in self.data['floors'] if len([r for r in self.data['rooms'].values() if r['floor_id']==f['id']])<CAPACITY]
                floor=next((f for f in available if f['id']==previous.get('floor_id')),None) or next(iter(available),None)
                if floor is None: floor=self._floor()
                taken={r['slot'] for r in self.data['rooms'].values() if r['floor_id']==floor['id']}
                preferred=previous.get('slot') if previous.get('floor_id')==floor['id'] else None
                slot=preferred if type(preferred) is int and 0<=preferred<CAPACITY and preferred not in taken else next(i for i in range(CAPACITY) if i not in taken)
                self.data['rooms'][p['id']]=dict(floor_id=floor['id'],slot=slot)
                changed=True
            if changed:self._save()
            return self.snapshot()

    def snapshot(self):
        result=copy.deepcopy({k:self.data[k] for k in ('floors','rooms')})
        for pid,r in result['rooms'].items():
            index=next(i for i,f in enumerate(result['floors']) if f['id']==r['floor_id'])
            r.update(office_slot=index*CAPACITY+r['slot'],room_number=str(index+1)+str(r['slot']+1).zfill(2))
        return result

    def check_vacancy(self,floor_id,slot,projects=None):
        """Validate an exact address before project creation changes any room or file."""
        with self.lock:
            if projects is not None:self.ensure(projects)
            floor=next((f for f in self.data['floors'] if f['id']==floor_id),None)
            if not floor or type(slot) is not int or not 0<=slot<CAPACITY:
                raise ValueError('Choose an available room address on an existing floor.')
            if any(r['floor_id']==floor_id and r['slot']==slot for r in self.data['rooms'].values()):
                raise ValueError('This room is already assigned. Choose another available room; your project has not been created.')
            return floor

    def commission(self,project_id,floor_id,slot):
        with self.lock:
            self.check_vacancy(floor_id,slot)
            self.data['rooms'][project_id]=dict(floor_id=floor_id,slot=slot)
            try:self._save()
            except Exception:
                self.data['rooms'].pop(project_id,None);raise

    def update(self,data,projects):
        with self.lock:
            self.ensure(projects)
            action=data.get('action')
            if action=='add-floor':
                name=str(data.get('name','')).strip()
                if not 1<=len(name)<=60:raise ValueError('Floor name must contain 1–60 characters.')
                floor=self._floor();floor['name']=name
            elif action=='edit-floor':
                floor=next((f for f in self.data['floors'] if f['id']==data.get('floor_id')),None)
                if not floor:raise ValueError('Floor not found.')
                name=str(data.get('name',floor['name'])).strip()
                specialty=str(data.get('specialty',floor['specialty'])).strip()
                theme=data.get('theme',floor['theme'])
                if not 1<=len(name)<=60 or (len(specialty)>60 or len(specialty.split())>3) or theme not in THEMES:raise ValueError('Choose a floor name, specialty of at most three words (60 characters), and a valid theme.')
                floor.update(name=name,specialty=specialty,theme=theme)
            elif action=='move-room':
                pid=data.get('target_project_id');fid=data.get('floor_id')
                if pid not in self.data['rooms'] or not any(f['id']==fid for f in self.data['floors']):raise ValueError('Choose an open project and an existing floor. Restore an archived project first.')
                room=self.data['rooms'][pid]
                if room['floor_id']!=fid:
                    taken={r['slot'] for r in self.data['rooms'].values() if r['floor_id']==fid}
                    if len(taken)>=CAPACITY:raise ValueError('This floor has nine room addresses. Choose or create another floor.')
                    room.update(floor_id=fid,slot=next(i for i in range(CAPACITY) if i not in taken))
            elif action=='add-lesson':
                pid=data.get('target_project_id');text=str(data.get('text','')).strip()
                if pid not in {p['id'] for p in projects} or not 1<=len(text)<=10000:raise ValueError('Choose a room and enter a lesson under 10,000 characters.')
                self.data['lessons'].setdefault(pid,[]).append(dict(id=uuid.uuid4().hex,text=text,at=datetime.now(timezone.utc).isoformat(),source='Your archive note'))
            else:raise ValueError('Unknown office action.')
            self._save()
            return self.snapshot()

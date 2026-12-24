import json
import tempfile
import unittest
from pathlib import Path
from theoffice.engine import OfficeRooms


def check_room_settings(test, tmp_path):
    rooms=OfficeRooms(tmp_path)
    try:
        first=rooms.create('First','one',defer_kickoff=True)['id']
        a=rooms.room(first)
        second=rooms.create('Second','two',defer_kickoff=True)['id']
        folder=a.workspace
        a.configure(dict(title='  Renamed room  ',theme='atelier',program_network_enabled=True))
        assert rooms.selected==second
        assert a.project['title']=='Renamed room'
        assert a.project['id']==first and a.workspace==folder
        assert not rooms.room(second).project.get('program_network_enabled',False)
        saved=json.loads((folder/'.office.json').read_text())['project']
        assert saved['title']=='Renamed room' and saved['program_network_enabled'] is True
        for change in ({'title':'  '},{'title':'x'*121},{'program_network_enabled':'true'},
                       {'title':'Invalid','theme':'missing'}):
            with test.assertRaises(ValueError): a.configure(change)
        assert a.project['title']=='Renamed room'
        a.configure({'program_network_enabled':False})
        assert a.project['program_network_enabled'] is False
    finally: rooms.shutdown()


class RoomSettings(unittest.TestCase):
    def test_room_settings_persist_and_stay_in_their_room(self):
        with tempfile.TemporaryDirectory() as tmp:
            check_room_settings(self, Path(tmp))


if __name__=='__main__': unittest.main()

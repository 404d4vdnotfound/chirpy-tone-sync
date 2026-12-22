import unittest, tempfile, sqlite3, json, plistlib
from pathlib import Path
from unittest.mock import patch
import sync as s

class Tests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        mock_dir=patch.object(s,'originals',self.root)
        mock_dir.start()
        self.addCleanup(mock_dir.stop)
        self.src=self.root/'Bell.m4r'
        self.src.touch()
        self.index=s.catalog({'Ringtones':{'abc.m4r':{'Name':'Bell','PID':-1,'GUID':'AAAA'}}})
        self.rows=[('text','itunes:aaaa',{'Test Person'})]
    def plan(self,old,rows=None):
        return s.plan(old,self.rows if rows is None else rows,self.index,[self.src])[0]
    def test_signed_pid(self):
        self.assertEqual(s.resolve('itunes:ffffffffffffffff',self.index,[self.src]),self.src)
    def test_repeat(self):
        a=self.plan([])
        self.assertEqual(len(a),1)
        self.assertEqual(a,self.plan(a))
    def test_ambiguous(self):
        self.assertIsNone(s.resolve('itunes:aaaa',self.index,[self.src,self.root/'BELL.m4r']))
    def test_conflict(self):
        self.assertFalse(self.plan([],self.rows+[('text','other',{'Test Person'})]))
    def test_existing(self):
        r=s.rule('text','Test Person',self.src)
        r['name']='handmade'
        updated=self.plan([r])
        self.assertEqual(len(updated),1)
        self.assertEqual(updated[0]['conditions'],r['conditions'])
        self.assertEqual(updated[0]['audioFileURL'],r['audioFileURL'])
        self.assertEqual(updated,self.plan(updated))
    def test_kinds(self):
        rules=self.plan([],self.rows+[('call','itunes:aaaa',{'Test Person'})])
        self.assertEqual({r['conditions'][-1]['value'] for r in rules},set(s.apps.values()))
    def test_unknown_preserves(self):
        a=self.plan([])
        self.assertEqual(self.plan(a,[('text','unknown',{'Test Person'})]),a)
    def test_removed(self):
        self.assertEqual(self.plan(self.plan([]),[]),[])
    def test_sql(self):
        db=self.root/'Library/Application Support/AddressBook/test.abcddb'
        db.parent.mkdir(parents=True)
        with sqlite3.connect(db) as c:
            c.executescript("""CREATE TABLE ZABCDALERTTONE(ZOWNER,ZTYPE,ZTONEDATA);
            CREATE TABLE ZABCDRECORD(Z_PK,ZFIRSTNAME,ZLASTNAME,ZNICKNAME,ZORGANIZATION);
            INSERT INTO ZABCDRECORD VALUES(5,'Test','Person',NULL,NULL);
            INSERT INTO ZABCDALERTTONE VALUES(5,'com.apple.activityalert.text','{"sound":"itunes:aaaa"}');""")
        with patch.object(s,'home',self.root): self.assertEqual(list(s.contacts()),self.rows)
    def test_rollback(self):
        (self.root/'previous.json').write_bytes(b'[]')
        with patch.object(s,'state',self.root),patch.object(s,'active',return_value=False),patch.object(s,'read',return_value=b'[{}]'),patch.object(s,'write') as w,patch('sys.argv',['sync','--rollback']):
            s.main()
            w.assert_called_once_with(b'[]')
            self.assertEqual((self.root/'previous.json').read_bytes(),b'[{}]')
    def test_signed_path(self):
        self.assertEqual(s.metadata('ffffffffffffffff'),'-1.plist')
    def test_title_formats(self):
        for k in ('itemName','title'):
            self.assertEqual(s.parse(plistlib.dumps({k:'Bell'}),'1.plist'),'Bell')
    def test_normalize(self):
        self.assertEqual(s.normalize('Mix/ Chorus'),s.normalize('Mix: Chorus'))
    def test_import(self):
        index=s.parse(plistlib.dumps({'Ringtones':{'import_ABC.m4r':{'Name':'Bell'}}}),'Ringtones.plist')
        self.assertEqual(index['abc'],{'Bell'})
    def test_offline(self):
        d=self.root/'wireless'
        d.mkdir()
        (d/'-1.plist').write_bytes(plistlib.dumps({'title':'Bell'}))
        (self.root/'device').write_text('example')
        with patch.object(s,'state',self.root),patch.object(s,'run') as run,patch('sys.argv',['sync','--offline']):
            self.assertEqual(s.phone([('text','itunes:ffffffffffffffff',{'A'})])['ffffffffffffffff'],{'Bell'})
            run.assert_not_called()
    def test_bad_refresh(self):
        d=self.root/'wireless'
        d.mkdir()
        raw=plistlib.dumps({'Ringtones':{'import_AAAA.m4r':{'Name':'Bell'}}})
        (d/'Ringtones.plist').write_bytes(raw)
        (self.root/'device').write_text('example')
        def fake(*args):
            if args[0]=='idevice_id': return b'example'
            self.assertIn('/Purchases/Ringtones.plist',args)
            Path(args[-1]).write_bytes(b'broken')
        with patch.object(s,'state',self.root),patch.object(s,'run',side_effect=fake),patch('sys.argv',['sync','--refresh']):
            self.assertEqual(s.phone(self.rows)['aaaa'],{'Bell'})
            self.assertEqual((d/'Ringtones.plist').read_bytes(),raw)
    def test_apple_suffix(self):
        p=self.root/'system'/'Chime-EncoreInfinitum.caf'
        self.assertEqual(s.resolve('texttone:Chime',{},[p]),p)
    def test_aliases(self):
        a=self.root/'system'/'A-EncoreInfinitum.m4r'
        b=self.root/'system'/'B-EncoreInfinitum.m4r'
        a.parent.mkdir()
        a.touch()
        b.touch()
        rows=[('call','system:A',{'Shared','First'}),('call','system:B',{'Shared','Second'})]
        rules,jobs=s.plan([],rows,{},[a,b])
        self.assertEqual(len(jobs),2)
        self.assertEqual({r['conditions'][0]['value'] for r in rules},{'First','Second'})
        self.assertEqual(s.plan(rules,rows,{},[a,b])[0],rules)
    def test_duplicate_audio(self):
        self.assertIsNone(s.resolve('system:X',{},[Path('X.m4r'),Path('X-EncoreInfinitum.m4r')]))

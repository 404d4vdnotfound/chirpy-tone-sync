"""Synthetic environments only. Never invoke live macOS or iPhone tools."""
import contextlib
import json
import os
import plistlib
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sync as s

root = Path(__file__).resolve().parent
cli = root/'chirpy-tone-sync'


class Portability(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.base = Path(stack.enter_context(tempfile.TemporaryDirectory()))/'Home Name'
        self.base.mkdir()
        stack.enter_context(patch.dict(os.environ, HOME=str(self.base)))
        stack.enter_context(patch.multiple(
            s, state=self.base, home=self.base, originals=self.base, interval=300,
            update_existing=False, enabled={'call','text'}, volume=50, wireless=True,
            login=True, refresh_hours=24))
        self.cmd = runpy.run_path(str(cli))
        self.cfg = self.base/'settings.ini'

    def test_clean_init_preserves_user_config(self):
        def init():
            subprocess.run([sys.executable,cli,'init'],check=True,stdout=subprocess.PIPE)
        init()
        cfg=self.base/'.config/chirpy-tone-sync/settings.ini'
        self.assertEqual(cfg.read_bytes(),(root/'settings.ini').read_bytes())
        cfg.write_text('custom')
        init()
        self.assertEqual(cfg.read_text(),'custom')

    def test_configurable_sources(self):
        self.cfg.write_text((root/'settings.ini').read_text().replace('texts = yes','texts = no')
                            .replace('300','120').replace('50','23'))
        s.configure(self.cfg)
        self.assertEqual(s.enabled,{'call'})
        self.assertEqual(s.originals,self.base/'Music/NotificationSounds/Originals')
        m=self.cmd['manifest']('verify',self.base/'test.log')
        self.assertEqual(m['StartInterval'],120)
        self.assertTrue(m['RunAtLoad'])
        self.assertEqual(m['ProgramArguments'][-1],'verify')
        self.assertEqual(plistlib.loads(plistlib.dumps(m)),m)
        self.assertEqual(s.rule('call','Example',self.cfg)['conditions'][1]['value'],'23')

    def test_invalid_interval(self):
        self.cfg.write_text((root/'settings.ini').read_text().replace('300','0'))
        with self.assertRaises(ValueError):
            s.configure(self.cfg)

    def test_bind(self):
        with patch.object(s,'run',side_effect=[b'example',b'iPhoneX,Y']):
            s.bind()
        self.assertEqual((self.base/'device').read_text(),'example')

    def test_multiple_devices(self):
        with patch.object(s,'run',return_value=b'a\nb'), self.assertRaises(SystemExit):
            s.bind()
        self.assertFalse((self.base/'device').exists())

    def test_no_repin(self):
        (self.base/'device').write_text('first')
        with patch.object(s,'run',return_value=b'second'), self.assertRaises(SystemExit):
            s.bind()

    def test_disabled_channel_preserved(self):
        s.enabled={'call'}
        r=s.rule('text','Example',self.cfg)
        self.assertEqual(s.plan([r],[],{},[])[0],[r])

    def test_unrelated_files_excluded(self):
        self.assertIsNone(s.resolve('itunes:x',{'x':{'tone'}},[self.base/'system'/'Tone.m4r']))

    def test_verify_arbitrary_counts(self):
        src=self.base/'Example.m4r'
        src.touch()
        def fake(*args):
            if args[0]=='afconvert':
                Path(args[-1]).touch()
            elif args[0]!='afinfo':
                self.fail('Unexpected tool')
        with patch.object(s,'read',return_value=b'[]'), patch.object(s,'write') as write, \
             patch.object(s,'contacts',return_value=[('call','itunes:a',{'Synthetic'})]), \
             patch.object(s,'phone',return_value={'a':{'example'}}), \
             patch.object(s,'run',side_effect=fake),patch('sys.argv',['sync','--verify']):
            s.execute()
            write.assert_not_called()

    def test_restore_legacy_on_failure(self):
        manager=self.cmd['install'].__globals__
        legacy=manager['OLD']
        legacy.parent.mkdir(parents=True)
        raw=plistlib.dumps(dict(Label=legacy.stem,ProgramArguments=['python','/test/chirpy-sync/sync.py','--apply']))
        legacy.write_bytes(raw)
        def fail():
            raise RuntimeError('simulated access failure')
        noop=lambda *args:None
        with patch.dict(manager,run=noop,build=noop,start=noop,status=lambda *a:'',stop=noop,wait_for_exit=fail), \
             patch.object(s,'read',return_value=b'[]'),self.assertRaisesRegex(RuntimeError,'simulated'):
            self.cmd['install']()
        self.assertEqual(legacy.read_bytes(),raw)
        self.assertFalse(manager['JOB'].exists())

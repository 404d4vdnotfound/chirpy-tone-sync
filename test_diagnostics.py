from pathlib import Path
import tempfile, unittest, plistlib
from unittest.mock import patch
import diagnostics as d

LOG='Assignments 3 existing triggers 0 unresolved/conflicting 0 generated rules 4\nAUDIO_VALIDATED 2 RULES 4 REPEAT=PASS PREFERENCES=UNCHANGED'

class Checks(unittest.TestCase):
    def test_locations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            system=root/'system'
            local=d.application(root,system)
            self.assertEqual(local.parent,root/'Applications')
            shared=system/local.name
            shared.mkdir(parents=True)
            self.assertEqual(d.application(root,system),shared)
            local.mkdir(parents=True)
            with self.assertRaises(SystemExit): d.application(root,system)

    def test_all_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'alert %20.wav'
            path.touch()
            calls=[]
            rules=[{'audioFileURL':path.as_uri()}]*2
            self.assertEqual(d.audio(rules,lambda *a:calls.append(a)),1)
            self.assertEqual(calls,[('/usr/bin/afinfo',str(path))])
            path.unlink()
            with self.assertRaises(ValueError): d.audio(rules,None)

    def test_no_remote_audio(self):
        with self.assertRaises(ValueError): d.audio([{'audioFileURL':'https://example.invalid'}],None)

    def test_missing_and_conflicting(self):
        for log in ['',LOG.replace('conflicting 0','conflicting 1'),LOG.replace('PASS','FAIL')]:
            with self.assertRaises(ValueError): d.summary(log)

    def test_probe(self):
        def fake(command,check):
            if command[1]=='bootstrap':
                conf=plistlib.loads(Path(command[-1]).read_bytes())
                self.assertNotIn('StartInterval',conf)
                self.assertEqual(conf['ProgramArguments'][-1],'verify')
                Path(conf['StandardOutPath']).write_text(LOG)
        with patch.object(d.sp,'run',side_effect=fake) as run,patch.object(d.time,'sleep'),patch.object(d.sp,'check_output',return_value='last exit code = 0'):
            self.assertEqual(d.probe(dict(Label='test',ProgramArguments=['helper','verify'],StartInterval=300),'gui/1'),d.summary(LOG))
            self.assertEqual(run.call_args.args[0][1],'bootout')

    def test_denial_cleanup(self):
        with patch.object(d.sp,'run') as run,patch.object(d.time,'sleep'),patch.object(d.sp,'check_output',return_value='last exit code = 1'):
            with self.assertRaises(SystemExit): d.probe(dict(Label='test',ProgramArguments=['helper','verify']),'gui/1')
            self.assertEqual(run.call_args.args[0][1],'bootout')

    def test_reject_apply(self):
        with self.assertRaises(ValueError): d.probe(dict(Label='test',ProgramArguments=['helper','apply']),'gui/1')

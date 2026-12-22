import contextlib
import io
import unittest
import playback

class History(unittest.TestCase):
    def test_private(self):
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):
            playback.report([dict(appSource='Phone',ruleId='private',message='secret'),
                 dict(appSource='Messages',isError=True),dict(appSource='Other')],[{'id':'private'}])
        out=buf.getvalue()
        self.assertNotIn('secret',out)
        self.assertNotIn('private',out)
        self.assertIn('Phone: events=1 rule_id_references=1',out)
        self.assertIn('Messages: events=1 rule_id_references=0 errors=1',out)
        self.assertIn('UNVERIFIED',out)

    def test_empty(self):
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):
            playback.report([],[])
        self.assertEqual(buf.getvalue().count('events=0'),2)

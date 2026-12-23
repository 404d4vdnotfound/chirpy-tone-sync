from contextlib import redirect_stdout
import io
import unittest
from unittest.mock import patch
import reconcile as r


class Checks(unittest.TestCase):
    def setUp(self):
        self.rule=dict(id='ABC',isEnabled=True,audioFileURL='file:///private.wav',
                       conditions=[dict(type='app',value=r.sync.apps['call']),
                                   dict(type='text',value='private')])

    def test_drift(self):
        self.assertEqual(r.differences([self.rule],[dict(self.rule,audioFileURL='different')])['changed'],1)

    def test_order(self):
        rules=[self.rule,dict(self.rule,id='D')]
        self.assertTrue(r.differences(rules,rules[::-1])['reordered'])

    def test_duplicate(self):
        with self.assertRaises(ValueError): r.differences([self.rule]*2,[])

    def test_nested_refs(self):
        out=io.StringIO()
        with redirect_stdout(out):
            r.evidence([dict(appSource=app,details=[{'matched_rule_id':'abc'}],
                             message='private') for app in r.APPS],[self.rule])
        self.assertIn('Phone events 1 with_current_rule_reference 1',out.getvalue())
        self.assertIn('Messages events 1 with_current_rule_reference 0',out.getvalue())
        self.assertNotIn('private',out.getvalue())

    def test_duration(self):
        out=io.StringIO()
        with patch.object(r.sync,'run',return_value=b'estimated duration: 30.0 sec'),redirect_stdout(out):
            r.risks([self.rule])
        self.assertIn('longest file seconds 30.0',out.getvalue())
        self.assertNotIn('private',out.getvalue())

    def test_observer(self):
        out=io.StringIO()
        with patch.object(r,'history',side_effect=[[],[dict(id='x',appSource='Phone')]*2]),patch.object(r.time,'monotonic',side_effect=[0,0,0,5]),patch.object(r.time,'sleep'),redirect_stdout(out):
            r.observe(2,[self.rule])
        self.assertIn('Phone events 1',out.getvalue())
        self.assertIn('STOP_ON_ANSWER=UNVERIFIED',out.getvalue())

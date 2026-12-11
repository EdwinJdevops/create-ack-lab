"""Synthetic timestamp controls, not additional service observations."""
import unittest
import copy
import json
from pathlib import Path
import tempfile

from verify_dynamodb import incarnation, validate


class InventoryTimestampControls(unittest.TestCase):
    def test_epoch_and_offset_timestamp_identify_same_instant(self):
        self.assertEqual(incarnation({'CreationDateTime': 1796364000}),
                         incarnation({'CreationDateTime': '2026-12-04T07:00:00+01:00'}))

    def test_name_alone_does_not_establish_creation_incarnation(self):
        self.assertIsNone(incarnation({'TableName': 'same-name'}))

    def test_timestamp_without_timezone_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'no timezone'):
            incarnation({'CreationDateTime': '2026-12-04T07:00:00'})


class EvidenceRejectionControls(unittest.TestCase):
    """Fabricated in-memory fixtures exercise rejection, not provider behavior."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.baseline = self.root/'baseline'
        self.baseline.mkdir()
        self.fault = self.root/'fault'
        self.fault.mkdir()
        self.build = {'status':'build completed; behavior not tested', 'binary_sha256':'synthetic-binary',
                      'go_mod_sha256':'synthetic-mod', 'go_sum_sha256':'synthetic-sum',
                      'source_diff_sha256':'synthetic-diff', 'source_revision':'synthetic-revision'}
        inputs = {key:self.build[key] for key in ('go_mod_sha256','go_sum_sha256','source_diff_sha256')}
        inputs.update(provider_sha256=self.build['binary_sha256'], source_commit=self.build['source_revision'])
        managed = {'metadata':{'generation':1,'uid':'synthetic-uid','annotations':{'crossplane.io/external-name':'ack-native'}},
                   'status':{'conditions':[{'type':'Ready','status':'True'}, {'type':'Synced','status':'True','observedGeneration':1}]}}
        self.table = {'TableName':'ack-native', 'TableStatus':'ACTIVE', 'CreationDateTime':'2026-12-04T07:00:00Z',
                      'KeySchema':[{'AttributeName':'pk','KeyType':'HASH'}]}
        self.outcome = {'managed':managed,'inventory':[self.table]}
        self.manifest = {'experiment_valid':True,'scenario':'baseline','terminal_observation':'stable ready binding observed',
                         'intended_key_schema_present':True,'create_attempts':1,'successful_create_responses':1,
                         'isolation':{'namespace':'synthetic-child','parent_namespace':'synthetic-parent','interfaces':['lo'],'routes':'Iface\n'},
                         'cleanup':{'private_state_removed':True,'ports_closed':{'8000':True},'process_returncodes':[0]},'crd_sha256':{'table':'synthetic-crd'}}
        self.rows = [{'seq':1,'monotonic_ns':1,'event':'external_request','operation':'CreateTable','request_id':'synthetic-request','body':{'TableName':'ack-native'}},
                     {'seq':2,'monotonic_ns':2,'event':'external_response','operation':'CreateTable','request_id':'synthetic-request','status':200,'body':{'TableDescription':self.table}},
                     {'seq':3,'monotonic_ns':3,'event':'observations_and_external_cleanup_complete'}]
        for path in (self.baseline,self.fault):
            for name,value in [('manifest.json',self.manifest),('inputs.json',inputs),('outcome.json',self.outcome),('external-cleanup.json',[])]:
                self.write(path/name, value)
            self.journal(path,self.rows)

    def write(self,path,value):
        path.write_text(json.dumps(value))

    def journal(self,path,rows):
        (path/'journal.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in rows))

    def check(self):
        return validate(self.fault,self.baseline,self.build)

    def test_complete_synthetic_envelope_passes_without_ownership_claim(self):
        result = self.check()
        self.assertTrue(result['trace_valid'])
        self.assertFalse(result['ownership_verified'])

    def test_nonempty_cleanup_inventory_is_rejected(self):
        self.write(self.fault/'external-cleanup.json',[self.table])
        with self.assertRaisesRegex(ValueError,'cleanup inventory'):
            self.check()

    def test_tampered_baseline_journal_is_rejected(self):
        self.journal(self.baseline,self.rows[1:])
        with self.assertRaisesRegex(ValueError,'missing or reordered'):
            self.check()

    def test_proxy_error_is_rejected_even_with_success_manifest(self):
        rows = copy.deepcopy(self.rows)
        rows[1]['event'] = 'proxy_error'
        self.journal(self.fault,rows)
        with self.assertRaisesRegex(ValueError,'proxy error'):
            self.check()

    def test_baseline_stale_synced_generation_is_rejected(self):
        value = copy.deepcopy(self.outcome)
        value['managed']['status']['conditions'][1]['observedGeneration'] = 0
        self.write(self.baseline/'outcome.json',value)
        with self.assertRaisesRegex(ValueError,'current successful'):
            self.check()

    def test_unknown_scenario_is_rejected(self):
        self.manifest['scenario'] = 'unknown'
        self.write(self.fault/'manifest.json',self.manifest)
        with self.assertRaisesRegex(ValueError,'unknown scenario'):
            self.check()

    def test_conflict_without_fixture_is_rejected(self):
        self.manifest['scenario'] = 'conflicting-intent'
        self.write(self.fault/'manifest.json',self.manifest)
        with self.assertRaisesRegex(ValueError,'fixture not independently'):
            self.check()


if __name__ == '__main__':
    unittest.main()

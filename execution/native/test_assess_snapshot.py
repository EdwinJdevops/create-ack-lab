"""Synthetic validator unit tests. These are not provider experiment evidence."""
import copy
import unittest

from assess_snapshot import assess


class SnapshotAssessmentTests(unittest.TestCase):
    def example(self):
        return {'managed': {'metadata': {'uid': 'synthetic-mr', 'generation': 3,
                    'annotations': {'crossplane.io/external-name': 'synthetic-second'}},
                'status': {'conditions': [{'type': 'Ready', 'status': 'True', 'observedGeneration': 2}]}},
                'inventory': [{'KeyId': 'synthetic-original'}, {'KeyId': 'synthetic-second'}]}

    def test_stale_ready_does_not_discard_inventory_observation(self):
        result = assess(self.example(), 'synthetic-original')
        self.assertEqual(result['ready_generation_attestation'], 'stale')
        self.assertFalse(result['ready_for_current_generation'])
        self.assertEqual(result['distinct_inventory_count'], 2)
        self.assertTrue(result['original_identity_present'])
        self.assertEqual(result['inventory_identities_not_bound_to_this_object'], ['synthetic-original'])
        self.assertFalse(result['fault_boundary_verified'])

    def test_current_ready_still_does_not_establish_creation_intent(self):
        snapshot = self.example()
        snapshot['managed']['status']['conditions'][0]['observedGeneration'] = 3
        result = assess(snapshot)
        self.assertTrue(result['ready_for_current_generation'])
        self.assertFalse(result['creation_intent_verified'])

    def test_missing_generation_is_unknown(self):
        snapshot = self.example()
        del snapshot['managed']['status']['conditions'][0]['observedGeneration']
        result = assess(snapshot)
        self.assertEqual(result['ready_generation_attestation'], 'unknown')
        self.assertFalse(result['ready_for_current_generation'])

    def test_false_ready_is_not_current_ready(self):
        snapshot = self.example()
        snapshot['managed']['status']['conditions'][0].update(status='False', observedGeneration=3)
        self.assertFalse(assess(snapshot)['ready_for_current_generation'])

    def test_absent_binding_is_not_correct_binding(self):
        snapshot = self.example()
        snapshot['managed']['metadata']['annotations'] = None
        result = assess(snapshot)
        self.assertIsNone(result['bound_identity'])
        self.assertFalse(result['bound_identity_present_in_inventory'])

    def test_duplicate_rows_are_rejected(self):
        snapshot = self.example()
        snapshot['inventory'] = [snapshot['inventory'][0], copy.deepcopy(snapshot['inventory'][0])]
        with self.assertRaises(ValueError):
            assess(snapshot)

    def test_ambiguous_identity_and_ready_conditions_are_rejected(self):
        snapshot = self.example()
        snapshot['inventory'][0]['TableName'] = 'synthetic-table'
        with self.assertRaises(ValueError):
            assess(snapshot)
        snapshot = self.example()
        snapshot['managed']['status']['conditions'] *= 2
        with self.assertRaises(ValueError):
            assess(snapshot)

    def test_future_or_invalid_generation_is_rejected(self):
        for observed in (4, -1, True, '3'):
            snapshot = self.example()
            snapshot['managed']['status']['conditions'][0]['observedGeneration'] = observed
            with self.subTest(observed=observed), self.assertRaises(ValueError):
                assess(snapshot)


if __name__ == '__main__':
    unittest.main(verbosity=2)

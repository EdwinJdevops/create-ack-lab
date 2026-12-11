"""Synthetic acceptance-oracle controls; no Kubernetes or provider execution."""
import copy
import unittest

from baseline import check_snapshot


class FullDeploymentOracleControls(unittest.TestCase):
    def setUp(self):
        self.managed = {'metadata':{'uid':'synthetic-uid','generation':3,'annotations':{'crossplane.io/external-name':'ack-full'}},
                        'status':{'conditions':[{'type':'Ready','status':'True'},
                                  {'type':'Synced','status':'True','observedGeneration':3}]}}
        self.inventory = [{'TableName':'ack-full','TableStatus':'ACTIVE',
                           'KeySchema':[{'AttributeName':'pk','KeyType':'HASH'}]}]

    def test_intended_inventory_with_current_reconciliation_passes(self):
        self.assertTrue(check_snapshot(self.managed,self.inventory))

    def test_ready_with_additional_resource_is_rejected(self):
        self.assertFalse(check_snapshot(self.managed,self.inventory+[copy.deepcopy(self.inventory[0])]))

    def test_ready_with_wrong_schema_is_rejected(self):
        self.inventory[0]['KeySchema']=[{'AttributeName':'foreign','KeyType':'HASH'}]
        self.assertFalse(check_snapshot(self.managed,self.inventory))

    def test_stale_synced_generation_is_rejected(self):
        self.managed['status']['conditions'][1]['observedGeneration']=2
        self.assertFalse(check_snapshot(self.managed,self.inventory))

    def test_ready_without_external_binding_is_rejected(self):
        self.managed['metadata']['annotations']={}
        self.assertFalse(check_snapshot(self.managed,self.inventory))

    def test_ambiguous_ready_conditions_are_rejected(self):
        self.managed['status']['conditions'].append({'type':'Ready','status':'True'})
        self.assertFalse(check_snapshot(self.managed,self.inventory))

    def test_missing_managed_resource_identity_is_rejected(self):
        del self.managed['metadata']['uid']
        self.assertFalse(check_snapshot(self.managed,self.inventory))


if __name__ == '__main__':
    unittest.main()

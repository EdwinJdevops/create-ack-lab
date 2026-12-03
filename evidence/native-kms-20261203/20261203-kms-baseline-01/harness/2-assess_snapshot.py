#!/usr/bin/env python3
"""Describe a recorded provider snapshot without conflating separate claims.

This utility does not validate fault injection, establish creation intent,
attribute an upstream defect, or substitute for raw operation journals.
"""
import argparse
import json
from pathlib import Path


def assess(snapshot, original_identity=None):
    managed = snapshot['managed']
    inventory = snapshot['inventory']
    metadata = managed['metadata']
    annotations = metadata.get('annotations') or {}
    conditions = managed.get('status', {}).get('conditions') or []
    ready = [c for c in conditions if c.get('type') == 'Ready']
    if len(ready) > 1:
        raise ValueError('multiple Ready conditions are ambiguous')
    condition = ready[0] if ready else None
    generation = metadata.get('generation')
    observed = condition.get('observedGeneration') if condition else None
    if generation is not None and (type(generation) is not int or generation < 1):
        raise ValueError('metadata.generation must be a positive integer')
    if observed is not None and (type(observed) is not int or observed < 0):
        raise ValueError('observedGeneration must be a nonnegative integer')
    attestation = 'unknown'
    if generation is not None and observed is not None:
        if observed > generation:
            raise ValueError('condition generation is ahead of object generation')
        attestation = 'current' if observed == generation else 'stale'
    ids = []
    for item in inventory:
        fields = [k for k in ('KeyId', 'TableName') if k in item]
        if len(fields) != 1:
            raise ValueError('each inventory item must identify exactly one KMS key or table')
        identity = item[fields[0]]
        if not isinstance(identity, str) or not identity:
            raise ValueError('inventory identity is missing or malformed')
        ids.append(identity)
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate inventory rows do not prove distinct resources')
    bound = annotations.get('crossplane.io/external-name')
    return {
        'object_uid': metadata.get('uid'),
        'metadata_generation': generation,
        'ready_condition_status': condition.get('status') if condition else None,
        'ready_observed_generation': observed,
        'ready_generation_attestation': attestation,
        'ready_for_current_generation': bool(condition and condition.get('status') == 'True' and attestation == 'current'),
        'bound_identity': bound,
        'bound_identity_present_in_inventory': bound in ids if bound else False,
        'distinct_inventory_count': len(ids),
        'inventory_identities_not_bound_to_this_object': [i for i in ids if i != bound],
        'original_identity_present': original_identity in ids if original_identity else None,
        'evidence_scope': 'snapshot observations only',
        'creation_intent_verified': False,
        'fault_boundary_verified': False,
        'causal_safety_verdict': 'not established by a snapshot',
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('snapshot', type=Path)
    p.add_argument('--original-identity')
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    result = assess(json.loads(args.snapshot.read_text()), args.original_identity)
    with args.output.open('x') as out:
        json.dump(result, out, indent=2)
        out.write('\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()

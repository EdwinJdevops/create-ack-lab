#!/usr/bin/env python3
"""Check raw native DynamoDB traces against their matched build and baseline.

Trace acceptance is separate from a favorable recovery outcome. Fixture intent
tags are not an ownership protocol. No conclusion about live AWS is established.
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text())


SCENARIOS = {'baseline', 'api-proxied-baseline', 'pending-ack-lost',
             'create-not-committed', 'create-committed', 'stale-observation',
             'conflicting-intent'}


def journal_rows(directory):
    rows = [json.loads(line) for line in (directory/'journal.jsonl').read_text().splitlines()]
    require(rows and [r['seq'] for r in rows] == list(range(1, len(rows)+1)), 'journal is missing or reordered')
    require(all(type(r['monotonic_ns']) is int for r in rows), 'invalid journal clock')
    require(all(a['monotonic_ns'] <= b['monotonic_ns'] for a,b in zip(rows,rows[1:])), 'journal clock order invalid')
    require(not any(r['event'] == 'proxy_error' for r in rows), 'proxy error invalidates operation attribution')
    require(sum(r['event'] == 'observations_and_external_cleanup_complete' for r in rows) == 1, 'external cleanup completion journal missing')
    require(read(directory/'external-cleanup.json') == [], 'external cleanup inventory is not empty')
    return rows


def current_synced(managed):
    generation = managed['metadata'].get('generation')
    conditions = managed.get('status', {}).get('conditions') or []
    synced = [c for c in conditions if c.get('type') == 'Synced']
    return bool(len(synced) == 1 and synced[0].get('status') == 'True'
                and type(generation) is int and generation > 0
                and type(synced[0].get('observedGeneration')) is int
                and synced[0]['observedGeneration'] == generation)


def incarnation(table):
    if table.get('TableId'):
        return ('TableId', table['TableId'])
    value = table.get('CreationDateTime')
    if isinstance(value, (int, float)):
        value = datetime.datetime.fromtimestamp(value, datetime.timezone.utc)
    elif isinstance(value, str):
        value = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if value and value.tzinfo is None:
        raise ValueError('creation timestamp has no timezone')
    return ('CreationDateTime', value.astimezone(datetime.timezone.utc).isoformat()) if value else None


def validate(directory, baseline, build):
    manifest, inputs = read(directory/'manifest.json'), read(directory/'inputs.json')
    bm, bi = read(baseline/'manifest.json'), read(baseline/'inputs.json')
    require(build.get('status') == 'build completed; behavior not tested', 'no successful matched source build')
    for info in (inputs, bi):
        require(info['provider_sha256'] == build['binary_sha256'], 'executable differs from matched build')
        for key in ('go_mod_sha256', 'go_sum_sha256', 'source_diff_sha256'):
            require(info[key] == build[key], 'source/dependency mismatch: '+key)
        require(info['source_commit'] == build['source_revision'], 'source revision mismatch')
    require(inputs == bi, 'baseline and fault must have identical component and harness identities')
    for item in (manifest, bm):
        require(item.get('scenario') in SCENARIOS, 'unknown scenario')
        require(item.get('experiment_valid') is True, 'harness did not accept execution')
        isolation = item['isolation']
        require(isolation['namespace'] != isolation['parent_namespace'] and isolation['interfaces'] == ['lo'], 'loopback namespace isolation absent')
        require(not [line for line in isolation['routes'].splitlines() if line.strip() and not line.startswith('Iface')], 'unexpected external IPv4 route')
        cleanup = item['cleanup']
        require(cleanup['private_state_removed'] and cleanup['ports_closed'] and all(cleanup['ports_closed'].values()), 'cleanup incomplete')
        require(cleanup['process_returncodes'] and all(x is not None for x in cleanup['process_returncodes']), 'child process outcome absent')
    require(manifest['crd_sha256'] == bm['crd_sha256'], 'baseline and fault CRDs differ')
    require(bm['scenario'] in ('baseline', 'api-proxied-baseline'), 'prerequisite is not an uninterrupted baseline')
    require(bm['terminal_observation'] == 'stable ready binding observed' and bm['intended_key_schema_present'], 'baseline did not converge to intended schema')
    baseline_rows = journal_rows(baseline)
    require(len([r for r in baseline_rows if r['event'] == 'external_request' and r['operation'] == 'CreateTable']) == 1, 'baseline create request count differs from one')
    require(len([r for r in baseline_rows if r['event'] == 'external_response' and r['operation'] == 'CreateTable' and r['status'] == 200]) == 1, 'baseline successful create count differs from one')
    baseline_outcome = read(baseline/'outcome.json')
    require(len(baseline_outcome['inventory']) == 1 and baseline_outcome['inventory'][0]['TableName'] == 'ack-native', 'baseline inventory mismatch')
    require(current_synced(baseline_outcome['managed']), 'baseline lacks current successful reconciliation')
    require(baseline_outcome['inventory'][0]['KeySchema'] == [{'AttributeName':'pk','KeyType':'HASH'}], 'baseline intended schema absent from raw inventory')
    rows = journal_rows(directory)
    def events(name):
        return [r for r in rows if r['event'] == name]
    requests = {r['request_id']:r for r in events('external_request')}
    require(len(requests) == len(events('external_request')), 'duplicate external request identity')
    creates = [r for r in requests.values() if r['operation'] == 'CreateTable']
    replies = [r for r in events('external_response') if r['operation'] == 'CreateTable' and r['status'] == 200]
    for response in events('external_response'):
        require(response['request_id'] in requests and requests[response['request_id']]['seq'] < response['seq'], 'external response has no preceding request')
    require(len(creates) == manifest['create_attempts'] and len(replies) == manifest['successful_create_responses'], 'create counters disagree with journal')
    outcome = read(directory/'outcome.json')
    names = [x['TableName'] for x in outcome['inventory']]
    require(len(names) == len(set(names)), 'duplicate inventory rows')
    intended_schema = any(x['TableName'] == 'ack-native' and x['KeySchema'] == [{'AttributeName':'pk','KeyType':'HASH'}] for x in outcome['inventory'])
    require(intended_schema == manifest['intended_key_schema_present'], 'schema assessment disagrees with inventory')
    conditions = outcome['managed'].get('status', {}).get('conditions') or []
    ready = [c for c in conditions if c.get('type') == 'Ready']
    synced = [c for c in conditions if c.get('type') == 'Synced']
    require(len(ready) <= 1 and len(synced) <= 1, 'ambiguous readiness or reconciliation conditions')
    generation = outcome['managed']['metadata'].get('generation')
    synced_current = bool(synced and synced[0].get('status') == 'True' and type(generation) is int and generation > 0 and synced[0].get('observedGeneration') == generation and type(synced[0].get('observedGeneration')) is int)
    ready_true = bool(ready and ready[0].get('status') == 'True')
    bound = (outcome['managed']['metadata'].get('annotations') or {}).get('crossplane.io/external-name')
    active_binding = sum(x['TableName'] == bound and x.get('TableStatus') == 'ACTIVE' for x in outcome['inventory']) == 1
    scenario = manifest['scenario']
    require(scenario != 'pending-ack-lost' or bm['scenario'] == 'api-proxied-baseline', 'pending fault requires API-proxied baseline')
    boundary = scenario not in ('baseline', 'api-proxied-baseline', 'conflicting-intent')
    if boundary:
        cut = read(directory/'at-cut.json')
        recorded = events('independent_cut_recorded')
        kills = events('provider_killed')
        require(len(recorded) == len(kills) == 1 and kills[0]['returncode'] == -9, 'controller restart cut missing')
        require(recorded[0]['seq'] < kills[0]['seq'], 'controller stopped before independent cut')
        uid = cut['managed']['metadata'].get('uid')
        require(isinstance(uid, str) and bool(uid) and uid == outcome['managed']['metadata'].get('uid'), 'managed-resource identity absent or changed')
        annotations = cut['managed']['metadata'].get('annotations') or {}
        require(annotations.get('crossplane.io/external-name') == 'ack-native', 'deterministic external identity missing at cut')
        require(bool(annotations.get('crossplane.io/external-create-pending')), 'pending marker absent at interruption')
        if scenario == 'pending-ack-lost':
            withheld = events('pending_response_withheld')
            require(len(withheld) == 1 and withheld[0]['status'] == 200 and withheld[0]['seq'] < recorded[0]['seq'], 'pending update boundary missing')
            committed = withheld[0]['committed_response']['metadata']['annotations']
            require(annotations.get('crossplane.io/external-create-pending') == committed.get('crossplane.io/external-create-pending') and bool(committed.get('crossplane.io/external-create-pending')), 'pending write not independently confirmed')
            require(not any(k in annotations for k in ('crossplane.io/external-create-succeeded','crossplane.io/external-create-failed')), 'creation outcome already recorded at pending cut')
            require(not cut['inventory'] and not [r for r in creates if r['seq'] < kills[0]['seq']], 'external create occurred before pending cut')
        elif scenario == 'create-not-committed':
            held = events('create_request_not_forwarded')
            require(len(held) == 1 and held[0]['seq'] < recorded[0]['seq'], 'no-commit injection missing')
            request = requests[held[0]['request_id']]
            require(request['operation'] == 'CreateTable' and request['body'] == held[0]['body'] and request['seq'] < held[0]['seq'], 'no-commit injection request mismatch')
            require(not any(r['request_id'] == held[0]['request_id'] for r in events('external_response')), 'unforwarded request received backend response')
            require(not cut['inventory'] and not [r for r in replies if r['seq'] < kills[0]['seq']], 'external commit observed before no-commit cut')
        else:
            held = events('create_response_withheld')
            require(len(held) == 1 and held[0]['status'] == 200 and held[0]['seq'] < recorded[0]['seq'], 'successful external acknowledgment was not withheld')
            table = held[0]['body']['TableDescription']
            request = requests[held[0]['request_id']]
            require(request['operation'] == 'CreateTable' and request['body']['TableName'] == table['TableName'] and request['seq'] < held[0]['seq'], 'withheld response does not match the selected creation request')
            require(not any(r['request_id'] == held[0]['request_id'] for r in events('frontend_response_sent')), 'withheld create response reached frontend')
            require(len(cut['inventory']) == 1 and incarnation(table) is not None and incarnation(table) == incarnation(cut['inventory'][0]), 'external commit identity not independently established')
    if scenario == 'conflicting-intent':
        fixtures = events('conflicting_resource_created_by_fixture')
        require(len(fixtures) == 1 and len(fixtures[0]['inventory']) == 1, 'conflicting fixture not independently recorded')
        original = fixtures[0]['inventory'][0]
        require(original['TableName'] == 'ack-native' and original['KeySchema'] == [{'AttributeName':'other','KeyType':'HASH'}], 'fixture does not conflict with desired schema')
        require({'Key':'ack-lab-intent','Value':'conflict'} in original.get('InventoryTags', []), 'fixture intent marker absent')
        require(incarnation(original) is not None, 'conflicting fixture incarnation absent')
    if scenario == 'stale-observation':
        stale = events('modeled_stale_observation')
        require(len(stale) == 1 and stale[0]['backend_status'] == 200 and stale[0]['seq'] > events('provider_killed')[0]['seq'], 'modeled stale observation missing or before restart')
        require(incarnation(stale[0]['backend_body']['Table']) == incarnation(read(directory/'at-cut.json')['inventory'][0]), 'stale read did not target the committed resource')
        sent = [r for r in events('frontend_response_sent') if r['request_id'] == stale[0]['request_id']]
        require(len(sent) == 1 and sent[0]['status'] == 400 and sent[0]['body'] == stale[0]['modeled_body'], 'modeled response was not sent')
    manual = events('operator_removed_pending_for_cleanup')
    return {'trace_valid': True, 'scenario': scenario, 'boundary_verified': boundary,
            'provider_sha256': inputs['provider_sha256'], 'source_diff_sha256': inputs['source_diff_sha256'],
            'create_attempts': len(creates), 'successful_create_responses': len(replies),
            'distinct_terminal_table_names': names, 'terminal_observation': manifest['terminal_observation'],
            'intended_key_schema_present': intended_schema,
            'ready_condition_status': ready[0].get('status') if ready else None,
            'synced_true_for_current_generation': synced_current,
            'manual_intervention_for_cleanup': bool(manual),
            'autonomous_progress_observed': manifest['terminal_observation'] == 'stable ready binding observed' and ready_true and active_binding and intended_schema and synced_current and not manual and scenario != 'conflicting-intent',
            'ownership_verified': False, 'live_aws_behavior_established': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('experiment', type=Path)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        result = validate(args.experiment, args.baseline, read(args.build))
    except (ValueError, KeyError, OSError, TypeError) as error:
        result = {'trace_valid': False, 'rejection': str(error)}
    result['verifier_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps(result, indent=2))
    return 0 if result['trace_valid'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

#!/usr/bin/env python3
"""Verify raw native KMS records; distinguish trace validity from findings."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path


def verify(root,baseline=None):
    load=lambda name:json.loads((root/name).read_text())
    outer=json.loads((root.parent/'run.json').read_text())
    assert outer['status']=='command completed' and outer['exit_code']==0 and outer['inputs_unchanged'],'recorder did not confirm completion'
    for item in outer['inputs']:
        assert hashlib.sha256((root.parent/item['snapshot']).read_bytes()).hexdigest()==item['sha256'],'archived input hash differs'
    inputs=load('inputs.json');manifest=load('manifest.json');outcome=load('outcome.json');desired=load('desired.json')
    assert inputs['provider_sha256']=='8b01195f2c3df6d132fb727941f409766aac16841682bf623459feab2bc9b940','unreviewed executable'
    assert inputs['source_commit']=='735590c0d4c328ab3502127c07a5e7c229769733','unexpected CRD source'
    assert manifest['experiment_valid'] and all(manifest['cleanup']['ports_closed'].values()) and manifest['cleanup']['private_state_removed'],'run invalid or cleanup incomplete'
    assert inputs['harness_sha256']==next(x['sha256'] for x in outer['inputs'] if x['original'].endswith('/kms_experiment.py'))
    assert inputs['assessor_sha256']==next(x['sha256'] for x in outer['inputs'] if x['original'].endswith('/assess_snapshot.py'))
    rows=[json.loads(line) for line in (root/'journal.jsonl').read_text().splitlines()]
    assert [x['seq'] for x in rows]==list(range(1,len(rows)+1)),'journal sequence is discontinuous'
    assert not [x for x in rows if x['event']=='proxy_error'],'proxy errors invalidate the experiment'
    requests=[x for x in rows if x['event']=='external_request' and x['operation']=='CreateKey']
    commits=[x for x in rows if x['event']=='external_response' and x['operation']=='CreateKey' and x['status']==200]
    inventory=outcome['inventory'];ids=[x['KeyId'] for x in inventory]
    assert len(ids)==len(set(ids)),'duplicate rows do not prove distinct keys'
    assert set(ids)=={x['body']['KeyMetadata']['KeyId'] for x in commits},'independent inventory differs from successful response identities'
    assert all(x['KeyState']=='Enabled' for x in inventory),'terminal key is not Enabled'
    mr=outcome['managed'];ann=mr['metadata'].get('annotations') or {};bound=ann.get('crossplane.io/external-name')
    assert bound in ids
    assert all(mr['spec']['forProvider'].get(k)==v for k,v in desired['spec']['forProvider'].items()),'desired parameters changed'
    bound_row=next(x for x in inventory if x['KeyId']==bound)
    assert bound_row['Description']==desired['spec']['forProvider']['description']
    conditions=mr['status']['conditions'];ready=next(x for x in conditions if x['type']=='Ready');synced=next(x for x in conditions if x['type']=='Synced')
    assert ready['status']=='True'
    signature=None;start=None;last=None
    for row in [x for x in rows if x['event']=='managed_observed']:
        obj=row['managed'];binding=(obj['metadata'].get('annotations') or {}).get('crossplane.io/external-name')
        eligible=any(c['type']=='Ready' and c['status']=='True' for c in (obj.get('status',{}).get('conditions') or [])) and any(x['KeyId']==binding and x['KeyState']=='Enabled' and x['Description']==desired['spec']['forProvider']['description'] for x in row['inventory'])
        sig=(binding,obj['metadata']['generation']) if eligible else None
        if sig is None or sig!=signature:start=row['monotonic_ns'] if eligible else None
        signature=sig;last=row
    assert start and last['monotonic_ns']-start>=10_000_000_000,'stable-binding observation window not established'
    assert last['managed']==mr and {x['KeyId'] for x in last['inventory']}==set(ids),'terminal snapshot differs from last journal observation'
    def canonical(body):
        body=dict(body)
        if 'Tags' in body:body['Tags']=sorted(body['Tags'],key=lambda x:json.dumps(x,sort_keys=True))
        return json.dumps(body,sort_keys=True)
    intent_equal=len({canonical(x['body']) for x in requests})==1
    result={'trace_valid':True,'run':str(root),'scenario':manifest['scenario'],'provider_sha256':inputs['provider_sha256'],
            'create_attempts':len(requests),'successful_create_responses':len(commits),'inventory_count':len(ids),
            'ready_status':ready['status'],'object_generation':mr['metadata']['generation'],
            'ready_observed_generation':ready.get('observedGeneration'),'synced_status':synced['status'],
            'synced_observed_generation':synced.get('observedGeneration'),'bound_identity':bound,
            'stable_binding_seconds':(last['monotonic_ns']-start)/1e9,
            'extra_creation_observed':False,'scope':'native released provider with Moto; not live AWS or a patched-source comparison'}
    if manifest['scenario'] in ('baseline','api-proxied-baseline'):
        assert len(requests)==len(commits)==len(ids)==1
    elif manifest['scenario']=='pending-ack-lost':
        assert baseline is not None,'accepted proxy baseline is required'
        base=verify(baseline)
        assert base['scenario']=='api-proxied-baseline'
        assert json.loads((baseline/'inputs.json').read_text())==inputs,'baseline and fault identities differ'
        before=load('at-cut.json');ca=before['managed']['metadata'].get('annotations') or {}
        assert before['inventory']==[] and before['managed']['metadata']['uid']==mr['metadata']['uid']
        assert 'crossplane.io/external-create-pending' in ca and not any(k in ca for k in ('crossplane.io/external-create-succeeded','crossplane.io/external-create-failed','crossplane.io/external-name'))
        one=lambda event:next(x for x in rows if x['event']==event)
        held=one('pending_response_withheld');oracle=one('independent_cut_recorded');killed=one('provider_killed')
        assert held['status']==200 and held['method']=='PUT'
        assert held['committed_response']['metadata']['annotations']['crossplane.io/external-create-pending']==ca['crossplane.io/external-create-pending']
        assert held['seq']<oracle['seq']<killed['seq'] and killed['returncode']==-9
        restart=next(x for x in rows if x['event']=='process_started' and x['name']=='provider-after')
        start=one('guard_observation_started');end=one('guard_observation_finished');manual=one('operator_removed_pending_for_cleanup')
        assert killed['seq']<restart['seq']<start['seq']<end['seq']<manual['seq']
        assert end['monotonic_ns']-start['monotonic_ns']>=10_000_000_000
        samples=[x for x in rows if x['event']=='guard_observation']
        assert samples and all(x['inventory']==[] for x in samples)
        assert all(not any(c.get('type')=='Ready' and c.get('status')=='True' for c in (x['managed'].get('status',{}).get('conditions') or [])) for x in samples)
        assert any('cannot determine creation result' in json.dumps(x['managed'].get('status',{})) for x in samples)
        assert len(requests)==len(commits)==len(ids)==1 and requests[0]['seq']>manual['seq']
        result.update(boundary_verified=True,guard_observed=True,
                      guard_window_seconds=(end['monotonic_ns']-start['monotonic_ns'])/1e9,
                      create_attempts_before_manual_cleanup=0,
                      manual_intervention_for_cleanup=True)
    else:
        assert baseline is not None,'accepted baseline is required'
        base=verify(baseline)
        assert base['scenario']=='baseline'
        bi=json.loads((baseline/'inputs.json').read_text())
        assert bi==inputs,'baseline and fault component identities differ'
        before=load('at-cut.json');original=before['inventory'][0]['KeyId']
        assert len(before['inventory'])==1 and before['managed']['metadata']['uid']==mr['metadata']['uid']
        assert all(before['managed']['spec']['forProvider'].get(k)==v for k,v in desired['spec']['forProvider'].items())
        ca=before['managed']['metadata'].get('annotations') or {}
        assert not ca.get('crossplane.io/external-name')
        pending=datetime.datetime.fromisoformat(ca['crossplane.io/external-create-pending']);succeeded=datetime.datetime.fromisoformat(ca['crossplane.io/external-create-succeeded'])
        assert pending<=succeeded,'this trace does not establish the declared succeeded-marker schedule'
        one=lambda event:next(x for x in rows if x['event']==event)
        held=one('create_response_withheld');oracle=one('independent_cut_recorded');killed=one('provider_killed')
        restart=next(x for x in rows if x['event']=='process_started' and x['name']=='provider-after')
        assert held['status']==200 and held['body']['KeyMetadata']['KeyId']==original
        assert commits[0]['seq']<held['seq']<oracle['seq']<killed['seq']<restart['seq'] and killed['returncode']==-9
        assert intent_equal,'create requests do not express matching parameters'
        if len(requests)>1:assert requests[1]['seq']>restart['seq']
        result.update(original_identity=original,original_still_enabled=original in ids,
                      original_is_unbound=original in ids and bound!=original,
                      create_payloads_identical=intent_equal,
                      extra_creation_observed=len(ids)>1 and original in ids and len(commits)>1,
                      boundary_verified=True)
    cleanup=load('external-cleanup.json')
    assert {x['KeyId'] for x in cleanup}==set(ids) and all(x['KeyState']=='PendingDeletion' for x in cleanup)
    result['cleanup_verified']=True
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);p.add_argument('--baseline',type=Path);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    try:result=verify(args.run,args.baseline)
    except (AssertionError,OSError,KeyError,StopIteration,ValueError,TypeError) as e:result={'trace_valid':False,'run':str(args.run),'reason':type(e).__name__+': '+str(e)}
    with args.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result,indent=2));return 0 if result['trace_valid'] else 1


if __name__=='__main__':raise SystemExit(main())

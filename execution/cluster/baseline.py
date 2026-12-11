#!/usr/bin/env python3
"""One disposable full Crossplane package-manager baseline against Moto.

No injected failure, matched patch comparison or live AWS operation occurs.
Kubeconfig and cluster credentials stay outside the evidence directory.
"""
import argparse
import datetime
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import time
import traceback
import uuid
from urllib.parse import urlsplit


KIND_URL = 'https://github.com/kubernetes-sigs/kind/releases/download/v0.33.0/kind-linux-amd64'
KIND_SHA = 'aee6151561422756b764a4ae28e7f44cda5af5a9eead3cc9985112b1de8d8e0d'
CRANE_URL = 'https://github.com/google/go-containerregistry/releases/download/v0.22.1/go-containerregistry_Linux_x86_64.tar.gz'
CRANE_SHA = '0ab7a1d6932a213aed964ce97666c3077fe691c8606413674a8b3e0b9ec4cda0'
NODE = 'kindest/node:v1.35.8@sha256:07b2536e30b803ed61d1677a79df6115f798ce64c80f9e22f6ed45afd09323c0'
VERSION = '2.3.3'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check_snapshot(managed, inventory):
    """Ready alone cannot establish inventory, current reconciliation or ownership."""
    conditions = managed.get('status', {}).get('conditions') or []
    ready = [c for c in conditions if c.get('type') == 'Ready']
    synced = [c for c in conditions if c.get('type') == 'Synced']
    generation = managed.get('metadata', {}).get('generation')
    annotations = managed.get('metadata', {}).get('annotations') or {}
    uid = managed.get('metadata', {}).get('uid')
    return bool(isinstance(uid,str) and bool(uid) and len(ready) == len(synced) == 1 and ready[0].get('status') == 'True'
                and synced[0].get('status') == 'True' and type(generation) is int and generation > 0
                and type(synced[0].get('observedGeneration')) is int
                and synced[0]['observedGeneration'] == generation
                and annotations.get('crossplane.io/external-name') == 'ack-full'
                and len(inventory) == 1 and inventory[0].get('TableName') == 'ack-full'
                and inventory[0].get('TableStatus') == 'ACTIVE'
                and inventory[0].get('KeySchema') == [{'AttributeName':'pk','KeyType':'HASH'}])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--tools', type=Path, required=True)
    args = parser.parse_args()
    out, tools = args.output.resolve(), args.tools.resolve()
    out.mkdir(parents=True, exist_ok=False)
    tools.mkdir(parents=True, exist_ok=False)
    result = {'scope':__doc__, 'valid':False, 'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'kind_node':NODE, 'crossplane_chart_version':VERSION, 'faults_injected':False,
              'live_aws':False, 'ownership_verified':False}
    cluster = 'ack-full'
    cluster_owned = False
    env = {**os.environ, 'KUBECONFIG':str(tools/'kubeconfig')}
    counter = 0
    def save(name, value):
        (out/name).write_text(json.dumps(value, indent=2)+'\n')
    def run(argv, timeout=60, required=True):
        nonlocal counter
        counter += 1
        argv = [str(x) for x in argv]
        started = datetime.datetime.now(datetime.timezone.utc).isoformat()
        process = subprocess.run(argv, env=env, text=True, capture_output=True, timeout=timeout)
        stem = f'{counter:04d}'
        (out/(stem+'.stdout')).write_text(process.stdout)
        (out/(stem+'.stderr')).write_text(process.stderr)
        with (out/'commands.jsonl').open('a') as journal:
            journal.write(json.dumps({'seq':counter,'started_utc':started,'argv':argv,'returncode':process.returncode,'stdout':stem+'.stdout','stderr':stem+'.stderr'})+'\n')
        if required and process.returncode:
            raise RuntimeError('command '+stem+' failed: '+process.stderr[-1500:])
        return process
    kubectl = shutil.which('kubectl')
    helm = shutil.which('helm')
    kind = tools/'kind'
    moto_image = 'ack-lab-moto:'+os.environ.get('GITHUB_RUN_ID',uuid.uuid4().hex)
    def apply(name, document):
        path = out/(name+'.json')
        path.write_text(json.dumps(document, indent=2)+'\n')
        return run([kubectl,'apply','-f',path])
    inventory_code = "import boto3,json; c=boto3.client('dynamodb',endpoint_url='http://127.0.0.1:5000',region_name='us-east-1',aws_access_key_id='fixture',aws_secret_access_key='fixture'); print(json.dumps([c.describe_table(TableName=n)['Table'] for n in c.list_tables()['TableNames']],default=str))"
    def inventory():
        return json.loads(run([kubectl,'-n','ack-lab','exec','deployment/moto','--','/opt/moto/bin/python','-c',inventory_code]).stdout)
    try:
        if not kubectl or not helm or shutil.disk_usage(out).free < 32*1024**3:
            raise RuntimeError('kubectl, helm and 32 GiB free disk are required')
        result['host_tools'] = {name:{'path':path,'sha256':sha(Path(path).resolve())} for name,path in [('kubectl',kubectl),('helm',helm)]}
        run([helm,'version','--short'])
        client = json.loads(run([kubectl,'version','--client','-o','json']).stdout)
        minor = int(client['clientVersion']['minor'].rstrip('+'))
        if minor not in (34,35,36):
            raise RuntimeError('kubectl is outside one-minor skew of Kubernetes 1.35')
        run(['curl','-fLsS','--connect-timeout','15','--max-time','180','-o',kind,KIND_URL],timeout=190)
        if sha(kind) != KIND_SHA:
            raise RuntimeError('kind executable checksum mismatch')
        kind.chmod(0o755)
        archive = tools/'crane.tar.gz'
        run(['curl','-fLsS','--connect-timeout','15','--max-time','180','-o',archive,CRANE_URL],timeout=190)
        if sha(archive) != CRANE_SHA:
            raise RuntimeError('crane asset checksum mismatch')
        with tarfile.open(archive) as source:
            source.extractall(tools/'crane', filter='data')
        crane = tools/'crane/crane'
        def resolve(image):
            digest = run([crane,'digest',image],timeout=120).stdout.strip()
            if len(digest) != 71 or not digest.startswith('sha256:') or any(x not in '0123456789abcdef' for x in digest[7:]):
                raise RuntimeError('invalid OCI digest for '+image)
            return image.rsplit(':',1)[0]+'@'+digest
        result['images'] = {name:resolve(image) for name,image in [
            ('crossplane','xpkg.crossplane.io/crossplane/crossplane:v'+VERSION),
            ('family','xpkg.upbound.io/upbound/provider-family-aws:v2.9.0'),
            ('dynamodb','xpkg.upbound.io/upbound/provider-aws-dynamodb:v2.9.0')]}
        run(['docker','pull','ubuntu:24.04'],timeout=180)
        ubuntu = json.loads(run(['docker','image','inspect','ubuntu:24.04']).stdout)[0]
        base_ref = ubuntu['RepoDigests'][0]
        if '@sha256:' not in base_ref:
            raise RuntimeError('Ubuntu base digest absent')
        result['moto_base_ref'] = base_ref
        run(['docker','build','--build-arg','BASE_REF='+base_ref,'--tag',moto_image,
             '--file','execution/cluster/Dockerfile.moto','execution/native'],timeout=600)
        result['moto_image'] = json.loads(run(['docker','image','inspect',moto_image]).stdout)[0]
        existing = run([kind,'get','clusters']).stdout.splitlines()
        if cluster in existing:
            raise RuntimeError('preexisting ack-full cluster must be preserved; refusing execution')
        cluster_owned = True
        save('cluster-creation-authorized.json',{'name':cluster,'preexisting_absence_checked':True})
        run([kind,'create','cluster','--name',cluster,'--image',NODE,'--wait','180s'],timeout=300)
        kubeconfig = subprocess.check_output([str(kind),'get','kubeconfig','--name',cluster],env=env,text=True,timeout=30)
        (tools/'kubeconfig').write_text(kubeconfig)
        (tools/'kubeconfig').chmod(0o600)
        # Never write the raw kubeconfig or client keys to the evidence directory.
        config = json.loads(subprocess.check_output([kubectl,'config','view','--minify','-o','json'],env=env,text=True,timeout=30))
        server = config['clusters'][0]['cluster']['server']
        if not ipaddress.ip_address(urlsplit(server).hostname).is_loopback:
            raise RuntimeError('cluster API is not loopback-bound')
        result['api_server'] = server
        run([kubectl,'version','-o','json'])
        run([kind,'load','docker-image',moto_image,'--name',cluster],timeout=180)
        run([helm,'repo','add','ack-crossplane','https://charts.crossplane.io/stable'])
        run([helm,'repo','update','ack-crossplane'],timeout=120)
        run([helm,'pull','ack-crossplane/crossplane','--version',VERSION,'--destination',tools],timeout=120)
        chart = tools/('crossplane-'+VERSION+'.tgz')
        result['chart_sha256'] = sha(chart)
        run([helm,'install','crossplane',chart,'--namespace','crossplane-system','--create-namespace',
             '--set','image.repository='+result['images']['crossplane'],'--set','image.ignoreTag=true','--wait','--timeout','5m'],timeout=330)
        apply('runtime', {'apiVersion':'pkg.crossplane.io/v1beta1','kind':'DeploymentRuntimeConfig','metadata':{'name':'ack-runtime'},
              'spec':{'deploymentTemplate':{'spec':{'selector':{},'template':{'spec':{'containers':[{'name':'package-runtime',
              'env':[{'name':'AWS_EC2_METADATA_DISABLED','value':'true'},{'name':'GOMAXPROCS','value':'2'},{'name':'GOMEMLIMIT','value':'2GiB'}],
              'resources':{'requests':{'cpu':'100m','memory':'512Mi'},'limits':{'cpu':'2','memory':'4Gi'}}}]}}}}}})
        for name in ('family','dynamodb'):
            apply('provider-'+name,{'apiVersion':'pkg.crossplane.io/v1','kind':'Provider','metadata':{'name':'ack-'+name},
                  'spec':{'package':result['images'][name],'runtimeConfigRef':{'name':'ack-runtime'}}})
            run([kubectl,'wait','--for=condition=Healthy','provider.pkg.crossplane.io/ack-'+name,'--timeout=300s'],timeout=320)
        apply('namespace',{'apiVersion':'v1','kind':'Namespace','metadata':{'name':'ack-lab'}})
        apply('moto',{'apiVersion':'apps/v1','kind':'Deployment','metadata':{'name':'moto','namespace':'ack-lab'},'spec':{'replicas':1,
              'selector':{'matchLabels':{'app':'moto'}},'template':{'metadata':{'labels':{'app':'moto'}},'spec':{
              'securityContext':{'runAsNonRoot':True,'runAsUser':65532,'runAsGroup':65532},
              'containers':[{'name':'moto','image':moto_image,'imagePullPolicy':'Never','ports':[{'containerPort':5000}],
              'securityContext':{'allowPrivilegeEscalation':False,'readOnlyRootFilesystem':True,'capabilities':{'drop':['ALL']}},
              'resources':{'requests':{'cpu':'100m','memory':'256Mi'},'limits':{'cpu':'1','memory':'1Gi'}},
              'readinessProbe':{'tcpSocket':{'port':5000},'initialDelaySeconds':2},
              'volumeMounts':[{'name':'tmp','mountPath':'/tmp'}]}],'volumes':[{'name':'tmp','emptyDir':{}}]}}}})
        apply('moto-service',{'apiVersion':'v1','kind':'Service','metadata':{'name':'moto','namespace':'ack-lab'},
              'spec':{'type':'ClusterIP','selector':{'app':'moto'},'ports':[{'port':5000,'targetPort':5000}]}})
        run([kubectl,'-n','ack-lab','rollout','status','deployment/moto','--timeout=120s'],timeout=140)
        if inventory() != []:
            raise RuntimeError('initial emulator inventory is not empty')
        apply('fixture-secret',{'apiVersion':'v1','kind':'Secret','metadata':{'name':'fixture','namespace':'ack-lab'},
              'stringData':{'creds':'[default]\naws_access_key_id = fixture\naws_secret_access_key = fixture\n'}})
        apply('providerconfig',{'apiVersion':'aws.m.upbound.io/v1beta1','kind':'ProviderConfig','metadata':{'name':'fixture','namespace':'ack-lab'},
              'spec':{'credentials':{'source':'Secret','secretRef':{'namespace':'ack-lab','name':'fixture','key':'creds'}},
              'endpoint':{'services':['dynamodb'],'url':{'type':'Static','static':'http://moto.ack-lab.svc.cluster.local:5000'}},
              'skip_credentials_validation':True,'skip_metadata_api_check':True,'skip_requesting_account_id':True}})
        apply('managed-table',{'apiVersion':'dynamodb.aws.m.upbound.io/v1beta1','kind':'Table','metadata':{'name':'ack-full','namespace':'ack-lab'},
              'spec':{'providerConfigRef':{'name':'fixture','kind':'ProviderConfig'},'forProvider':{'region':'us-east-1','billingMode':'PAY_PER_REQUEST',
              'hashKey':'pk','attribute':[{'name':'pk','type':'S'}],'tags':{'ack-lab-intent':'desired'}}}})
        stable = None;last_signature=None
        deadline = time.monotonic()+180
        while time.monotonic() < deadline:
            managed = json.loads(run([kubectl,'-n','ack-lab','get','table.dynamodb.aws.m.upbound.io','ack-full','-o','json']).stdout)
            tables = inventory()
            save('latest-observation.json',{'managed':managed,'inventory':tables})
            if check_snapshot(managed,tables):
                signature=json.dumps([managed['metadata']['uid'],managed['metadata']['generation'],[(t.get('TableId'),t.get('CreationDateTime')) for t in tables]],sort_keys=True)
                if stable is None or signature != last_signature: stable=time.monotonic();last_signature=signature
                if time.monotonic()-stable >= 10: break
            else: stable=None;last_signature=None
            time.sleep(2)
        else:
            raise RuntimeError('intended schema/current reconciliation/inventory did not converge within 180s')
        save('accepted-observation.json',{'managed':managed,'inventory':tables,'ownership_verified':False})
        run([kubectl,'-n','ack-lab','delete','table.dynamodb.aws.m.upbound.io','ack-full','--wait=true','--timeout=180s'],timeout=200)
        final = inventory()
        save('external-cleanup.json',final)
        if final != []:
            raise RuntimeError('provider deletion left external resources')
        result['valid'] = True
    except BaseException as error:
        result['failure'] = type(error).__name__+': '+str(error)
        (out/'exception.txt').write_text(traceback.format_exc())
    finally:
        if kubectl and (tools/'kubeconfig').exists():
            for resource in ('pods','deployments','providers.pkg.crossplane.io','providerrevisions.pkg.crossplane.io','events'):
                try: run([kubectl,'get',resource,'-A','-o','json'],required=False)
                except Exception as error: result.setdefault('diagnostic_errors',[]).append(str(error))
            for namespace in ('crossplane-system','ack-lab'):
                try: run([kubectl,'-n',namespace,'logs','--all-containers=true','--all-pods=true','--prefix=true','--tail=300','deployment/'+('crossplane' if namespace=='crossplane-system' else 'moto')],required=False)
                except Exception as error: result.setdefault('diagnostic_errors',[]).append(str(error))
        result['cluster_creation_attempted'] = cluster_owned
        if cluster_owned:
            try:
                deletion = run([kind,'delete','cluster','--name',cluster],timeout=150,required=False)
                remaining = run(['docker','ps','--all','--filter','label=io.x-k8s.kind.cluster='+cluster,'--format','{{.ID}}'],required=False)
                result['cluster_cleanup_verified'] = deletion.returncode == 0 and remaining.returncode == 0 and not remaining.stdout.strip()
            except Exception as error:
                result['cluster_cleanup_verified'] = False
                result['cleanup_error'] = str(error)
        else: result['cluster_cleanup_verified'] = None
        (tools/'kubeconfig').unlink(missing_ok=True)
        result['kubeconfig_removed'] = not (tools/'kubeconfig').exists()
        if cluster_owned and not result['cluster_cleanup_verified']: result['valid']=False
        result['finished_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        save('manifest.json',result)
    print(json.dumps(result,indent=2))
    return 0 if result['valid'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

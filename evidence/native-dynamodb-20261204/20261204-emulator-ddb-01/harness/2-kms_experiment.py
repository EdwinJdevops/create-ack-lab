#!/usr/bin/env python3
"""Actual released KMS controller, genuine API server, Moto, isolated loopback.

Native controller cohort: no Crossplane core, package manager, kubelet or live
AWS. Fault scenario commits CreateKey, withholds its response, waits for the
async succeeded marker, records independent state, then kills the provider.
"""
import argparse
import datetime as dt
import fcntl
import gzip
import hashlib
import http.client
import http.server
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.request
import urllib.parse


def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def encode(value):
    if isinstance(value,dt.datetime):return value.isoformat()
    raise TypeError(type(value).__name__)


def save(path,value):
    temp=path.with_suffix('.tmp')
    with temp.open('w') as f:
        json.dump(value,f,indent=2,default=encode);f.write('\n');f.flush();os.fsync(f.fileno())
    temp.replace(path)


def begin_cleanup(journal,teardown,release,result):
    """Recording failure must not prevent child shutdown and private-state removal."""
    try:
        journal('teardown_started')
    except OSError as error:
        result['recording_failure']=str(error)
        result['experiment_valid']=False
    finally:
        teardown.set()
        release.set()


def wait(fn,seconds,label):
    from botocore.exceptions import EndpointConnectionError
    until=time.monotonic()+seconds;last=None
    while time.monotonic()<until:
        try:
            value=fn()
            if value:return value
        except (OSError,urllib.error.HTTPError,EndpointConnectionError) as e:last=str(e)
        time.sleep(.5)
    raise RuntimeError(f'{label}: {seconds}s observation window exceeded; last error={last}')


def certs(pki):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes,serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID
    pki.mkdir();now=dt.datetime.now(dt.timezone.utc)
    def name(cn,org=None):
        attrs=[x509.NameAttribute(NameOID.COMMON_NAME,cn)]
        if org:attrs.append(x509.NameAttribute(NameOID.ORGANIZATION_NAME,org))
        return x509.Name(attrs)
    cak=rsa.generate_private_key(public_exponent=65537,key_size=2048);can=name('ack-lab disposable CA')
    def builder(subject,key):
        return x509.CertificateBuilder().subject_name(subject).issuer_name(can).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-dt.timedelta(minutes=5)).not_valid_after(now+dt.timedelta(days=1))
    def write(stem,key,cert):
        (pki/(stem+'.key')).write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.TraditionalOpenSSL,serialization.NoEncryption()));(pki/(stem+'.key')).chmod(0o600)
        (pki/(stem+'.crt')).write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    ca=builder(can,cak).add_extension(x509.BasicConstraints(ca=True,path_length=None),True).sign(cak,hashes.SHA256());write('ca',cak,ca)
    for stem,subject,usage in [('tls',name('localhost'),ExtendedKeyUsageOID.SERVER_AUTH),('admin',name('ack-admin','system:masters'),ExtendedKeyUsageOID.CLIENT_AUTH)]:
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048);b=builder(subject,key).add_extension(x509.ExtendedKeyUsage([usage]),False)
        if stem=='tls':b=b.add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1')),x509.DNSName('localhost')]),False)
        write(stem,key,b.sign(cak,hashes.SHA256()))


def child(args):
    import boto3
    from botocore.config import Config
    import yaml
    out,tools,source=args.output,args.tools,args.source
    out.mkdir(exist_ok=False)
    lock=threading.Lock();seq=0
    def journal(event,**fields):
        nonlocal seq
        with lock:
            seq+=1
            row={'seq':seq,'utc':dt.datetime.now(dt.timezone.utc).isoformat(),'monotonic_ns':time.monotonic_ns(),'event':event,**fields}
            with (out/'journal.jsonl').open('a') as f:f.write(json.dumps(row,default=encode)+'\n');f.flush();os.fsync(f.fileno())
    private=Path(tempfile.mkdtemp(prefix='ack-native-private-'))
    processes=[];logs=[];proxy=None;api_proxy=None;release=threading.Event();cut=threading.Event();teardown=threading.Event()
    calls=[];responses=[];proxy_errors=[];injected=False
    result={'scenario':args.scenario,'experiment_valid':False,'scope':__doc__,
            'observation_windows_seconds':{'api_startup':45,'provider_startup':90,'async_marker':10,'recovery':120,'stable_binding':10}}
    def spawn(name,argv,env=None):
        f=(out/(name+'.log')).open('wb');logs.append(f)
        p=subprocess.Popen([str(x) for x in argv],stdout=f,stderr=subprocess.STDOUT,env=env)
        processes.append(p);journal('process_started',name=name,pid=p.pid,argv=[str(x) for x in argv]);return p
    try:
        ns=os.readlink('/proc/self/ns/net');devices=Path('/proc/net/dev').read_text();routes=Path('/proc/net/route').read_text()
        interfaces=[x.split(':')[0].strip() for x in devices.splitlines() if ':' in x]
        assert ns!=args.parent_namespace and interfaces==['lo']
        assert not [x for x in routes.splitlines() if x.strip() and not x.startswith('Iface')]
        result['isolation']={'namespace':ns,'parent_namespace':args.parent_namespace,'interfaces':interfaces,'routes':routes}
        s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);flags=struct.unpack('16sH',fcntl.ioctl(s.fileno(),0x8913,struct.pack('16sH',b'lo',0))[:18])[1];fcntl.ioctl(s.fileno(),0x8914,struct.pack('16sH',b'lo',flags|1));s.close()
        certs(private/'pki');pki=private/'pki'
        ctx=ssl.create_default_context(cafile=str(pki/'ca.crt'));ctx.load_cert_chain(str(pki/'admin.crt'),str(pki/'admin.key'))
        binaries=tools/'envtest/controller-tools/envtest'
        spawn('etcd',[binaries/'etcd','--data-dir',private/'etcd','--listen-client-urls','http://127.0.0.1:2379','--advertise-client-urls','http://127.0.0.1:2379','--listen-peer-urls','http://127.0.0.1:2380','--initial-advertise-peer-urls','http://127.0.0.1:2380','--initial-cluster','default=http://127.0.0.1:2380'])
        spawn('apiserver',[binaries/'kube-apiserver','--etcd-servers=http://127.0.0.1:2379','--secure-port=6443','--bind-address=127.0.0.1','--advertise-address=127.0.0.1','--service-cluster-ip-range=10.0.0.0/24','--authorization-mode=RBAC','--client-ca-file='+str(pki/'ca.crt'),'--tls-cert-file='+str(pki/'tls.crt'),'--tls-private-key-file='+str(pki/'tls.key'),'--service-account-key-file='+str(pki/'tls.key'),'--service-account-signing-key-file='+str(pki/'tls.key'),'--service-account-issuer=https://ack-lab.invalid','--allow-privileged=false'])
        def kube(path,method='GET',value=None):
            req=urllib.request.Request('https://127.0.0.1:6443'+path,data=None if value is None else json.dumps(value).encode(),method=method,headers={'Content-Type':'application/json'})
            with urllib.request.urlopen(req,context=ctx,timeout=10) as r:
                b=r.read();return json.loads(b) if b.startswith((b'{',b'[')) else b.decode()
        wait(lambda:kube('/readyz')=='ok',45,'API startup')
        spawn('moto',[tools/'moto-venv/bin/moto_server','-H','127.0.0.1','-p','8000'])
        client=boto3.client('kms',endpoint_url='http://127.0.0.1:8000',region_name='us-east-1',aws_access_key_id='fixture',aws_secret_access_key='fixture',config=Config(connect_timeout=1,read_timeout=3,retries={'total_max_attempts':1}))
        def inventory():return [client.describe_key(KeyId=x['KeyId'])['KeyMetadata'] for x in client.list_keys()['Keys']]
        wait(lambda:inventory()==[],30,'empty emulator inventory')
        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version='HTTP/1.1'
            def log_message(self,*a):pass
            def do_POST(self):
                nonlocal injected
                c=None
                try:
                    body=self.rfile.read(int(self.headers.get('Content-Length',0)));op=self.headers.get('X-Amz-Target','').split('.')[-1]
                    journal('external_request',operation=op,body=json.loads(body))
                    if op=='CreateKey':calls.append(json.loads(body))
                    c=http.client.HTTPConnection('127.0.0.1',8000,timeout=120)
                    headers={k:v for k,v in self.headers.items() if k.lower() not in ('host','connection','transfer-encoding')}
                    c.request('POST',self.path,body,headers);r=c.getresponse();b=r.read();parsed=json.loads(b)
                    journal('external_response',operation=op,status=r.status,body=parsed)
                    if op=='CreateKey' and r.status==200:
                        responses.append(parsed)
                        if args.scenario=='create-committed' and not injected:
                            injected=True;journal('create_response_withheld',status=r.status,body=parsed);cut.set()
                            if not release.wait(120):raise RuntimeError('withheld response release deadline')
                            journal('withheld_connection_closed');self.close_connection=True;return
                    self.send_response(r.status)
                    for k,v in r.getheaders():
                        if k.lower() not in ('connection','transfer-encoding','content-length'):self.send_header(k,v)
                    self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);self.wfile.flush()
                except (BrokenPipeError,ConnectionResetError):self.close_connection=True
                except Exception as e:
                    proxy_errors.append(str(e));journal('proxy_error',error=str(e));self.close_connection=True
                finally:
                    if c:c.close()
        class Server(http.server.ThreadingHTTPServer):daemon_threads=True;allow_reuse_address=True
        proxy=Server(('127.0.0.1',8002),Handler);threading.Thread(target=proxy.serve_forever,daemon=True).start()
        if args.scenario in ('api-proxied-baseline','pending-ack-lost'):
            used=False;api_lock=threading.Lock()
            resource_path='/apis/kms.aws.m.upbound.io/v1beta1/namespaces/ack-lab/keys/ack-native'
            class APIHandler(http.server.BaseHTTPRequestHandler):
                protocol_version='HTTP/1.1'
                def log_message(self,*a):pass
                def handle_request(self):
                    nonlocal used
                    connection=None
                    try:
                        body=self.rfile.read(int(self.headers.get('Content-Length',0)))
                        connection=http.client.HTTPSConnection('127.0.0.1',6443,context=ctx,timeout=600)
                        headers={k:v for k,v in self.headers.items() if k.lower() not in ('host','connection','transfer-encoding')}
                        connection.request(self.command,self.path,body,headers);response=connection.getresponse()
                        watch=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('watch',['false'])[0].lower() in ('true','1')
                        streaming=response.chunked and self.command=='GET' and watch
                        data=None if streaming else response.read()
                        selected=args.scenario=='pending-ack-lost' and self.command=='PUT' and self.path==resource_path and response.status==200
                        committed=None;withhold=False
                        if selected:
                            decoded=gzip.decompress(data) if response.getheader('Content-Encoding')=='gzip' else data
                            committed=json.loads(decoded);annotations=committed['metadata'].get('annotations') or {}
                            eligible='crossplane.io/external-create-pending' in annotations and not any(k in annotations for k in ('crossplane.io/external-create-succeeded','crossplane.io/external-create-failed'))
                            with api_lock:
                                withhold=eligible and not used
                                if withhold:used=True
                        if withhold:
                            journal('pending_response_withheld',status=response.status,method=self.command,path=self.path,committed_response=committed);cut.set()
                            if not release.wait(120):raise RuntimeError('pending response release deadline')
                            journal('withheld_connection_closed');self.close_connection=True;return
                        self.send_response(response.status)
                        for k,v in response.getheaders():
                            if k.lower() not in ('connection','transfer-encoding','content-length'):self.send_header(k,v)
                        self.send_header('Transfer-Encoding','chunked') if streaming else self.send_header('Content-Length',str(len(data)))
                        self.end_headers()
                        if streaming:
                            while chunk:=response.read1(16384):
                                self.wfile.write(f'{len(chunk):x}\r\n'.encode()+chunk+b'\r\n');self.wfile.flush()
                            self.wfile.write(b'0\r\n\r\n')
                        else:self.wfile.write(data)
                        self.wfile.flush()
                    except (BrokenPipeError,ConnectionResetError):self.close_connection=True
                    except Exception as e:
                        if teardown.is_set():journal('api_transport_closed_during_teardown',error=str(e))
                        else:proxy_errors.append(str(e));journal('proxy_error',error=str(e))
                        self.close_connection=True
                    finally:
                        if connection:connection.close()
                do_GET=do_POST=do_PUT=do_PATCH=do_DELETE=handle_request
            api_proxy=Server(('127.0.0.1',7443),APIHandler)
            server_context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);server_context.load_cert_chain(str(pki/'tls.crt'),str(pki/'tls.key'));server_context.load_verify_locations(str(pki/'ca.crt'));server_context.verify_mode=ssl.CERT_REQUIRED
            api_proxy.socket=server_context.wrap_socket(api_proxy.socket,server_side=True)
            threading.Thread(target=api_proxy.serve_forever,daemon=True).start()
        files=['aws.upbound.io_providerconfigs.yaml','aws.upbound.io_providerconfigusages.yaml','aws.m.upbound.io_providerconfigs.yaml','aws.m.upbound.io_clusterproviderconfigs.yaml','aws.m.upbound.io_providerconfigusages.yaml','kms.aws.m.upbound.io_keys.yaml']
        result['crd_sha256']={}
        for name in files:
            f=source/'package/crds'/name;obj=yaml.safe_load(f.read_text());result['crd_sha256'][name]=sha(f)
            kube('/apis/apiextensions.k8s.io/v1/customresourcedefinitions','POST',obj)
            wait(lambda:any(x.get('type')=='Established' and x.get('status')=='True' for x in (kube('/apis/apiextensions.k8s.io/v1/customresourcedefinitions/'+obj['metadata']['name']).get('status',{}).get('conditions') or [])),20,'CRD Established')
        kube('/api/v1/namespaces','POST',{'apiVersion':'v1','kind':'Namespace','metadata':{'name':'ack-lab'}})
        kube('/api/v1/namespaces/ack-lab/secrets','POST',{'apiVersion':'v1','kind':'Secret','metadata':{'name':'fixture'},'stringData':{'creds':'[default]\naws_access_key_id = fixture\naws_secret_access_key = fixture\n'}})
        pc={'apiVersion':'aws.m.upbound.io/v1beta1','kind':'ProviderConfig','metadata':{'name':'fixture','namespace':'ack-lab'},'spec':{'credentials':{'source':'Secret','secretRef':{'namespace':'ack-lab','name':'fixture','key':'creds'}},'endpoint':{'services':['kms'],'url':{'type':'Static','static':'http://127.0.0.1:8002'}},'skip_credentials_validation':True,'skip_metadata_api_check':True,'skip_requesting_account_id':True}}
        save(out/'providerconfig.json',pc);kube('/apis/aws.m.upbound.io/v1beta1/namespaces/ack-lab/providerconfigs','POST',pc)
        config={'apiVersion':'v1','kind':'Config','clusters':[{'name':'lab','cluster':{'server':'https://127.0.0.1:6443','certificate-authority':str(pki/'ca.crt')}}],'users':[{'name':'lab','user':{'client-certificate':str(pki/'admin.crt'),'client-key':str(pki/'admin.key')}}],'contexts':[{'name':'lab','context':{'cluster':'lab','user':'lab'}}],'current-context':'lab'}
        if api_proxy:config['clusters'][0]['cluster']['server']='https://127.0.0.1:7443'
        (private/'kubeconfig').write_text(yaml.safe_dump(config));(private/'kubeconfig').chmod(0o600)
        env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','LC_ALL')}
        env.update(KUBECONFIG=str(private/'kubeconfig'),HOME=str(private),AWS_EC2_METADATA_DISABLED='true',GOMAXPROCS='2',GOMEMLIMIT='2GiB')
        def provider(name):
            p=spawn(name,[tools/'provider-kms','--debug','--poll=1s','--sync=1m','--certs-dir='+str(pki),'--metrics-bind-address=127.0.0.1:8080','--health-probe-bind-addr=127.0.0.1:8081'],env)
            def healthy():
                if p.poll() is not None:raise RuntimeError(name+' exited '+str(p.returncode))
                with urllib.request.urlopen('http://127.0.0.1:8081/readyz',timeout=2) as r:return r.status==200
            wait(healthy,90,name+' startup');return p
        p=provider('provider-before')
        path='/apis/kms.aws.m.upbound.io/v1beta1/namespaces/ack-lab/keys/ack-native'
        desired={'apiVersion':'kms.aws.m.upbound.io/v1beta1','kind':'Key','metadata':{'name':'ack-native','namespace':'ack-lab'},'spec':{'providerConfigRef':{'name':'fixture','kind':'ProviderConfig'},'forProvider':{'region':'us-east-1','description':'create-ack-lab assigned identity experiment','deletionWindowInDays':7}}}
        save(out/'desired.json',desired);kube(path.rsplit('/',1)[0],'POST',desired)
        if args.scenario in ('create-committed','pending-ack-lost'):
            if not cut.wait(90):raise RuntimeError('CreateKey commit boundary not reached')
            if args.scenario=='create-committed':wait(lambda:'crossplane.io/external-create-succeeded' in (kube(path)['metadata'].get('annotations') or {}),10,'async succeeded marker at cut')
            at_cut={'managed':kube(path),'inventory':inventory()};save(out/'at-cut.json',at_cut)
            assert len(at_cut['inventory'])==(1 if args.scenario=='create-committed' else 0) and not (at_cut['managed']['metadata'].get('annotations') or {}).get('crossplane.io/external-name')
            if args.scenario=='pending-ack-lost':assert not calls and 'crossplane.io/external-create-succeeded' not in (at_cut['managed']['metadata'].get('annotations') or {})
            journal('independent_cut_recorded',inventory_ids=[x['KeyId'] for x in at_cut['inventory']])
            p.kill();p.wait(timeout=10);journal('provider_killed',returncode=p.returncode);release.set();p=provider('provider-after')
            if args.scenario=='pending-ack-lost':
                journal('guard_observation_started');until=time.monotonic()+10;samples=[]
                while time.monotonic()<until:
                    obj=kube(path);inv=inventory();journal('guard_observation',managed=obj,inventory=inv)
                    assert inv==[] and not calls
                    assert not any(c.get('type')=='Ready' and c.get('status')=='True' for c in (obj.get('status',{}).get('conditions') or []))
                    samples.append({'managed':obj,'inventory':inv});time.sleep(.5)
                journal('guard_observation_finished');save(out/'guard-samples.json',samples)
                assert any('cannot determine creation result' in json.dumps(x['managed'].get('status',{})) for x in samples)
                result['guard_observed']=True;result['create_attempts_before_manual_cleanup']=0
                p.terminate()
                try:p.wait(timeout=15)
                except subprocess.TimeoutExpired:p.kill();p.wait(timeout=10)
                obj=kube(path);del obj['metadata']['annotations']['crossplane.io/external-create-pending'];kube(path,'PUT',obj)
                journal('operator_removed_pending_for_cleanup');p=provider('provider-manual-cleanup')
        first_stable=None;last_binding=None
        def terminal():
            nonlocal first_stable,last_binding
            obj=kube(path);inv=inventory();save(out/'latest.json',{'managed':obj,'inventory':inv});journal('managed_observed',managed=obj,inventory=inv)
            ann=obj['metadata'].get('annotations') or {};bound=ann.get('crossplane.io/external-name')
            ready=any(x.get('type')=='Ready' and x.get('status')=='True' for x in (obj.get('status',{}).get('conditions') or []))
            matches=[x for x in inv if x['KeyId']==bound and x['KeyState']=='Enabled' and x['Description']==desired['spec']['forProvider']['description']]
            signature=(bound,obj['metadata']['generation'])
            if ready and len(matches)==1:
                if signature!=last_binding:first_stable=time.monotonic();last_binding=signature
                if time.monotonic()-first_stable>=10:return {'managed':obj,'inventory':inv}
            else:first_stable=None;last_binding=None
            return None
        outcome=wait(terminal,120,'Ready field plus independently confirmed stable binding')
        save(out/'outcome.json',outcome)
        spec=importlib.util.spec_from_file_location('snapshot_assessor',args.assessor);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        original=None
        if args.scenario=='create-committed':original=json.loads((out/'at-cut.json').read_text())['inventory'][0]['KeyId']
        assessment=module.assess(outcome,original);save(out/'snapshot-assessment.json',assessment)
        result['observations']=assessment
        result['create_attempts']=len(calls);result['successful_create_responses']=len(responses)
        result['response_key_ids']=[x['KeyMetadata']['KeyId'] for x in responses]
        result['inventory_key_ids']=[x['KeyId'] for x in outcome['inventory']]
        if args.scenario in ('baseline','api-proxied-baseline','pending-ack-lost'):assert len(outcome['inventory'])==1 and len(calls)==len(responses)==1
        else:
            assert injected and p.poll() is None
            before=json.loads((out/'at-cut.json').read_text())
            assert before['managed']['metadata']['uid']==outcome['managed']['metadata']['uid']
            result['same_managed_uid']=True
            normalized=[]
            for body in calls:
                body=dict(body)
                if 'Tags' in body:body['Tags']=sorted(body['Tags'],key=lambda x:json.dumps(x,sort_keys=True))
                normalized.append(json.dumps(body,sort_keys=True))
            result['create_payloads_identical']=len(set(normalized))==1
            result['extra_creation_observed']=len(outcome['inventory'])>1 and original in result['inventory_key_ids'] and result['create_payloads_identical'] and set(result['response_key_ids'])==set(result['inventory_key_ids'])
        kube(path,'DELETE',{'apiVersion':'v1','kind':'DeleteOptions'})
        def deleted():
            try:kube(path)
            except urllib.error.HTTPError as e:
                if e.code==404:return True
                raise
            return False
        wait(deleted,120,'managed-resource deletion')
        for key in inventory():
            if key['KeyState']!='PendingDeletion':client.schedule_key_deletion(KeyId=key['KeyId'],PendingWindowInDays=7)
        final=inventory();save(out/'external-cleanup.json',final);assert all(x['KeyState']=='PendingDeletion' for x in final)
        save(out/'events.json',kube('/api/v1/namespaces/ack-lab/events'))
        assert not proxy_errors
        journal('observations_and_external_cleanup_complete');result['experiment_valid']=True
    except BaseException as e:
        result['failure']=type(e).__name__+': '+str(e);(out/'exception.txt').write_text(traceback.format_exc())
    finally:
        begin_cleanup(journal,teardown,release,result)
        for p in reversed(processes):
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=15)
                except subprocess.TimeoutExpired:p.kill();p.wait(timeout=10)
        if proxy:proxy.shutdown();proxy.server_close()
        if api_proxy:api_proxy.shutdown();api_proxy.server_close()
        for log in logs:log.close()
        ports={}
        for port in (2379,2380,6443,7443,8000,8002,8080,8081,9443):
            with socket.socket() as s:s.settimeout(.2);ports[str(port)]=s.connect_ex(('127.0.0.1',port))!=0
        result['cleanup']={'ports_closed':ports,'process_returncodes':[p.returncode for p in processes],'private_state_removed':False}
        shutil.rmtree(private);result['cleanup']['private_state_removed']=not private.exists()
        if not all(ports.values()):result['experiment_valid']=False
        save(out/'manifest.json',result)
    return 0 if result['experiment_valid'] else 1


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('tools','source','output','assessor'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--scenario',choices=['baseline','api-proxied-baseline','create-committed','pending-ack-lost'],required=True)
    parser.add_argument('--child',action='store_true');parser.add_argument('--parent-namespace')
    args=parser.parse_args()
    for key in ('tools','source','output','assessor'):setattr(args,key,getattr(args,key).resolve())
    if args.child:return child(args)
    source_commit=subprocess.check_output(['git','-C',str(args.source),'rev-parse','HEAD'],text=True).strip()
    if source_commit!='735590c0d4c328ab3502127c07a5e7c229769733':raise RuntimeError('unexpected provider CRD source revision')
    inputs={'provider_sha256':sha(args.tools/'provider-kms'),'harness_sha256':sha(Path(__file__)),'assessor_sha256':sha(args.assessor),'source_commit':source_commit}
    argv=['unshare','--user','--map-root-user','--net',sys.executable,str(Path(__file__).resolve()),*sys.argv[1:],'--child','--parent-namespace',os.readlink('/proc/self/ns/net')]
    env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','LC_ALL')};env['PYTHONDONTWRITEBYTECODE']='1'
    r=subprocess.run(argv,env=env)
    if args.output.exists():save(args.output/'inputs.json',inputs)
    return r.returncode


if __name__=='__main__':raise SystemExit(main())

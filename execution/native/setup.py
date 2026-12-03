#!/usr/bin/env python3
"""Reacquire checksum-pinned native components; no experimental result implied."""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

ASSETS = [
 ('crane','https://github.com/google/go-containerregistry/releases/download/v0.22.1/go-containerregistry_Linux_x86_64.tar.gz','0ab7a1d6932a213aed964ce97666c3077fe691c8606413674a8b3e0b9ec4cda0'),
 ('envtest','https://github.com/kubernetes-sigs/controller-tools/releases/download/envtest-v1.35.0/envtest-v1.35.0-linux-amd64.tar.gz','5716719def14a3fec3ed285e5e8c4280e6268854039b5073a96e8c0adafb1c02'),
 ('go','https://dl.google.com/go/go1.27.1.linux-amd64.tar.gz','63d339f0da5ab53635a56f2490a7984dfe12dfcff22ad749f63edaf590168445')]
IMAGE='xpkg.upbound.io/upbound/provider-aws-kms@sha256:082d9ef25b61f68b6cc7f3b5e15df86a28dcad1ebabd522e473065d9e9fd74a9'
BINARY_SHA='8b01195f2c3df6d132fb727941f409766aac16841682bf623459feab2bc9b940'

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tools',type=Path,required=True)
    p.add_argument('--record',type=Path,required=True)
    args=p.parse_args();tools=args.tools.resolve();record=args.record.resolve()
    tools.mkdir(parents=True,exist_ok=True);record.mkdir(exist_ok=False)
    def asset(item):
        name,url,expected=item;archive=tools/(name+'.tar.gz')
        if not archive.exists():subprocess.run(['curl','-fLsS','--connect-timeout','15','--max-time','180','-o',str(archive),url],check=True)
        assert sha(archive)==expected,'tool checksum mismatch: '+name
        dest=tools/name;dest.mkdir(exist_ok=True)
        with tarfile.open(archive) as t:
            for member in t:
                target=dest/member.name
                if target.is_file() and member.isfile():
                    with t.extractfile(member) as f:expected_member=hashlib.file_digest(f,'sha256').hexdigest()
                    assert sha(target)==expected_member,'existing extracted file differs: '+str(target)
                else:t.extract(member,dest,filter='data')
        return {'name':name,'url':url,'sha256':expected}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        assets=list(ex.map(asset,ASSETS))
    crane=tools/'crane/crane';provider=tools/'provider-kms'
    manifest=subprocess.check_output([str(crane),'manifest',IMAGE],timeout=60)
    assert hashlib.sha256(manifest).hexdigest()==IMAGE.rsplit(':',1)[1]
    (record/'oci-manifest.json').write_bytes(manifest)
    if not provider.exists():
        with (record/'export.stderr').open('wb') as errors:
            process=subprocess.Popen([str(crane),'export',IMAGE,'-'],stdout=subprocess.PIPE,stderr=errors)
            try:
                with tarfile.open(fileobj=process.stdout,mode='r|*') as archive:
                    for member in archive:
                        if member.name.lstrip('/')=='usr/local/bin/provider':
                            with archive.extractfile(member) as src,provider.open('wb') as dest:shutil.copyfileobj(src,dest)
                assert process.wait(timeout=60)==0,'OCI export failed'
            finally:
                process.stdout.close()
                if process.poll() is None:process.kill();process.wait()
    assert sha(provider)==BINARY_SHA,'released executable checksum mismatch'
    provider.chmod(0o755)
    buildinfo=subprocess.check_output([str(tools/'go/go/bin/go'),'version','-m',str(provider)])
    (record/'provider-buildinfo.txt').write_bytes(buildinfo)
    venv=tools/'moto-venv'
    if not venv.exists():subprocess.run([sys.executable,'-m','venv',str(venv)],check=True)
    with (record/'install.log').open('wb') as log:
        subprocess.run([str(venv/'bin/pip'),'install','moto[server]==5.2.6','--report',str(record/'install-lock.json')],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=240)
    versions={}
    for name,argv in [('apiserver',[str(tools/'envtest/controller-tools/envtest/kube-apiserver'),'--version']),('etcd',[str(tools/'envtest/controller-tools/envtest/etcd'),'--version']),('moto',[str(venv/'bin/python'),'-c','import moto;print(moto.__version__)'])]:
        versions[name]=subprocess.check_output(argv,text=True).strip()
    data={'assets':assets,'image':IMAGE,'provider_sha256':BINARY_SHA,'versions':versions,'scope':'component identity and setup only; no provider experiment'}
    (record/'setup.json').write_text(json.dumps(data,indent=2)+'\n');print(json.dumps(data,indent=2))

if __name__=='__main__':main()

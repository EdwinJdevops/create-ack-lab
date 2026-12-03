#!/usr/bin/env python3
"""Build the exact clean provider base and preserve the real compiler result."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True);p.add_argument('--tools',type=Path,required=True);p.add_argument('--record',type=Path,required=True)
    args=p.parse_args();source=args.source.resolve();tools=args.tools.resolve();record=args.record.resolve();record.mkdir(exist_ok=False)
    revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=source,text=True).strip()
    assert revision=='735590c0d4c328ab3502127c07a5e7c229769733'
    assert not subprocess.check_output(['git','status','--porcelain'],cwd=source),'source is not clean'
    settings={'GOTOOLCHAIN':'local','GOMAXPROCS':'2','GOMEMLIMIT':'2GiB','GOGC':'50','GOPROXY':'https://proxy.golang.org','GOSUMDB':'sum.golang.org','GOFLAGS':'-mod=readonly -p=2'}
    for variable,name in [('GOMODCACHE','gomod'),('GOCACHE','gocache'),('GOTMPDIR','gotmp')]:
        path=tools/name;path.mkdir(exist_ok=True);settings[variable]=str(path)
    env=os.environ.copy();env.update(settings)
    argv=[str(tools/'go/go/bin/go'),'build','-x','-o',str(tools/'provider-base-dynamodb'),'./cmd/provider/dynamodb']
    result={'revision':revision,'argv':argv,'cwd':str(source),'settings':settings,'start':datetime.datetime.now(datetime.timezone.utc).isoformat(),'go_mod_sha256':hashlib.sha256((source/'go.mod').read_bytes()).hexdigest(),'go_sum_sha256':hashlib.sha256((source/'go.sum').read_bytes()).hexdigest()}
    (record/'started.json').write_text(json.dumps(result,indent=2)+'\n')
    with (record/'compiler.stdout').open('wb') as stdout,(record/'compiler.stderr').open('wb') as stderr:
        process=subprocess.run(argv,cwd=source,env=env,stdout=stdout,stderr=stderr)
    result.update(exit_code=process.returncode,end=datetime.datetime.now(datetime.timezone.utc).isoformat())
    if process.returncode==0:
        binary=tools/'provider-base-dynamodb'
        with binary.open('rb') as f:result['binary_sha256']=hashlib.file_digest(f,'sha256').hexdigest()
        (record/'buildinfo.txt').write_bytes(subprocess.check_output([str(tools/'go/go/bin/go'),'version','-m',str(binary)]))
    (record/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
    return process.returncode


if __name__=='__main__':raise SystemExit(main())

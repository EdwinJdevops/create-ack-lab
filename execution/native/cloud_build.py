#!/usr/bin/env python3
"""Run the recorded source build on one temporary host and preserve it in S3.

Uses the host's scoped instance role. No static cloud credentials are accepted.
S3 versions retain checkpoints; a successful upload is not build verification.
"""
import argparse
import datetime
import gzip
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import signal
import subprocess
import sys


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bucket',required=True)
    parser.add_argument('--region',default='us-east-1')
    parser.add_argument('--run',required=True)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--tools',type=Path,required=True)
    parser.add_argument('--revision',required=True)
    parser.add_argument('--target',default='./cmd/provider/dynamodb')
    parser.add_argument('--diff-sha256')
    args=parser.parse_args()
    if os.geteuid()==0:
        raise RuntimeError('run build as the dedicated non-root experiment user')
    if any(os.environ.get(k) for k in ('AWS_ACCESS_KEY_ID','AWS_SECRET_ACCESS_KEY','AWS_SESSION_TOKEN')):
        raise RuntimeError('static credential environment is not accepted')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', args.run):
        parser.error('run must be one path component')
    import boto3
    from botocore.config import Config
    client=boto3.client('s3',region_name=args.region,config=Config(connect_timeout=10,read_timeout=120,retries={'total_max_attempts':3}))
    repo=Path(__file__).resolve().parents[2]
    out=repo/'runs'/args.run
    out.parent.mkdir(exist_ok=True)
    binary=args.tools.resolve()/('provider-'+args.run)
    archive=out.parent/(out.name+'.zip')
    journal=repo/'runs'/(args.run+'-cloud.jsonl')
    def upload(path,key):
        with path.open('rb') as stream:
            sha=hashlib.file_digest(stream,'sha256').hexdigest();stream.seek(0)
            response=client.put_object(Bucket=args.bucket,Key=key,Body=stream,ContentLength=os.fstat(stream.fileno()).st_size,Metadata={'sha256':sha})
        row={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'key':key,'sha256':sha,'version_id':response.get('VersionId'),'etag':response.get('ETag')}
        with journal.open('a') as stream:stream.write(json.dumps(row)+'\n')
        print(json.dumps(row),flush=True)
    build=[sys.executable,str(repo/'execution/native/build_staged.py'),'--source',str(args.source.resolve()),'--tools',str(args.tools.resolve()),'--record',str(out/'build'),'--revision',args.revision,'--target',args.target,'--output',str(binary)]
    if args.diff_sha256:build+=['--diff-sha256',args.diff_sha256]
    argv=[sys.executable,str(repo/'execution/native/run_recorded.py'),'--local-only','--output',str(out),'--cwd',str(repo),'--input',str(repo/'execution/native/build_staged.py'),'--input',str(Path(__file__).resolve()),'--timeout','7200','--checkpoint-every','180','--min-free-gib','4','--',*build]
    def interrupted(signum, frame):
        raise InterruptedError('received '+signal.Signals(signum).name)
    signal.signal(signal.SIGTERM, interrupted)
    process=subprocess.Popen(argv,cwd=repo)
    last=None
    try:
        while process.poll() is None:
            try:process.wait(timeout=60)
            except subprocess.TimeoutExpired:pass
            if archive.exists():
                stamp=archive.stat().st_mtime_ns
                if stamp!=last:
                    upload(archive,'runs/'+args.run+'.zip');last=stamp
        if archive.exists():upload(archive,'runs/'+args.run+'.zip')
        if process.returncode:
            return process.returncode
        result=json.loads((out/'build/result.json').read_text())
        if result.get('status')!='build completed; behavior not tested' or digest(binary)!=result.get('binary_sha256'):
            raise RuntimeError('build result and binary disagree')
        compressed=binary.parent/(binary.name+'.gz')
        with binary.open('rb') as source,gzip.open(compressed,'wb',compresslevel=1) as target:
            shutil.copyfileobj(source,target,1024*1024)
        with gzip.open(compressed,'rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=result['binary_sha256']:
                raise RuntimeError('compressed executable verification failed')
        upload(compressed,'artifacts/'+args.run+'.gz')
        upload(journal,'runs/'+args.run+'-cloud.jsonl')
        return 0
    finally:
        if process.poll() is None:
            process.terminate()
            try:process.wait(timeout=15)
            except subprocess.TimeoutExpired:process.kill();process.wait(timeout=10)


if __name__=='__main__':
    raise SystemExit(main())

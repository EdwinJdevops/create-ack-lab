#!/usr/bin/env python3
"""Run the exact upstream classifier's tests and assigned-ID exclusions.

This isolates a pure helper. It is not generated-controller or runtime evidence.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--tools',type=Path,required=True)
    parser.add_argument('--record',type=Path,required=True)
    args=parser.parse_args();args.record.mkdir(parents=True,exist_ok=False)
    revision='31dd204828a849ca23012bb0e3a0c7885a7e6ebf'
    files={}
    for name in ('deterministic.go','deterministic_test.go'):
        data=subprocess.check_output(['git','show',revision+':internal/clients/'+name],cwd=args.source)
        (args.record/name).write_bytes(data);files[name]=hashlib.sha256(data).hexdigest()
    (args.record/'assigned_id_test.go').write_text('''package clients
import "testing"
func TestLabAssignedIdentityExclusions(t *testing.T) {
    for _, name := range []string{"aws_kms_key", "aws_instance", "aws_vpc", "unknown_resource"} {
        if IsDeterministicExternalName(name) { t.Errorf("assigned or unknown identity incorrectly classified: %s", name) }
    }
}
''')
    env={**os.environ,'GOTOOLCHAIN':'local','GOMAXPROCS':'2','GOMEMLIMIT':'2GiB','GO111MODULE':'off','GOFLAGS':'-p=1','GOCACHE':str(args.tools.resolve()/'gocache')}
    argv=[str(args.tools.resolve()/'go/go/bin/go'),'test','-v','-count=1','deterministic.go','deterministic_test.go','assigned_id_test.go']
    with (args.record/'tests.stdout').open('wb') as stdout,(args.record/'tests.stderr').open('wb') as stderr:
        result=subprocess.run(argv,cwd=args.record,env=env,stdout=stdout,stderr=stderr)
    (args.record/'result.json').write_text(json.dumps({'scope':__doc__,'upstream_revision':revision,'upstream_files_sha256':files,'argv':argv,'exit_code':result.returncode},indent=2)+'\n')
    return result.returncode


if __name__=='__main__':raise SystemExit(main())

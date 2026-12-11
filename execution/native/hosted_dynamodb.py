#!/usr/bin/env python3
"""Run the pinned release-source DynamoDB cohort after verified cache readback.

Runtime traffic is isolated by dynamodb_experiment.py. This does not deploy
Crossplane core, test live AWS, or compare the proposed upstream patch.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import zipfile

from setup import ASSETS, sha


BUNDLE_SHA = '4537569b2ab46c3aa7920ce7895fb3d4558e8b3d99e3579b3cc6c6d38253de9a'
BINARY_SHA = '518f46c6b38a46218de33a43ec4de13cc203609c5911f0b6d99721efb29733f2'
REVISION = '735590c0d4c328ab3502127c07a5e7c229769733'


def run(argv, **kwargs):
    subprocess.run([str(x) for x in argv], check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tools', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--container-image', help='Immutable local Docker image ID for network-none execution')
    args = parser.parse_args()
    tools, source, output = args.tools.resolve(), args.source.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    tools.mkdir(parents=True, exist_ok=False)
    # Probe isolation before acquiring or running the provider. No host policy changes.
    if args.container_image:
        with (output/'container-inspect.json').open('wb') as record:
            run(['docker', 'image', 'inspect', args.container_image], stdout=record, timeout=10)
        with (output/'container-packages.txt').open('wb') as record:
            run(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL',args.container_image,'dpkg-query','-W'],stdout=record,timeout=30)
    else:
        run(['unshare', '--user', '--map-root-user', '--net', 'true'], timeout=10)
    if sha(args.bundle) != BUNDLE_SHA:
        raise RuntimeError('Cached bundle differs from accepted build')
    provider = tools/'provider-dynamodb'
    with zipfile.ZipFile(args.bundle) as bundle:
        if bundle.testzip() is not None:
            raise RuntimeError('Cached bundle CRC mismatch')
        for name, expected in json.loads(bundle.read('SHA256SUMS.json')).items():
            with bundle.open(name) as member:
                if hashlib.file_digest(member, 'sha256').hexdigest() != expected:
                    raise RuntimeError('Cached member checksum mismatch: '+name)
        build = json.loads(bundle.read('build/result.json'))
        if build['status'] != 'build completed; behavior not tested' or build['binary_sha256'] != BINARY_SHA or build['source_revision'] != REVISION:
            raise RuntimeError('Cached build identity mismatch')
        (output/'matched-build.json').write_text(json.dumps(build, indent=2)+'\n')
        with bundle.open('build/provider.gz') as packed, gzip.GzipFile(fileobj=packed) as src, provider.open('xb') as dst:
            shutil.copyfileobj(src, dst)
    if sha(provider) != BINARY_SHA:
        raise RuntimeError('Cached executable checksum mismatch')
    provider.chmod(0o755)
    head = subprocess.check_output(['git', '-C', source, 'rev-parse', 'HEAD'], text=True).strip()
    status = subprocess.check_output(['git', '-C', source, 'status', '--porcelain'], text=True)
    if head != REVISION or status:
        raise RuntimeError('Source must be the clean matching release revision')
    for name, key in (('go.mod', 'go_mod_sha256'), ('go.sum', 'go_sum_sha256')):
        if sha(source/name) != build[key]:
            raise RuntimeError('Source dependency identity differs: '+name)
    _, url, expected = next(x for x in ASSETS if x[0] == 'envtest')
    archive = tools/'envtest.tar.gz'
    run(['curl', '-fLsS', '--connect-timeout', '15', '--max-time', '180', '-o', archive, url], timeout=190)
    if sha(archive) != expected:
        raise RuntimeError('API server asset checksum mismatch')
    (tools/'envtest').mkdir()
    with tarfile.open(archive) as bundle:
        bundle.extractall(tools/'envtest', filter='data')
    run([sys.executable, '-m', 'venv', tools/'moto-venv'], timeout=60)
    with (output/'install.log').open('wb') as log:
        run([tools/'moto-venv/bin/pip', 'install', '--require-hashes', '-r', 'execution/native/requirements-moto.lock', '--report', output/'install-report.json'], stdout=log, stderr=subprocess.STDOUT, timeout=300)
    results = []
    scenarios = ['baseline', 'api-proxied-baseline', 'pending-ack-lost',
                 'create-not-committed', 'create-committed', 'stale-observation',
                 'conflicting-intent']
    for scenario in scenarios:
        case = output/scenario
        run([sys.executable, 'execution/native/run_recorded.py', '--local-only',
             '--output', case, '--cwd', '.', '--input', 'execution/native/dynamodb_experiment.py',
             '--input', 'execution/native/assess_snapshot.py', '--input', 'execution/native/verify_dynamodb.py',
             '--timeout', '600', '--min-free-gib', '2', '--', tools/'moto-venv/bin/python',
             'execution/native/dynamodb_experiment.py', '--tools', tools, '--source', source,
             '--provider', provider, '--output', case/'experiment', '--assessor',
             'execution/native/assess_snapshot.py', '--scenario', scenario,
             *(['--container-image',args.container_image] if args.container_image else [])], timeout=650)
        prerequisite = output/('api-proxied-baseline' if scenario == 'pending-ack-lost' else 'baseline')/'experiment'
        verification = output/(scenario+'-verification.json')
        run([sys.executable, 'execution/native/verify_dynamodb.py', case/'experiment',
             '--baseline', prerequisite, '--build', output/'matched-build.json', '--output', verification], timeout=30)
        results.append(json.loads(verification.read_text()))
        (output/'accepted-cases.json').write_text(json.dumps(results, indent=2)+'\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

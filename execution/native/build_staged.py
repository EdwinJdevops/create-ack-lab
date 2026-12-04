#!/usr/bin/env python3
"""Build pinned real provider source with bounded dependency-cache warming.

Run through run_recorded.py for a deadline and continuous disk-reserve checks.
Every stage uses the same module graph and compiler settings as the final build.
Cache warming changes execution order, not provider source or dependencies.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--tools', type=Path, required=True)
    parser.add_argument('--record', type=Path, required=True)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--target', default='./cmd/provider/dynamodb')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--diff-sha256')
    args = parser.parse_args()
    if args.batch_size <= 0:
        parser.error('batch size must be positive')
    source, tools, record = args.source.resolve(), args.tools.resolve(), args.record.resolve()
    record.mkdir(exist_ok=False, parents=True)
    output = args.output.resolve()
    if output.exists():
        raise RuntimeError('refusing to overwrite a previous binary')
    output.parent.mkdir(parents=True, exist_ok=True)
    git = lambda *argv: subprocess.check_output(['git', *argv], cwd=source)
    revision = git('rev-parse', 'HEAD').decode().strip()
    diff = git('diff', 'HEAD', '--binary')
    status = git('status', '--porcelain').decode()
    if revision != args.revision or any(line.startswith('??') for line in status.splitlines()):
        raise RuntimeError('source revision mismatch or untracked source files')
    if args.diff_sha256:
        if hashlib.sha256(diff).hexdigest() != args.diff_sha256:
            raise RuntimeError('source diff does not match declared patch')
    elif status:
        raise RuntimeError('baseline source is not clean')
    (record/'source.diff').write_bytes(diff)
    settings = {'GOTOOLCHAIN': 'local', 'GOMAXPROCS': '2', 'GOMEMLIMIT': '2GiB',
                'GOGC': '50', 'GOFLAGS': '-mod=readonly -p=1',
                'GOPROXY': 'https://proxy.golang.org', 'GOSUMDB': 'sum.golang.org'}
    for variable, name in [('GOMODCACHE', 'gomod'), ('GOCACHE', 'gocache'), ('GOTMPDIR', 'gotmp')]:
        path = tools/name
        path.mkdir(exist_ok=True)
        settings[variable] = str(path)
    env = {**os.environ, **settings}
    go = str(tools/'go/go/bin/go')
    state = {'started': datetime.datetime.now(datetime.timezone.utc).isoformat(),
             'source_revision': revision, 'source_status': status,
             'source_diff_sha256': hashlib.sha256(diff).hexdigest(),
             'go_mod_sha256': sha(source/'go.mod'), 'go_sum_sha256': sha(source/'go.sum'),
             'settings': settings, 'target': args.target, 'batch_size': args.batch_size,
             'status': 'prepared; no build success claim', 'stages': []}

    def save():
        temporary = record/'result.tmp'
        temporary.write_text(json.dumps(state, indent=2)+'\n')
        temporary.replace(record/'result.json')

    def run(label, argv):
        if shutil.disk_usage(record).free < 2*1024**3:
            raise RuntimeError('build disk reserve below 2 GiB')
        stage = {'label': label, 'argv': argv,
                 'started': datetime.datetime.now(datetime.timezone.utc).isoformat()}
        state['stages'].append(stage)
        save()
        print(json.dumps({'stage': label, 'status': 'starting', 'free_bytes': shutil.disk_usage(record).free}), flush=True)
        with (record/(label+'.stdout')).open('wb') as stdout, (record/(label+'.stderr')).open('wb') as stderr:
            result = subprocess.run(argv, cwd=source, env=env, stdout=stdout, stderr=stderr)
        stage.update(exit_code=result.returncode, finished=datetime.datetime.now(datetime.timezone.utc).isoformat())
        save()
        if result.returncode:
            raise RuntimeError(f'{label} failed with exit status {result.returncode}')

    def interrupted(signum, frame):
        raise InterruptedError('received '+signal.Signals(signum).name)

    signal.signal(signal.SIGTERM, interrupted)
    save()
    try:
        run('toolchain', [go, 'version'])
        run('environment', [go, 'env', '-json'])
        run('dependencies', [go, 'list', '-deps', '-f', '{{if not .Standard}}{{if ne .Name "main"}}{{.ImportPath}}{{end}}{{end}}', args.target])
        packages = list(dict.fromkeys((record/'dependencies.stdout').read_text().split()))
        state['dependency_package_count'] = len(packages)
        for offset in range(0, len(packages), args.batch_size):
            run(f'warm-{offset//args.batch_size:04d}', [go, 'build', *packages[offset:offset+args.batch_size]])
        run('provider', [go, 'build', '-o', str(output), args.target])
        run('buildinfo', [go, 'version', '-m', str(output)])
        if git('diff', 'HEAD', '--binary') != diff or git('status', '--porcelain').decode() != status:
            raise RuntimeError('source changed while building')
        if sha(source/'go.mod') != state['go_mod_sha256'] or sha(source/'go.sum') != state['go_sum_sha256']:
            raise RuntimeError('dependency manifest changed while building')
        state.update(status='build completed; behavior not tested', binary_sha256=sha(output), binary_bytes=output.stat().st_size)
    except BaseException as error:
        state.update(status='failed or interrupted; no build success claim', error=str(error))
        raise
    finally:
        state['finished'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        save()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

#!/usr/bin/env python3
"""Run one bounded command with durable checkpoints before and after execution.

Use --local-only outside ChatGPT Work and copy completed bundles to durable
storage yourself. In Work, use the current trusted upload helper.
Only standalone experiment harness files belong in --input. Keep externally
synced Git source in Git; record its identity in the experimental command.
No shell is used. A failed checkpoint stops further execution.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import signal
import shutil
import subprocess
import sys
import time
import zipfile


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def write_json(path, value):
    temporary = path.with_suffix('.tmp')
    with temporary.open('w') as f:
        json.dump(value, f, indent=2)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())
    temporary.replace(path)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def archive_snapshot(out, archive):
    """Validate a staged snapshot before replacing the last valid archive."""
    staging = archive.with_suffix(archive.suffix+'.pending')
    try:
        checksums = {}
        with zipfile.ZipFile(staging, 'w', zipfile.ZIP_DEFLATED) as z:
            for f in sorted(out.rglob('*')):
                if f.is_file() and f.name != 'checkpoint-receipt.json':
                    relative = str(f.relative_to(out))
                    sha = hashlib.sha256()
                    with f.open('rb') as source, z.open(relative, 'w') as target:
                        while chunk := source.read(1024*1024):
                            sha.update(chunk)
                            target.write(chunk)
                    checksums[relative] = sha.hexdigest()
            z.writestr('SHA256SUMS.json', json.dumps(checksums, indent=2)+'\n')
        with zipfile.ZipFile(staging) as z:
            if z.testzip() is not None:
                raise RuntimeError('archive integrity check failed')
            for name, sha in checksums.items():
                with z.open(name) as source:
                    if hashlib.file_digest(source, 'sha256').hexdigest() != sha:
                        raise RuntimeError('archive content checksum failed')
        with staging.open('rb') as f:
            os.fsync(f.fileno())
        staging.replace(archive)
    finally:
        staging.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--cwd', type=Path, required=True)
    p.add_argument('--uploader', type=Path)
    p.add_argument('--local-only', action='store_true')
    p.add_argument('--input', action='append', type=Path, default=[])
    p.add_argument('--timeout', type=float, required=True)
    p.add_argument('--checkpoint-every', type=float, default=300)
    p.add_argument('--min-free-gib', type=float, default=0)
    p.add_argument('command', nargs=argparse.REMAINDER)
    args = p.parse_args()
    def interrupted(signum, frame):
        raise InterruptedError('received '+signal.Signals(signum).name)
    signal.signal(signal.SIGTERM, interrupted)
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not command or args.timeout <= 0 or args.checkpoint_every <= 0 or args.min_free_gib < 0:
        p.error('supply a command and positive timeout/checkpoint interval')
    if args.local_only == bool(args.uploader):
        p.error('choose exactly one of --local-only or --uploader')
    out, cwd = args.output.resolve(), args.cwd.resolve()
    helper = args.uploader.resolve() if args.uploader else None
    if (helper and not helper.is_file()) or not cwd.is_dir():
        p.error('uploader or working directory is unavailable')
    out.mkdir(parents=True, exist_ok=False)
    inputs = list(dict.fromkeys([Path(__file__).resolve(), *[x.resolve() for x in args.input]]))
    harness = out/'harness'
    harness.mkdir()
    inputs_record = []
    for i, original in enumerate(inputs):
        target = harness/(str(i)+'-'+original.name)
        target.write_bytes(original.read_bytes())
        target.chmod(0o444)
        inputs_record.append({'original': str(original), 'snapshot': str(target.relative_to(out)), 'sha256': digest(target)})
    state = {'started': now(), 'command': command, 'cwd': str(cwd),
             'timeout_seconds': args.timeout, 'inputs': inputs_record,
             'minimum_free_gib': args.min_free_gib,
             'status': 'prepared; command not started', 'exit_code': None,
             'retention': 'local-only; caller must preserve the bundle' if args.local_only else 'authenticated checkpoint saves'}
    archive = out.parent/(out.name+'.zip')
    receipt = None
    checkpoint_unconfirmed = False
    def checkpoint():
        nonlocal receipt, checkpoint_unconfirmed
        checkpoint_unconfirmed = True
        write_json(out/'run.json', state)
        archive_snapshot(out, archive)
        if args.local_only:
            receipt = {'status': 'saved_locally', 'archive_sha256': digest(archive),
                       'archive': str(archive), 'saved_at': now(), 'run_status': state['status']}
            write_json(out/'checkpoint-receipt.json', receipt)
            checkpoint_unconfirmed = False
            print(json.dumps(receipt), flush=True)
            return
        upload = {'local_path': str(archive), 'purpose': 'create_library_file', 'library_artifact_type': 'other'}
        if receipt:
            upload = {'local_path': str(archive), 'purpose': 'replace_library_file',
                      'library_file_id': receipt['library_file_id'],
                      'expected_current_version': receipt['current_version_number'],
                      'version_reason': state['status']}
        saved = subprocess.run([sys.executable, str(helper)], input=json.dumps({'uploads': [upload]}),
                               text=True, capture_output=True, timeout=180)
        if saved.returncode:
            raise RuntimeError('checkpoint save failed; command must not advance')
        result = json.loads(saved.stdout)
        rows = result.get('results', [])
        if len(rows) != 1:
            raise RuntimeError('checkpoint save receipt is ambiguous')
        row = rows[0]
        if row.get('status') != 'succeeded' or not row.get('local_metadata_applied'):
            raise RuntimeError('checkpoint save is not confirmed')
        version = row.get('current_version_number')
        if type(version) is not int or not row.get('library_file_id'):
            raise RuntimeError('checkpoint identity/version is missing')
        receipt = {key: row[key] for key in ('library_file_id', 'current_version_number', 'status', 'local_metadata_applied')}
        receipt.update(archive_sha256=digest(archive), archive=str(archive), saved_at=now(), run_status=state['status'])
        write_json(out/'checkpoint-receipt.json', receipt)
        checkpoint_unconfirmed = False
        print(json.dumps(receipt), flush=True)
    checkpoint()  # A failed initial save prevents command execution.
    process = None
    def stop():
        if process and process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=10)
    try:
        if args.min_free_gib and shutil.disk_usage(out).free < args.min_free_gib*1024**3:
            state.update(status='not started: disk reserve below threshold',failure='minimum free disk reserve unavailable')
            return 1
        with (out/'stdout.log').open('wb') as stdout, (out/'stderr.log').open('wb') as stderr:
            process = subprocess.Popen(command, cwd=cwd, stdout=stdout, stderr=stderr, start_new_session=True)
            start = time.monotonic()
            state.update(status='running; no completion claim', command_started=now())
            next_checkpoint=start+args.checkpoint_every
            while process.poll() is None:
                remaining = args.timeout-(time.monotonic()-start)
                if remaining <= 0:
                    state['failure'] = 'declared command deadline exceeded'
                    stop()
                    break
                if args.min_free_gib and shutil.disk_usage(out).free < args.min_free_gib*1024**3:
                    state['failure']='minimum free disk reserve reached'
                    stop()
                    break
                try:
                    process.wait(timeout=min(remaining,1,max(.01,next_checkpoint-time.monotonic())))
                except subprocess.TimeoutExpired:
                    if process.poll() is None and time.monotonic()>=next_checkpoint:
                        checkpoint()
                        next_checkpoint=time.monotonic()+args.checkpoint_every
        state['exit_code'] = process.returncode
        state['status'] = 'command completed' if process.returncode == 0 and not state.get('failure') else 'command failed or timed out'
    except BaseException as e:
        stop()
        state.update(status='interrupted or checkpoint failed; no completion claim', failure=type(e).__name__)
        raise
    finally:
        state['finished'] = now()
        state['inputs_unchanged'] = all(digest(Path(x['original'])) == x['sha256'] for x in inputs_record)
        if not state['inputs_unchanged']:
            state['status'] = 'invalid: input source changed during execution'
        if not checkpoint_unconfirmed:
            checkpoint()
        else:
            write_json(out/'run.json', state)
            print('Checkpoint outcome unconfirmed; stopped without retrying the write.', file=sys.stderr)
    return 0 if state['exit_code'] == 0 and state['inputs_unchanged'] and not state.get('failure') else 1


if __name__ == '__main__':
    raise SystemExit(main())

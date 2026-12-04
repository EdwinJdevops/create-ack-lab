"""Synthetic unit controls for recorder failure paths, not real upload outages."""
import contextlib
import errno
import io
import json
import os
from pathlib import Path
import subprocess
import signal
import sys
import tempfile
import time
import unittest
from unittest import mock
import zipfile

import run_recorded


class RecorderGateTests(unittest.TestCase):
    def test_terminating_recorder_stops_its_separate_child_group(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);marker=root/'child-pid'
            child_code='import os,pathlib,time;pathlib.Path('+repr(str(marker))+').write_text(str(os.getpid()));time.sleep(60)'
            argv=[sys.executable,str(Path(__file__).with_name('run_recorded.py')),
                  '--local-only','--output',str(root/'run'),'--cwd',str(root),'--timeout','30',
                  '--',sys.executable,'-c',child_code]
            child_pid=None
            with (root/'process.log').open('wb') as log:
                process=subprocess.Popen(argv,stdout=log,stderr=log)
                try:
                    deadline=time.monotonic()+10
                    while not marker.exists() and process.poll() is None and time.monotonic()<deadline:
                        time.sleep(.05)
                    self.assertTrue(marker.exists(),'synthetic child did not start')
                    child_pid=int(marker.read_text())
                    process.terminate()
                    self.assertNotEqual(process.wait(timeout=10),0)
                    state=json.loads((root/'run/run.json').read_text())
                    self.assertEqual(state['status'],'interrupted or checkpoint failed; no completion claim')
                    with self.assertRaises(ProcessLookupError):os.kill(child_pid,0)
                finally:
                    if process.poll() is None:process.kill();process.wait(timeout=10)
                    if child_pid:
                        try:os.killpg(child_pid,signal.SIGKILL)
                        except ProcessLookupError:pass

    def test_failed_archive_write_preserves_previous_checkpoint(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            out = root/'run'
            out.mkdir()
            payload = out/'stdout.log'
            payload.write_text('previous checkpoint\n')
            archive = root/'run.zip'
            run_recorded.archive_snapshot(out, archive)
            previous = archive.read_bytes()
            payload.write_text('new output\n')
            original = zipfile.ZipFile.writestr

            def fail_after_partial_write(z, name, data, *args, **kwargs):
                original(z, name, data, *args, **kwargs)
                raise OSError(errno.ENOSPC, 'synthetic disk exhaustion')

            with mock.patch.object(zipfile.ZipFile, 'writestr', fail_after_partial_write):
                with self.assertRaises(OSError) as failure:
                    run_recorded.archive_snapshot(out, archive)
            self.assertEqual(failure.exception.errno, errno.ENOSPC)
            self.assertEqual(archive.read_bytes(), previous)
            self.assertFalse(root.joinpath('run.zip.pending').exists())
            with zipfile.ZipFile(archive) as z:
                self.assertIsNone(z.testzip())
                self.assertEqual(z.read('stdout.log'), b'previous checkpoint\n')

    def arguments(self, root):
        return ['run_recorded.py', '--output', str(root/'run'), '--cwd', str(root),
                '--uploader', str(Path(__file__)), '--timeout', '30',
                '--checkpoint-every', '.01', '--', sys.executable, '-c', 'pass']

    def test_initial_checkpoint_failure_prevents_command(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with mock.patch.object(sys, 'argv', self.arguments(root)), \
                 mock.patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, '', 'synthetic upload failure')) as upload, \
                 mock.patch.object(subprocess, 'Popen') as command:
                with self.assertRaisesRegex(RuntimeError, 'checkpoint save failed'):
                    run_recorded.main()
                command.assert_not_called()
                self.assertEqual(upload.call_count, 1)

    def test_uncertain_periodic_checkpoint_stops_command_without_retry(self):
        # This receipt is explicitly a unit stub; no Library operation occurs.
        first = {'results': [{'status': 'succeeded', 'local_metadata_applied': True,
                            'library_file_id': 'unit-test-only', 'current_version_number': 0}]}
        responses = [subprocess.CompletedProcess([], 0, json.dumps(first), ''),
                     subprocess.CompletedProcess([], 1, '', 'synthetic uncertain write')]
        process = mock.Mock()
        process.pid = 12345
        process.poll.return_value = None
        process.wait.side_effect = [subprocess.TimeoutExpired('unit-test-command', .01), 0]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with mock.patch.object(sys, 'argv', self.arguments(root)), \
                 mock.patch.object(subprocess, 'run', side_effect=responses) as upload, \
                 mock.patch.object(subprocess, 'Popen', return_value=process), \
                 mock.patch.object(run_recorded.os, 'killpg') as stop, \
                 mock.patch.object(run_recorded.time, 'monotonic', side_effect=[0,0,0,1]), \
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, 'checkpoint save failed'):
                    run_recorded.main()
                self.assertEqual(upload.call_count, 2, 'uncertain checkpoint must not be retried')
                stop.assert_called_once()
            state = json.loads((root/'run/run.json').read_text())
            self.assertEqual(state['status'], 'interrupted or checkpoint failed; no completion claim')
            self.assertIsNone(state['exit_code'])

    def test_low_disk_reserve_prevents_command_launch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);argv=self.arguments(root)
            index=argv.index('--uploader');del argv[index:index+2]
            argv[1:1]=['--local-only','--min-free-gib','1']
            with mock.patch.object(sys,'argv',argv), \
                 mock.patch.object(run_recorded.shutil,'disk_usage',return_value=mock.Mock(free=0)), \
                 mock.patch.object(subprocess,'Popen') as command, \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(run_recorded.main(),1)
                command.assert_not_called()
            state=json.loads((root/'run/run.json').read_text())
            self.assertEqual(state['status'],'not started: disk reserve below threshold')
            self.assertIn('disk reserve',state['failure'])


if __name__ == '__main__':
    unittest.main(verbosity=2)

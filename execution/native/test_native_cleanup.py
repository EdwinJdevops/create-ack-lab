"""Synthetic recording-failure controls; these are not provider run results."""
import errno
import threading
import unittest

from kms_experiment import begin_cleanup


class CleanupRecordingTests(unittest.TestCase):
    def test_disk_full_does_not_prevent_cleanup_from_starting(self):
        teardown,release=threading.Event(),threading.Event()
        result={'experiment_valid':True}
        def full_disk(*args,**kwargs):
            raise OSError(errno.ENOSPC,'No space left on device')
        begin_cleanup(full_disk,teardown,release,result)
        self.assertTrue(teardown.is_set())
        self.assertTrue(release.is_set())
        self.assertFalse(result['experiment_valid'])
        self.assertIn('No space left on device',result['recording_failure'])

    def test_successful_recording_preserves_run_validity(self):
        teardown,release=threading.Event(),threading.Event()
        result={'experiment_valid':True};events=[]
        begin_cleanup(events.append,teardown,release,result)
        self.assertEqual(events,['teardown_started'])
        self.assertTrue(teardown.is_set() and release.is_set())
        self.assertTrue(result['experiment_valid'])


if __name__=='__main__':unittest.main(verbosity=2)

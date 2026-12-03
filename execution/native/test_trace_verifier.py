"""Check retained traces and explicitly corrupted copies, not new provider runs."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from verify_trace import verify


EVIDENCE=Path(__file__).resolve().parents[2]/'evidence/native-kms-20261203'


class TraceVerifierControls(unittest.TestCase):
    def test_retained_committed_and_pending_traces_are_accepted(self):
        for case,baseline in [('20261203-kms-create-committed-01','20261203-kms-baseline-01'),('20261203-kms-pending-ack-lost-01','20261203-kms-proxied-baseline-01')]:
            with self.subTest(case=case):
                self.assertTrue(verify(EVIDENCE/case/'experiment',EVIDENCE/baseline/'experiment')['trace_valid'])

    def test_duplicate_inventory_rows_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'case';shutil.copytree(EVIDENCE/'20261203-kms-create-committed-01',target)
            path=target/'experiment/outcome.json';data=json.loads(path.read_text())
            data['inventory'].append(data['inventory'][0]);path.write_text(json.dumps(data))
            with self.assertRaisesRegex(AssertionError,'duplicate rows'):
                verify(target/'experiment',EVIDENCE/'20261203-kms-baseline-01/experiment')

    def test_missing_journal_event_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'case';shutil.copytree(EVIDENCE/'20261203-kms-create-committed-01',target)
            path=target/'experiment/journal.jsonl';lines=path.read_text().splitlines();del lines[4]
            path.write_text('\n'.join(lines)+'\n')
            with self.assertRaisesRegex(AssertionError,'sequence is discontinuous'):
                verify(target/'experiment',EVIDENCE/'20261203-kms-baseline-01/experiment')


if __name__=='__main__':unittest.main(verbosity=2)

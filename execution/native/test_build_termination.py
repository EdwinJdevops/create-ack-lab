"""Real process-signal control with an explicitly synthetic compiler stub.

No Go provider is compiled by this unit control.
"""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest


class BuildTerminationControl(unittest.TestCase):
    def test_sigterm_records_interrupted_build_instead_of_prepared(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, tools = root/'source', root/'tools'
            source.mkdir()
            (source/'go.mod').write_text('module unit.test/synthetic\n')
            (source/'go.sum').write_text('')
            for argv in (['init','-q'], ['add','go.mod','go.sum'],
                         ['-c','user.name=Unit Control','-c','user.email=unit@example.invalid','commit','-qm','Synthetic unit fixture']):
                subprocess.run(['git', *argv], cwd=source, check=True, capture_output=True)
            revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=source,text=True).strip()
            stub=tools/'go/go/bin/go'
            stub.parent.mkdir(parents=True)
            stub.write_text('#!'+sys.executable+'\n'+'''import pathlib,sys,time
if sys.argv[1] == 'list':
    print('unit.test/synthetic')
elif sys.argv[1] == 'build':
    pathlib.Path('blocked').touch()
    time.sleep(60)
else:
    print('synthetic test compiler; no real build')
''')
            stub.chmod(0o755)
            command=[sys.executable,str(Path(__file__).with_name('build_staged.py')),
                     '--source',str(source),'--tools',str(tools),'--record',str(root/'record'),
                     '--revision',revision,'--output',str(root/'not-a-real-provider')]
            with (root/'process.log').open('wb') as log:
                process=subprocess.Popen(command,stdout=log,stderr=log,start_new_session=True)
                try:
                    deadline=time.monotonic()+15
                    while not (source/'blocked').exists() and process.poll() is None and time.monotonic()<deadline:
                        time.sleep(.05)
                    self.assertTrue((source/'blocked').exists(), 'synthetic build did not start')
                    os.killpg(process.pid,signal.SIGTERM)
                    self.assertNotEqual(process.wait(timeout=10),0)
                    result=json.loads((root/'record/result.json').read_text())
                    self.assertEqual(result['status'],'failed or interrupted; no build success claim')
                    self.assertIn('SIGTERM',result['error'])
                    self.assertNotIn('binary_sha256',result)
                finally:
                    if process.poll() is None:
                        os.killpg(process.pid,signal.SIGKILL)
                        process.wait(timeout=10)


if __name__ == '__main__':
    unittest.main()

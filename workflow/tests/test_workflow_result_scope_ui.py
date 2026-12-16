"""워크플로우 결과의 실행별 상태 분리 계약."""
import os
import json
from pathlib import Path
import subprocess
import tempfile
import unittest


class WorkflowResultScopeUiTests(unittest.TestCase):
    def test_writer_result_is_keyed_by_job(self):
        gui = Path(__file__).resolve().parents[2] / 'gui'
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory) / 'writer.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'), 'WriterResult.jsx', '--bundle', '--platform=node', '--format=cjs', '--external:react', '--outfile='+str(bundle)], cwd=gui, check=True, capture_output=True)
            script = """const component=require(process.argv[1]).default;
              if(component({id:'one'}).key===component({id:'two'}).key)process.exit(1);"""
            subprocess.run(['node','-e',script,str(bundle)],cwd=gui,check=True,env={**os.environ,'NODE_PATH':str(gui/'node_modules')})








if __name__ == '__main__':
    unittest.main()

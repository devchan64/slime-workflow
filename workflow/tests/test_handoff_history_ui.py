"""양도 이력의 첫 조회 상태를 표시한다."""
import os
import json
import hashlib
import re
from pathlib import Path
import subprocess
import tempfile
import unittest


class HandoffHistoryUiTests(unittest.TestCase):
    def test_pagination_lock_preserves_default_and_explains_disabled_controls(self):
        gui = Path(__file__).resolve().parents[2]/'gui'
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory)/'pagination.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'), 'QueuePagination.jsx', '--bundle',
                            '--platform=node', '--format=cjs', '--external:react', '--outfile='+str(bundle)],
                           cwd=gui, check=True, capture_output=True, text=True)
            script = """const React=require('react'),server=require('react-dom/server'),Page=require(process.argv[1]).default;
              const base={page:1,size:5,total:15,label:'목록',onPage:()=>{},onSize:()=>{}};
              for(const extra of [{},{disabled:true,disabledReasonId:'loading'}])
                console.log(server.renderToStaticMarkup(React.createElement(Page,{...base,...extra})));"""
            default, locked = subprocess.check_output(['node', '-e', script, str(bundle)], cwd=gui, text=True,
                env={**os.environ, 'NODE_PATH':str(gui/'node_modules')}).splitlines()
        self.assertNotIn('disabled=""', default)
        self.assertEqual(locked.count('disabled=""'), 3)
        self.assertEqual(locked.count('aria-describedby="loading"'), 3)




if __name__ == '__main__':
    unittest.main()

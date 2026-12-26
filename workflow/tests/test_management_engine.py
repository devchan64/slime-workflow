"""관리 도구의 엔진 의존성은 설치 전에도 진단할 수 있어야 한다."""

import contextlib
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from workflow.common import management_diagnostics


class ManagementEngineTests(TestCase):
    def test_missing_engine_is_reported_in_both_environments_without_imports(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, ui = root / 'runtime', root / 'ui'
            for environment in (runtime, ui):
                (environment / 'bin').mkdir(parents=True)
                (environment / 'bin/python').symlink_to(sys.executable)
                site = environment / 'lib/python3/site-packages'
                site.mkdir(parents=True)
                for module in ('yaml', 'jsonschema', 'fastapi', 'uvicorn', 'psutil'):
                    (site / f'{module}.py').write_text('raise AssertionError')

            paths = dict(HOME=directory, VIRTUAL_ENVIRONMENT_PATH=str(runtime),
                         MANAGEMENT_VIRTUAL_ENVIRONMENT_PATH=str(ui))
            with (patch.dict(os.environ, paths, clear=True),
                  patch('workflow.common.gpu_status.read_gpu_status', return_value=dict(status='unavailable', processes=[])),
                  contextlib.redirect_stdout(io.StringIO()) as output):
                result = management_diagnostics.inspect_management_environment()
            checks = json.loads(output.getvalue())
            self.assertEqual(result, 1)
            for key in ('management_python', 'management_ui_python'):
                self.assertEqual(checks[key]['status'], 'missing_packages')
                self.assertEqual(checks[key]['missing_modules'], ['slime_engine'])
            self.assertFalse(list(root.rglob('__pycache__')))

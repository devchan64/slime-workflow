"""회귀 실행기의 종료 출력 보존과 원래 실패 코드 전달을 검증한다."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow.tests.run_music_regression import execute_music_regression


class RegressionRunnerContractTests(unittest.TestCase):
    def test_registered_regression_modules_exist(self):
        from workflow.tests.run_management_audit import MANAGEMENT_AUDIT_MODULES
        from workflow.tests.run_music_regression import MUSIC_REGRESSION_MODULES
        root = Path(__file__).resolve().parents[2]
        for modules in (MUSIC_REGRESSION_MODULES, MANAGEMENT_AUDIT_MODULES):
            with self.subTest(modules=modules):
                missing = [name for name in modules if not root.joinpath(*name.split('.')).with_suffix('.py').is_file()]
                self.assertEqual(missing, [])

    def test_sources_have_an_execution_path(self):
        import subprocess
        from workflow.tests.run_management_audit import MANAGEMENT_AUDIT_MODULES, SEPARATE_MODULES
        from workflow.tests.test_management_browser_scripts import ANCHOR_SCRIPT, node_scripts
        root = Path(__file__).resolve().parents[2]
        files = subprocess.check_output(
            ['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], cwd=root,
        ).decode().split('\0')
        paths = {Path(name) for name in files if name and (root / name).is_file()}
        modules = {'.'.join(path.with_suffix('').parts) for path in paths if path.match('test_*.py')}
        self.assertEqual(modules, set(MANAGEMENT_AUDIT_MODULES) | set(SEPARATE_MODULES))
        self.assertTrue(set(MANAGEMENT_AUDIT_MODULES).isdisjoint(SEPARATE_MODULES))
        scripts = [*node_scripts(), ANCHOR_SCRIPT.relative_to(root)]
        self.assertEqual(len(scripts), len(set(scripts)))
        self.assertEqual(set(scripts), {path for path in paths if path.name.endswith('.test.mjs')
                                        or path.match('test_*.mjs') or path.match('test_*.cjs')})

    def test_no_hidden_or_shadowed_test_methods(self):
        import ast
        from workflow.tests.run_management_audit import discover_test_modules
        root = Path(__file__).resolve().parents[2]
        for module in discover_test_modules():
            path = root.joinpath(*module.split('.')).with_suffix('.py')
            tree = ast.parse(path.read_text())
            methods = set()
            for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
                names = set()
                for node in cls.body:
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test_'):
                        self.assertNotIn(node.name, names, f'{module}.{cls.name}.{node.name}')
                        names.add(node.name)
                        methods.add(node)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test_'):
                    self.assertIn(node, methods, f'{module}:{node.lineno} {node.name}')

    def test_same_second_runs_get_separate_result_directories(self):
        from datetime import datetime
        from workflow.tests import run_music_regression
        with tempfile.TemporaryDirectory() as current_directory_name, patch.object(run_music_regression,'WORKFLOW_ROOT_DIRECTORY',Path(current_directory_name)), patch.object(run_music_regression,'datetime') as current_clock_mock:
            current_clock_mock.now.return_value=datetime(2026,11,19,12,0,0)
            current_first_path=run_music_regression.create_regression_result_directory('same-area')
            current_second_path=run_music_regression.create_regression_result_directory('same-area')
            self.assertNotEqual(current_first_path,current_second_path)
            self.assertTrue(current_first_path.is_dir() and current_second_path.is_dir())
            self.assertEqual(current_first_path.parent,current_second_path.parent)

    def test_preserves_shutdown_output_and_failure_exit(self):
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_fixture_root = Path(current_directory_name)
            for current_failure_requested in (False, True):
                with self.subTest(failure=current_failure_requested):
                    current_module_name = 'isolated_regression_' + str(current_failure_requested).lower()
                    (current_fixture_root / (current_module_name + '.py')).write_text(
                        'import atexit,sys,unittest\n'
                        "atexit.register(lambda: print('종료 진단 보존', file=sys.stderr))\n"
                        'class FixtureTests(unittest.TestCase):\n'
                        ' def test_outcome_contract(self):\n'
                        f'  self.assertFalse({current_failure_requested!r}, "의도한 실패")\n'
                    )
                    current_console_buffer = io.StringIO()
                    with patch.dict(os.environ, {'PYTHONPATH': current_directory_name}), contextlib.redirect_stdout(current_console_buffer):
                        current_exit_code = execute_music_regression((current_module_name,), 'runner-contract-' + current_module_name)
                    current_summary_record = json.loads(current_console_buffer.getvalue())
                    self.assertEqual(current_exit_code, int(current_failure_requested))
                    self.assertEqual(current_summary_record['failed'], int(current_failure_requested))
                    current_result_root = Path(current_summary_record['result_path'])
                    from xml.etree import ElementTree
                    testcase = ElementTree.parse(current_result_root / 'junit.xml').find('testcase')
                    self.assertEqual(testcase.get('name'), 'test_outcome_contract')
                    self.assertGreaterEqual(float(testcase.get('time')), 0)
                    self.assertEqual(testcase.find('failure') is not None, current_failure_requested)
                    self.assertIn('종료 진단 보존', (current_result_root / 'runner.log').read_text())
                    self.assertNotIn('종료 진단 보존', current_console_buffer.getvalue())
                    self.assertEqual((current_result_root / 'exit-code').read_text(), str(current_exit_code))

    def test_management_help_does_not_start_regression(self):
        import subprocess
        import sys
        current_runner_path = Path(__file__).with_name('run_management_audit.py')
        current_help_result = subprocess.run([sys.executable, str(current_runner_path), '--help'], capture_output=True, text=True, timeout=10)
        self.assertEqual(current_help_result.returncode, 0)
        self.assertIn('usage:', current_help_result.stdout)
        self.assertNotIn('result_path', current_help_result.stdout)
        current_invalid_result = subprocess.run([sys.executable, str(current_runner_path), '--all', '--unsupported'], capture_output=True, text=True, timeout=10)
        self.assertEqual(current_invalid_result.returncode, 2)
        self.assertIn('unrecognized arguments', current_invalid_result.stderr)

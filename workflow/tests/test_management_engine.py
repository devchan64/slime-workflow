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

    def test_damaged_wheel_stops_before_preparing_any_environment(self):
        from workflow.common import management_setup

        with TemporaryDirectory() as directory:
            root = Path(directory)
            vendor = root / 'vendor'
            vendor.mkdir()
            wheel = vendor / 'slime_engine-1.0-py3-none-any.whl'
            wheel.write_bytes(b'changed')
            (vendor / 'SHA256SUMS').write_text(f'invalid  {wheel.name}')
            with (patch.object(management_setup, 'WORKFLOW_ROOT_DIRECTORY', root),
                  patch.object(management_setup, 'prepare_virtual_environment') as prepare):
                for scope in ('management', 'legacy'):
                    with self.subTest(scope=scope), self.assertRaisesRegex(ValueError, '체크섬'):
                        management_setup.prepare_selected_management_environment(None, scope)
                prepare.assert_not_called()

    def test_plan_and_build_reject_a_stale_pin_without_writing(self):
        from shutil import copytree
        from workflow.common import management_setup_plan
        from workflow.tests import docker_audit

        with TemporaryDirectory() as directory:
            root = Path(directory)
            copytree(docker_audit.ROOT / 'vendor', root / 'vendor')
            (root / 'requirements.txt').write_text('./vendor/slime_engine-0.0.0-py3-none-any.whl\n')
            with patch.object(management_setup_plan, 'WORKFLOW_ROOT_DIRECTORY', root):
                for scope in ('management', 'legacy'):
                    plan = management_setup_plan.describe_management_setup(scope)
                    self.assertNotIn('engine_wheel', plan)
                    self.assertTrue(any('requirements.txt' in issue for issue in plan['missing_requirements']))
                image = management_setup_plan.describe_management_setup('image')
                self.assertNotIn('engine_wheel', image)
                self.assertFalse(any('requirements.txt' in issue for issue in image['missing_requirements']))
            with self.assertRaisesRegex(ValueError, 'requirements.txt'):
                docker_audit.prepare_image_context(root, root / 'build')
            self.assertFalse((root / 'build').exists())

    def test_read_only_probe_detects_stale_modified_and_incomplete_engines(self):
        from zipfile import ZipFile
        from workflow.common.engine_distribution import management_engine_wheel

        wheel = management_engine_wheel(management_diagnostics.WORKFLOW_ROOT_DIRECTORY)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            site = root / 'lib/python3/site-packages'
            site.mkdir(parents=True)
            (root / 'bin').mkdir()
            (root / 'bin/python').symlink_to(sys.executable)
            with ZipFile(wheel) as archive:
                archive.extractall(site)

            def probe():
                return management_diagnostics.inspect_management_python(root, ('slime_engine',))

            self.assertEqual(probe()['status'], 'present')
            metadata, = site.glob('*.dist-info/METADATA')
            original = metadata.read_bytes()
            metadata.write_text('Name: slime-engine\nVersion: 0.0.1\n')
            self.assertEqual(probe()['status'], 'engine_mismatch')
            metadata.write_bytes(original)
            # 버전과 패키지 진입점이 같아도 이전 필드·전투 규칙이 남아 있으면 사용할 수 없다.
            for name in (
                'costs.py', 'production.py', 'recovery.py', 'battle_routes.py', 'terrain_costs.py',
                'field_spawn.py', 'field_encounter.py',
                'targeting.py', 'combat.py', 'simulation.py', 'health.py', 'escort.py',
            ):
                with self.subTest(module=name):
                    module = site / 'slime_engine' / name
                    installed = module.read_bytes()
                    module.write_bytes(installed + b'\n')
                    self.assertEqual(probe()['status'], 'engine_mismatch')
                    module.write_bytes(installed)
                    self.assertEqual(probe()['status'], 'present')

            marker = root / 'imported'
            source = site / 'slime_engine/__init__.py'
            source.write_text(f'open({str(marker)!r}, "w").close()')
            self.assertEqual(probe()['status'], 'engine_mismatch')
            self.assertFalse(marker.exists())
            source.unlink()
            self.assertEqual(probe()['status'], 'engine_mismatch')
            self.assertFalse(list(root.rglob('__pycache__')))

    def test_setup_retries_only_damaged_sources_once_and_keeps_foreign_files(self):
        from zipfile import ZipFile
        from workflow.common import management_setup
        from workflow.common.engine_distribution import EngineSourceMismatch, management_engine_wheel

        wheel = management_engine_wheel(management_setup.WORKFLOW_ROOT_DIRECTORY)
        with TemporaryDirectory() as directory, patch.object(management_setup, 'run_logged_management_command') as run:
            root = Path(directory)
            python = root / 'bin/python'
            (root / 'pyvenv.cfg').touch()
            with self.assertRaisesRegex(ValueError, '설치 정보'):
                management_setup.verify_management_engine(python, None)
            run.assert_not_called()
            site = root / 'lib/python3/site-packages'
            with ZipFile(wheel) as archive:
                archive.extractall(site)
            management_setup.verify_management_engine(python, None)
            self.assertEqual(run.call_count, 1)
            self.assertIn('slime_engine.verify_install', run.call_args.args[0])
            run.reset_mock()
            package = site / 'slime_engine'
            (package / 'routes.py').write_text('changed')
            with self.assertRaises(EngineSourceMismatch):
                management_setup.verify_management_engine(python, None)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0][-4:], ['--no-index', '--no-deps', '--force-reinstall', str(wheel)])
            run.reset_mock()
            extra = package / 'untracked.py'
            extra.touch()
            with self.assertRaisesRegex(ValueError, '목록'):
                management_setup.verify_management_engine(python, None)
            run.assert_not_called()
            self.assertTrue(extra.exists())

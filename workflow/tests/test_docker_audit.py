import contextlib
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow.tests import docker_audit as audit, audit_assets, audit_groups, audit_options


class WorkflowEngineTests(unittest.TestCase):
    def test_build_context_contains_the_pinned_distribution(self):
        from slime_engine.verify_install import verified_wheel

        with tempfile.TemporaryDirectory() as directory:
            build = Path(directory)
            audit.prepare_image_context(audit.ROOT, build)
            tool = Path('vendor/engine_distribution.py')
            self.assertEqual((build / tool).read_bytes(), (audit.ROOT / tool).read_bytes())
            wheel = verified_wheel(build / 'vendor')
            relative_path = wheel.relative_to(build).as_posix()
            requirements = (build / 'requirements.txt').read_text().splitlines()
            self.assertIn('./' + relative_path, requirements)
            self.assertEqual(wheel.read_bytes(), (audit.ROOT / relative_path).read_bytes())


class AssetEngineTests(unittest.TestCase):
    def test_invalid_snapshot_never_invokes_installer(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            asset_repository_root = Path(temporary_directory_name)
            engine_vendor_directory = asset_repository_root / 'vendor'
            engine_vendor_directory.mkdir()
            engine_wheel_path = engine_vendor_directory / 'slime_engine-1.0-py3-none-any.whl'
            engine_checksum_path = engine_vendor_directory / 'SHA256SUMS'
            engine_checksum_path.write_text(f'{hashlib.sha256(b"original").hexdigest()}  {engine_wheel_path.name}')
            with patch.object(audit_assets.subprocess, 'run') as run_engine_install:
                with self.assertRaises(ValueError):
                    audit_assets.install_asset_engine(asset_repository_root, asset_repository_root)
                engine_wheel_path.write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    audit_assets.install_asset_engine(asset_repository_root, asset_repository_root)
                run_engine_install.assert_not_called()

    def test_stale_asset_pin_stops_before_pip_even_when_workflow_pin_matches(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            vendor = root / 'vendor'
            vendor.mkdir()
            wheel = vendor / 'slime_engine-1.0-py3-none-any.whl'
            wheel.write_bytes(b'fixture')
            digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
            (vendor / 'SHA256SUMS').write_text(f'{digest}  {wheel.name}')
            (root / 'requirements.txt').write_text(f'./vendor/{wheel.name}')
            requirements = root / 'asset_service/requirements.txt'
            requirements.parent.mkdir()
            requirements.write_text('./vendor/slime_engine-old-py3-none-any.whl')
            with patch.object(audit_assets.subprocess, 'run') as run:
                with self.assertRaisesRegex(ValueError, 'asset_service/requirements.txt'):
                    audit_assets.install_asset_engine(root, root)
                run.assert_not_called()
            self.assertFalse((root / 'asset-engine').exists())

    def test_incomplete_install_cannot_fall_back_to_environment_engine(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            asset_repository_root = Path(temporary_directory_name)
            engine_vendor_directory = asset_repository_root / 'vendor'
            engine_vendor_directory.mkdir()
            engine_wheel_path = engine_vendor_directory / 'slime_engine-1.0-py3-none-any.whl'
            engine_wheel_path.write_bytes(b'fixture')
            engine_wheel_digest = hashlib.sha256(engine_wheel_path.read_bytes()).hexdigest()
            (engine_vendor_directory / 'SHA256SUMS').write_text(f'{engine_wheel_digest}  {engine_wheel_path.name}')
            requirements = asset_repository_root / 'asset_service/requirements.txt'
            requirements.parent.mkdir()
            requirements.write_text(f'./vendor/{engine_wheel_path.name}')
            # 설치기가 성공을 반환했지만 임시 디렉터리가 비어 있는 상황이다.
            (asset_repository_root / 'asset-engine').mkdir()
            fallback_engine_directory = asset_repository_root / 'slime_engine'
            fallback_engine_directory.mkdir()
            (fallback_engine_directory / '__init__.py').touch()
            (fallback_engine_directory / 'verify_install.py').touch()
            original_process_runner = audit_assets.subprocess.run

            def simulate_incomplete_install(command_arguments, **process_options):
                if 'pip' in command_arguments:
                    return
                return original_process_runner(command_arguments, capture_output=True, **process_options)

            with patch.dict(audit_assets.os.environ, {'PYTHONPATH': str(asset_repository_root)}), patch.object(
                audit_assets.subprocess, 'run', side_effect=simulate_incomplete_install
            ), self.assertRaises(audit_assets.subprocess.CalledProcessError):
                audit_assets.install_asset_engine(asset_repository_root, asset_repository_root)

    def test_install_failure_stops_before_database_creation(self):
        with tempfile.TemporaryDirectory() as audit_report_directory, patch.object(
            audit_assets, 'REPORT', Path(audit_report_directory)
        ), patch.object(audit_assets, 'install_asset_engine', side_effect=RuntimeError('install failed')), patch.object(
            audit_assets.subprocess, 'run'
        ) as run_database_command:
            with self.assertRaisesRegex(RuntimeError, 'install failed'):
                audit_assets.run_assets(audit_assets.CASES)
            run_database_command.assert_not_called()

    def test_engine_path_precedes_existing_fixture_modules(self):
        with patch.dict(audit_assets.os.environ, {'PYTHONPATH': '/previous'}):
            self.assertEqual(audit_assets.asset_fixture_python_path(Path('/engine')), '/engine:/previous')
            self.assertEqual(audit_assets.os.environ['PYTHONPATH'], '/previous')


class DockerAuditTests(unittest.TestCase):
    def test_battle_renderer_snapshot_requires_pinned_bundle(self):
        with tempfile.TemporaryDirectory() as root, patch.object(audit, 'ROOT', Path(root) / 'source'):
            relative = Path('gui/ui/battle/vendor/battle-renderer')
            destination = Path(root) / 'snapshot'
            source = audit.ROOT / relative
            target = destination / 'slime-workflow' / relative
            source.mkdir(parents=True)
            target.mkdir(parents=True)
            name = 'battle-renderer.mjs'
            digest = hashlib.sha256(b'bundle').hexdigest()
            (target / 'manifest.yaml').write_text(json.dumps({'files': {name: digest}}))
            for content in (None, b'changed'):
                if content is not None:
                    (source / name).write_bytes(content)
                with self.assertRaisesRegex(ValueError, 'battle-renderer'):
                    audit.copy_renderer(destination, relative)
                self.assertFalse((target / name).exists())
            (source / name).write_bytes(b'bundle')
            audit.copy_renderer(destination, relative)
            self.assertEqual((target / name).read_bytes(), b'bundle')

    def test_only_relative_baseline_links_to_snapshot_assets_are_allowed(self):
        with tempfile.TemporaryDirectory() as root:
            repo = Path(root) / 'slime-workflow'
            relative = Path('baseline/field/test.png')
            path = repo / relative
            path.parent.mkdir(parents=True)
            target = Path(root) / 'slime-assets/assets/test.png'
            target.parent.mkdir(parents=True)
            target.touch()
            link = '../../../slime-assets/assets/test.png'
            path.symlink_to(link)
            self.assertTrue(audit.is_baseline_asset_link(repo, relative, link))
            self.assertFalse(audit.is_baseline_asset_link(repo, relative, str(target)))
            self.assertFalse(audit.is_baseline_asset_link(repo, relative, link + '/../secret'))
            self.assertFalse(audit.is_baseline_asset_link(repo, Path('other/field/test.png'), link))

    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(audit, 'RUNS', Path(tmp)))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_optional_host_checks_are_routed_without_exposing_devices(self):
        probe = 'workflow.tests.test_minimax_numeric_recovery.RocmProbeTests.test_diffusers_h3_forward'
        cpu = 'workflow.tests.test_minimax_numeric_recovery.ProcessRecoveryTests.test_example'
        story = 'workflow.tests.test_story_episode.EpisodeReviewTest.test_example'
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(audit_groups.group_for(probe), 'base')
            self.assertEqual(audit_groups.group_for(story), 'base')
            self.assertEqual(audit_options.container_options(), [])
            os.environ.update(H3_ROCM_TEST='1', SLIME_AUDIT_WORKSPACE='1')
            self.assertEqual(audit_groups.group_for(probe), 'host-hermes')
            self.assertEqual(audit_groups.group_for(story), 'host-hermes')
            self.assertEqual(audit_groups.group_for(cpu), 'base')
            self.assertEqual(audit_options.container_options(),
                             ['--env', 'H3_ROCM_TEST=1', '--env', 'SLIME_AUDIT_WORKSPACE=1'])

    def test_legacy_mount_is_readonly_and_limited_to_application(self):
        app = audit.RUNS / 'app'
        app.mkdir()
        entry = app / 'content_internal_api.py'
        with patch.dict(os.environ, {'ASSET_TEST_LEGACY_BACKEND_ROOT': str(audit.RUNS)}, clear=True):
            with self.assertRaises(ValueError):
                audit_options.container_options()
            entry.touch()
            self.assertEqual(audit_options.container_options(), [
                '--mount', f'type=bind,src={app},dst=/legacy-backend/app,readonly',
                '--env', 'ASSET_TEST_LEGACY_BACKEND_ROOT=/legacy-backend',
            ])
            entry.unlink()
            entry.symlink_to(__file__)
            with self.assertRaises(ValueError):
                audit_options.container_options()

    def test_snapshot_file_never_shares_writes_with_source(self):
        source = audit.RUNS / 'source'
        source.write_bytes(b'x' * 65536)
        with patch.object(audit.fcntl, 'ioctl', side_effect=OSError('no clone')):
            audit.copy_snapshot_file(source, audit.RUNS / 'fallback')
        audit.copy_snapshot_file(source, audit.RUNS / 'copy')
        for name in ('copy', 'fallback'):
            output = audit.RUNS / name
            self.assertEqual(output.read_bytes(), source.read_bytes())
            self.assertFalse(output.samefile(source))
            output.write_bytes(b'changed')
            self.assertEqual(source.read_bytes(), b'x' * 65536)

    def test_parallel_and_serial_launch_wait_for_both_groups(self):
        import threading
        with patch.dict(audit.os.environ, SLIME_AUDIT_SERIAL='1'):
            self.assertFalse(audit.use_parallel_workers())
        for parallel in (True, False):
            barrier = threading.Barrier(2, timeout=5)
            finished = []

            def launch(args, **kwargs):
                host = 'workflow.tests.audit_groups' in args
                if parallel:
                    barrier.wait()
                elif not host:
                    self.assertEqual(finished, ['host'])
                finished.append('host' if host else 'container')
                return audit.subprocess.CompletedProcess(args, int(host))

            with patch.object(audit.subprocess, 'run', side_effect=launch), patch.object(
                audit_groups, 'combine', return_value={'exit_code': 1}
            ) as combine:
                result = audit.run_groups(['docker', 'run'], audit.RUNS, parallel=parallel)
                self.assertCountEqual(finished, ['host', 'container'])
                combine.assert_called_once_with(audit.RUNS, 1)
                self.assertEqual(result['exit_code'], 1)

    def test_receipt_precedes_completion_and_preserves_exit_status(self):
        with patch.object(audit.subprocess, 'Popen') as spawn:
            self.assertEqual(audit.submit(), 0)
        receipt = json.loads(self.output.getvalue())
        path = Path(receipt['report_path'])
        self.assertEqual(json.loads(path.read_text()), receipt)
        self.assertTrue(spawn.call_args.kwargs['start_new_session'])
        with (path.parent / 'worker.lock').open() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(audit.result(receipt['run_id']), 0)
            self.assertEqual(json.loads(path.read_text())['status'], 'queued')
        audit.publish(path, dict(receipt, status='failed', exit_code=1, failed=2))
        self.assertEqual(audit.result(receipt['run_id']), 1)
        self.assertEqual(json.loads(path.read_text())['failed'], 2)

    def test_start_failure_and_interrupted_worker_are_reported(self):
        with patch.object(audit.subprocess, 'Popen', side_effect=OSError('spawn failed')):
            self.assertEqual(audit.submit(), 1)
        receipt = json.loads(self.output.getvalue())
        self.assertEqual(receipt['reason'], 'spawn failed')
        path = Path(receipt['report_path'])
        audit.publish(path, dict(receipt, status='running'))
        self.assertEqual(audit.result(receipt['run_id']), 1)
        self.assertEqual(json.loads(path.read_text())['status'], 'error')



    def write_group_reports(self, root, failure=0, skipped=0):
        inventory = []
        cases = {'base': ['example.test_first', 'example.test_second'], 'host-hermes': audit_groups.HOST}
        for group, (_, case) in audit_groups.CASES.items():
            cases[group] = [case + '.test_example']
        for group, names in cases.items():
            inventory.extend(names)
            directory = root / group
            directory.mkdir()
            (directory / 'executed.json').write_text(json.dumps(names))
            audit.publish(directory / 'timing.json', [[name, 0.1] for name in names])
            (directory / 'execution.log').write_text('test output')
            (directory / 'junit.xml').write_text('<testsuite/>')
            failed = failure if group == 'base' else 0
            omitted = skipped if group == 'host-hermes' else 0
            audit.publish(directory / 'summary.json', dict(passed=len(names)-failed-omitted,
                failed=failed, skipped=omitted, errors=0, elapsed_seconds=1, exit_code=failed))
        audit.publish(root / 'inventory.json', inventory)

    def test_skipped_duplicate_and_missing_cases_never_pass(self):
        root = audit.RUNS
        with self.assertRaisesRegex(ValueError, '중복'):
            audit_groups.validate_inventory([*audit_groups.HOST, audit_groups.HOST[0]])
        self.write_group_reports(root, skipped=1)
        self.assertEqual(audit_groups.combine(root, 0)['exit_code'], 1)
        timing = root / 'base/timing.json'
        original = timing.read_bytes()
        audit.publish(timing, [])
        with self.assertRaisesRegex(ValueError, '시간 기록'):
            audit_groups.combine(root, 0)
        timing.write_bytes(original)
        for names in (['example.test_first'], ['example.test_first', 'example.test_first', 'example.test_second']):
            audit.publish(root / 'base/executed.json', names)
            with self.assertRaisesRegex(ValueError, '실행 목록'):
                audit_groups.combine(root, 0)

    def test_docker_completion_uses_test_counts_and_handles_missing_reports(self):
        for code in (0, 1, 125):
            with self.subTest(code=code):
                run = audit.RUNS / str(code)
                run.mkdir()
                report = run / 'report.json'
                audit.publish(report, {'status': 'queued'})

                def prepare(workspace):
                    (workspace / 'slime-workflow/gui').mkdir(parents=True)

                def docker(args, **kwargs):
                    if args[1] == 'build':
                        Path(args[args.index('--iidfile') + 1]).write_text('fixture-id')
                    elif args[1] == '-m':
                        self.assertIn('workflow.tests.audit_groups', args)
                        return audit.subprocess.CompletedProcess(args, 0)
                    else:
                        self.assertIn('fixture-id', args)
                        if code != 125:
                            self.write_group_reports(run / 'artifacts', failure=code)
                    return audit.subprocess.CompletedProcess(args, code)

                with patch.object(audit, 'prepare_workspace', side_effect=prepare), patch.object(
                        audit.subprocess, 'run', side_effect=docker):
                    audit.worker(run.name)
                record = json.loads(report.read_text())
                self.assertEqual(record['status'], {0:'passed', 1:'failed', 125:'error'}[code])
                self.assertEqual(record['exit_code'], code)
                if code != 125:
                    registered_case_count = len(json.loads((run / 'artifacts/inventory.json').read_text()))
                    self.assertEqual(record['passed'], registered_case_count - code)
                    self.assertIn('snapshot', record['stages'])
                    self.assertIn('host-hermes', record['stages'])
                    self.assertEqual(len((run / 'artifacts/cases.csv').read_text().splitlines()),
                                     registered_case_count + 1)
                    self.assertIn('max_seconds', (run / 'artifacts/modules.csv').read_text())

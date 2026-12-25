"""실제 원장·배포 경로를 건드리지 않는 일괄 동기화 회귀 검사."""
import hashlib
import shutil
from contextlib import contextmanager
from types import SimpleNamespace
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from workflow.maintenance import sync_renderers as sync


class RendererSyncTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.frontend = root / 'frontend'
        self.frontend.mkdir()
        self.ledger = root / 'ledger/manifest.yaml'
        self.ledger.parent.mkdir()
        self.ledger.write_text('initial')
        (self.frontend / 'sprite-assets.lock.yaml').write_text('initial')
        (self.frontend / 'actor-ledger.lock.yaml').write_text('initial')
        self.enterContext(patch.object(sync, 'SERVICE_ROOT', root))
        self.engine = root / 'slime-engine'
        self.engine.mkdir()
        self.engine_version = '1.1.0'
        self.enterContext(patch.object(sync.candidate, 'package_version', side_effect=lambda _: self.engine_version))
        self.enterContext(patch.object(sync.candidate, 'engine_changed', side_effect=lambda e, f, v: self.engine_version != v))
        self.enterContext(patch.object(sync.candidate, 'prepare_candidate', side_effect=self.prepare))
        self.inputs = dict(engine_version='1.1.0', surface_version='1.1.0', phaser='3.90.0', engine_sha256='original', adapters_sha256='test')
        self.enterContext(patch.object(sync, 'release_inputs', side_effect=self.input_record))
        self.enterContext(patch.object(sync, 'verify_installed_engine'))
        self.sheets = {'one.animation.json': {'version': 'v1', 'anchor': 1}}
        self.enterContext(patch.object(sync, 'read_sheets', return_value=self.sheets))
        self.build = self.enterContext(patch.object(sync.subprocess, 'run', side_effect=self.build_bundle))
        for name, (installer, _) in sync.RENDERERS.items():
            vendor = root / name
            self.enterContext(patch.object(installer, 'RENDERER_VENDOR_DIRECTORY', vendor))
            package = self.frontend / f'packages/{name}-renderer'
            package.mkdir(parents=True)
            (package / 'package.json').write_text(json.dumps({
                'name': f'@slime/{name}-renderer', 'version': '1.1.0', 'peerDependencies': {'phaser': '3.90.0'}}))
            if name == 'field':
                (package / 'field-renderer.mjs').write_text(sync.candidate.FIELD_EXPORT)
                (package / 'README.md').write_text('1.1.0')
            self.bundle(name, vendor)
        surface = self.frontend / 'packages/field-surface'
        surface.mkdir()
        (surface / 'package.json').write_text('{"version":"1.1.0"}')
        self.vendors = {kind: installer.RENDERER_VENDOR_DIRECTORY for kind, (installer, _) in sync.RENDERERS.items()}
        self.lock = self.frontend / 'packages' / sync.RELEASE_LOCK
        self.lock.write_text(json.dumps(sync.release_record(self.inputs, self.vendors), indent=2, sort_keys=True)+'\n')
        self.original = self.contents()

    def input_record(self, game):
        version = json.loads((game / 'packages/field-surface/package.json').read_bytes())['version']
        return dict(self.inputs, engine_version=version, surface_version=version)

    def prepare(self, frontend, root, version):
        game = root / 'candidate'
        shutil.copytree(frontend / 'packages', game / 'packages')
        sync.candidate.update_adapters(game, version)

        @contextmanager
        def adopt(target, write):
            for relative in sync.candidate.GAME_OUTPUTS:
                if (game / relative).exists():
                    write(target / relative, (game / relative).read_bytes())
            yield
            self.engine_version = version

        return SimpleNamespace(game=game, adopt=adopt)

    def contents(self):
        return {p: p.read_bytes() for p in self.frontend.parent.rglob('*') if p.is_file() and '.tmp' not in p.parts
                and p != self.ledger}

    def bundle(self, name, directory, game=None):
        installer, module = sync.RENDERERS[name]
        directory.mkdir(parents=True, exist_ok=True)
        hashes = {}
        for filename in installer.RENDERER_EXPECTED_FILES:
            raw = ('var sheets = ' + json.dumps(self.sheets) if filename == module else filename).encode()
            (directory / filename).write_bytes(raw)
            hashes[filename] = hashlib.sha256(raw).hexdigest()
        package = f'packages/{name}-renderer'
        version = json.loads(((game or self.frontend) / package / 'package.json').read_bytes())['version']
        manifest = dict(package=f'@slime/{name}-renderer', version=version,
                        source_repository='slime-engine', source_path=f'src/{name}', engine_version=version,
                        engine='Phaser 3.90.0', adapter_repository='slime-frontend', adapter_path=package, files=hashes)
        (directory / 'manifest.yaml').write_text(yaml.safe_dump(manifest))

    def build_bundle(self, args, *, cwd, check, env):
        name = args[-1].split(':')[1].split('-')[0]
        version = json.loads((cwd / f'packages/{name}-renderer/package.json').read_bytes())['version']
        self.bundle(name, Path(env[sync.STAGING_ROOT]) / f'{name}-renderer' / version, cwd)

    def test_engine_only_change_rebuilds_both_and_records_release(self):
        self.engine_version = '1.1.1'
        with self.assertRaisesRegex(ValueError, '갱신 필요'):
            sync.synchronize(self.frontend)
        self.assertEqual(self.contents(), self.original)
        sync.synchronize(self.frontend, True)
        sync.synchronize(self.frontend, True)
        self.assertEqual(self.build.call_count, 2)
        record = json.loads(self.lock.read_bytes())
        self.assertEqual(record['inputs']['engine_version'], '1.1.1')
        for kind in self.vendors:
            self.assertEqual(record['bundles'][kind]['version'], '1.1.1')
        archive, = (self.frontend / '.tmp/renderer-releases').iterdir()
        self.assertEqual((archive / sync.RELEASE_LOCK).read_bytes(), self.lock.read_bytes())

    def test_repacked_engine_requires_new_version(self):
        self.inputs['engine_sha256'] = 'changed'
        with self.assertRaisesRegex(ValueError, '동일 버전'):
            sync.synchronize(self.frontend, True, rebuild=True)
        self.build.assert_not_called()
        self.assertEqual(self.contents(), self.original)

    def test_wrong_engine_in_second_bundle_aborts_pair(self):
        def wrong_engine(args, **kwargs):
            self.build_bundle(args, **kwargs)
            if 'battle' in args[-1]:
                path = Path(kwargs['env'][sync.STAGING_ROOT]) / 'battle-renderer/1.1.1/manifest.yaml'
                path.write_text(path.read_text().replace('engine_version: 1.1.1', 'engine_version: 1.1.0'))
        self.build.side_effect = wrong_engine
        with self.assertRaisesRegex(ValueError, '엔진 불일치'):
            sync.synchronize(self.frontend, True, rebuild=True)
        self.assertEqual(self.contents(), self.original)

    def test_manifest_drift_blocks_apply(self):
        path = self.vendors['battle'] / 'manifest.yaml'
        path.write_text(path.read_text() + '\n')
        with self.assertRaisesRegex(ValueError, '배포 잠금'):
            sync.synchronize(self.frontend, True)
        self.build.assert_not_called()

    def test_missing_module_cannot_replace_pin_with_changed_bundle(self):
        (self.vendors['field'] / 'town-renderer.mjs').unlink()
        def change_manifest(*args, **kwargs):
            self.build_bundle(*args, **kwargs)
            path = Path(kwargs['env'][sync.STAGING_ROOT]) / 'field-renderer/1.1.0/manifest.yaml'
            path.write_text(path.read_text() + '\n')
        self.build.side_effect = change_manifest
        before = self.contents()
        with self.assertRaisesRegex(ValueError, '고정 배포본'):
            sync.synchronize(self.frontend, True)
        self.assertEqual(self.contents(), before)

    def test_reconfirm_and_skip(self):
        self.sheets['one.animation.json']['anchor'] = 2
        with self.assertRaisesRegex(ValueError, '갱신 필요'):
            sync.synchronize(self.frontend)
        self.assertEqual(self.contents(), self.original)
        sync.synchronize(self.frontend, True)
        sync.synchronize(self.frontend, True)
        self.assertEqual(self.build.call_count, 2)
        for installer, _ in sync.RENDERERS.values():
            manifest = yaml.safe_load((installer.RENDERER_VENDOR_DIRECTORY / 'manifest.yaml').read_bytes())
            self.assertEqual(manifest['version'], '1.1.1')

    def test_missing_local_module_restores_pin(self):
        (self.frontend.parent / 'field/town-renderer.mjs').unlink()
        sync.synchronize(self.frontend, True)
        self.assertEqual(self.contents(), self.original)
        self.assertEqual(self.build.call_count, 2)

    def test_second_build_failure_restores_packages(self):
        self.sheets['new.animation.json'] = {'version': 'v1'}
        def fail_battle(args, **kwargs):
            if 'battle' in args[-1]:
                raise RuntimeError('battle')
            self.build_bundle(args, **kwargs)
        self.build.side_effect = fail_battle
        with self.assertRaisesRegex(RuntimeError, 'battle'):
            sync.synchronize(self.frontend, True)
        self.assertEqual(self.contents(), self.original)

    def test_changed_ledger_prevents_install(self):
        self.sheets['new.animation.json'] = {'version': 'v1'}
        def change_ledger(*args, **kwargs):
            self.build_bundle(*args, **kwargs)
            self.ledger.write_text('changed')
        self.build.side_effect = change_ledger
        with self.assertRaisesRegex(ValueError, '빌드 중 원장'):
            sync.synchronize(self.frontend, True)
        self.assertEqual(self.contents(), self.original)
        self.assertEqual(self.ledger.read_text(), 'changed')

    def test_partial_install_restored(self):
        self.sheets['new.animation.json'] = {'version': 'v1'}
        replace = sync.replace_bytes
        def fail_install(path, data):
            if path.name == 'battle-renderer.mjs':
                raise OSError('install')
            replace(path, data)
        with patch.object(sync, 'replace_bytes', side_effect=fail_install), self.assertRaisesRegex(OSError, 'install'):
            sync.synchronize(self.frontend, True)
        self.assertEqual(self.contents(), self.original)

    def test_tampered_local_bundle_rejected(self):
        (self.frontend.parent / 'field/town-renderer.mjs').write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError, '해시 불일치'):
            sync.synchronize(self.frontend, True)
        self.build.assert_not_called()

    def test_missing_module_prefers_verified_archive(self):
        sync.synchronize(self.frontend, True, rebuild=True)
        expected = self.contents()
        (self.vendors['battle'] / 'battle-renderer.mjs').unlink()
        self.build.reset_mock()
        sync.synchronize(self.frontend, True)
        self.build.assert_not_called()
        self.assertEqual(self.contents(), expected)

    def test_reserved_release_version_cannot_be_reused(self):
        archive = self.frontend / '.tmp/renderer-releases/previous'
        archive.mkdir(parents=True)
        (archive / sync.RELEASE_LOCK).write_text('{"version":"1.1.1"}')
        with self.assertRaisesRegex(ValueError, '이미 보관'):
            sync.synchronize(self.frontend, True, rebuild=True)
        self.build.assert_not_called()
        self.assertEqual(self.contents(), self.original)

    def test_adapter_change_advances_every_package_once(self):
        for kind, version in [('field', '1.1.1'), ('battle', '1.1.2')]:
            self.inputs['adapters_sha256'] = kind
            sync.synchronize(self.frontend, True)
            sync.synchronize(self.frontend, True)
            record = json.loads(self.lock.read_bytes())
            self.assertEqual(record['version'], version)
            self.assertEqual(record['inputs']['engine_version'], version)
            self.assertEqual(record['inputs']['surface_version'], version)
            self.assertEqual({b['version'] for b in record['bundles'].values()}, {version})
        self.assertEqual(self.build.call_count, 4)

    def test_concurrent_package_edit_is_preserved(self):
        guide = self.frontend / sync.candidate.FIELD_GUIDE

        def edit_guide(*args, **kwargs):
            self.build_bundle(*args, **kwargs)
            guide.write_text('concurrent edit')

        self.build.side_effect = edit_guide
        with self.assertRaisesRegex(ValueError, '게임 소스 변경'):
            sync.synchronize(self.frontend, True, rebuild=True)
        self.assertEqual(self.contents(), {**self.original, guide: b'concurrent edit'})

    def test_release_lock_failure_restores_both_bundles(self):
        replace = sync.replace_bytes

        def fail_lock(path, data):
            if path == self.lock:
                raise OSError('lock')
            replace(path, data)

        with patch.object(sync, 'replace_bytes', fail_lock), self.assertRaisesRegex(OSError, 'lock'):
            sync.synchronize(self.frontend, True, rebuild=True)
        self.assertEqual(self.contents(), self.original)

    def test_prebuilt_pair_validates_before_replacing_and_recovers(self):
        from workflow import renderer_release
        release = self.frontend / '.tmp'
        vendors = {name: installer.RENDERER_VENDOR_DIRECTORY for name, (installer, _) in sync.RENDERERS.items()}
        for name in vendors:
            self.bundle(name, release / f'{name}-renderer/1.1.0')
        field = vendors['field'] / 'field-renderer.mjs'
        battle = vendors['battle'] / 'battle-renderer.mjs'
        field.write_bytes(b'previous field')
        battle.write_bytes(b'previous battle')
        source = release / 'battle-renderer/1.1.0/battle-renderer.mjs'
        valid = source.read_bytes()
        with patch.object(renderer_release, 'VENDORS', vendors):
            source.write_bytes(b'corrupt')
            with self.assertRaisesRegex(ValueError, '해시 불일치'):
                renderer_release.install_release(release)
            self.assertEqual(field.read_bytes(), b'previous field')
            source.write_bytes(valid)
            replace = renderer_release.replace_file

            def fail_second(path, data):
                if path == battle:
                    raise OSError('battle')
                replace(path, data)

            with patch.object(renderer_release, 'replace_file', fail_second), self.assertRaises(OSError):
                renderer_release.install_release(release)
            self.assertEqual(field.read_bytes(), b'previous field')
            renderer_release.install_release(release)
            self.assertEqual(battle.read_bytes(), valid)
            self.assertEqual(field.read_bytes(), b'field-renderer.mjs')

"""실제 원장·배포 경로를 건드리지 않는 일괄 동기화 회귀 검사."""
import hashlib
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
        self.sheets = {'one.animation.json': {'version': 'v1', 'anchor': 1}}
        self.enterContext(patch.object(sync, 'read_sheets', return_value=self.sheets))
        self.build = self.enterContext(patch.object(sync.subprocess, 'run', side_effect=self.build_bundle))
        for name, (installer, _) in sync.RENDERERS.items():
            vendor = root / name
            self.enterContext(patch.object(installer, 'RENDERER_VENDOR_DIRECTORY', vendor))
            package = self.frontend / f'packages/{name}-renderer'
            package.mkdir(parents=True)
            (package / 'package.json').write_text('{"version": "1.0.9"}')
            if name == 'field':
                (package / 'field-renderer.mjs').write_text("FIELD_RENDERER_VERSION = '1.0.9'")
                (package / 'README.md').write_text('1.0.9')
            self.bundle(name, vendor)
        self.original = self.contents()

    def contents(self):
        return {p: p.read_bytes() for p in self.frontend.parent.rglob('*') if p.is_file() and '.tmp' not in p.parts
                and p != self.ledger}

    def bundle(self, name, directory):
        installer, module = sync.RENDERERS[name]
        directory.mkdir(parents=True, exist_ok=True)
        hashes = {}
        for filename in installer.RENDERER_EXPECTED_FILES:
            raw = ('var sheets = ' + json.dumps(self.sheets) if filename == module else filename).encode()
            (directory / filename).write_bytes(raw)
            hashes[filename] = hashlib.sha256(raw).hexdigest()
        package = f'packages/{name}-renderer'
        version = json.loads((self.frontend / package / 'package.json').read_bytes())['version']
        manifest = dict(package=f'@slime/{name}-renderer', version=version,
                        source_repository='slime-engine', source_path=f'src/{name}', engine_version='0.4.0',
                        adapter_repository='slime-frontend', adapter_path=package, files=hashes)
        (directory / 'manifest.yaml').write_text(yaml.safe_dump(manifest))

    def build_bundle(self, args, *, cwd, check):
        name = args[-1].split(':')[1].split('-')[0]
        version = json.loads((cwd / f'packages/{name}-renderer/package.json').read_bytes())['version']
        self.bundle(name, cwd / f'.tmp/{name}-renderer' / version)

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
            self.assertEqual(manifest['version'], '1.0.10')

    def test_missing_local_module_restores_pin(self):
        (self.frontend.parent / 'field/town-renderer.mjs').unlink()
        sync.synchronize(self.frontend, True)
        self.assertEqual(self.contents(), self.original)
        self.assertEqual(self.build.call_count, 1)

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

    def test_prebuilt_pair_validates_before_replacing_and_recovers(self):
        from workflow import renderer_release
        release = self.frontend / '.tmp'
        vendors = {name: installer.RENDERER_VENDOR_DIRECTORY for name, (installer, _) in sync.RENDERERS.items()}
        for name in vendors:
            self.bundle(name, release / f'{name}-renderer/1.0.9')
        field = vendors['field'] / 'field-renderer.mjs'
        battle = vendors['battle'] / 'battle-renderer.mjs'
        field.write_bytes(b'previous field')
        battle.write_bytes(b'previous battle')
        source = release / 'battle-renderer/1.0.9/battle-renderer.mjs'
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

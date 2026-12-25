"""전투 렌더러 배포본의 버전 및 무결성 확인."""
import hashlib
import json
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import yaml
from PIL import Image

from workflow import install_battle_renderer, install_field_renderer
from workflow.renderer_release import embedded_sheets
from workflow.common.actor_ledger import read_asset_bytes
from workflow.common.asset_registrations import SERVICE_ROOT
from workflow.common import management_setup


class BattleRendererBundleTest(unittest.TestCase):
    def test_installed_renderers_match_locked_animation_data(self):
        default_frontend_root = Path(__file__).resolve().parents[3] / 'slime-frontend'
        frontend_repository_root = Path(os.environ.get('FRONTEND_REPOSITORY_PATH', default_frontend_root))
        sprite_lock_path = frontend_repository_root / 'sprite-assets.lock.yaml'
        if not sprite_lock_path.exists() or not (SERVICE_ROOT / 'ledger/manifest.yaml').exists():
            self.skipTest('애니메이션 원장과 프런트엔드 잠금 파일이 필요합니다.')
        locked_animation_data = {}
        lock_entries = yaml.safe_load(sprite_lock_path.read_bytes())['files']
        image_hashes = {entry['source_path']: entry['sha256'] for entry in lock_entries
                        if entry['source_path'].endswith('.png')}
        for current_lock_entry in lock_entries:
            animation_source_path = current_lock_entry['source_path']
            if not animation_source_path.endswith('.animation.json'):
                continue
            current_animation_bytes = read_asset_bytes(SERVICE_ROOT / animation_source_path)
            self.assertEqual(hashlib.sha256(current_animation_bytes).hexdigest(), current_lock_entry['sha256'], animation_source_path)
            current_animation_data = json.loads(current_animation_bytes)
            self.assertIn(current_animation_data['version'], ('main', 'v1'), animation_source_path)
            image_path = animation_source_path.removesuffix('.animation.json') + '.png'
            self.assertIn(image_path, image_hashes)
            image_bytes = read_asset_bytes(SERVICE_ROOT / image_path, image_hashes[image_path])
            self.assertEqual(hashlib.sha256(image_bytes).hexdigest(), image_hashes[image_path], image_path)
            with Image.open(BytesIO(image_bytes)) as image:
                width, height = image.size
            sheet = current_animation_data['sheet']
            self.assertEqual((sheet['width'], sheet['height']), (width, height), image_path)
            for frame in current_animation_data['frames']:
                rect = frame['rect']
                self.assertTrue(
                    0 <= rect['x'] < rect['x'] + rect['width'] <= width
                    and 0 <= rect['y'] < rect['y'] + rect['height'] <= height,
                    f"{image_path} {frame['frameId']} {rect} / {width}x{height}",
                )
            locked_animation_data[animation_source_path] = current_animation_data
        self.assertTrue(locked_animation_data)
        for renderer_vendor_directory, renderer_module_name in (
            (install_field_renderer.RENDERER_VENDOR_DIRECTORY, 'town-renderer.mjs'),
            (install_battle_renderer.RENDERER_VENDOR_DIRECTORY, 'battle-renderer.mjs'),
        ):
            with self.subTest(renderer=renderer_module_name):
                renderer_manifest_data = yaml.safe_load((renderer_vendor_directory / 'manifest.yaml').read_bytes())
                renderer_package_path = frontend_repository_root / renderer_manifest_data['adapter_path'] / 'package.json'
                self.assertEqual(renderer_manifest_data['version'], json.loads(renderer_package_path.read_bytes())['version'])
                for current_module_name, expected_module_hash in renderer_manifest_data['files'].items():
                    self.assertEqual(hashlib.sha256((renderer_vendor_directory / current_module_name).read_bytes()).hexdigest(),
                                     expected_module_hash, current_module_name)
                embedded_animation_data = embedded_sheets((renderer_vendor_directory / renderer_module_name).read_text())
                self.assertSetEqual(set(embedded_animation_data), set(locked_animation_data))
                for animation_source_path, expected_animation_data in locked_animation_data.items():
                    with self.subTest(animation=animation_source_path):
                        self.assertEqual(embedded_animation_data[animation_source_path], expected_animation_data, animation_source_path)

    def test_renderer_setup_builds_and_installs_both_pinned_packages(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            current_root = Path(temporary_directory)
            for current_name, current_version in (('field', '2.3.4'), ('battle', '1.2.3')):
                current_package = current_root / 'packages' / f'{current_name}-renderer' / 'package.json'
                current_package.parent.mkdir(parents=True)
                current_package.write_text(json.dumps({'version': current_version}))
            with patch.dict(os.environ, {'FRONTEND_REPOSITORY_PATH': str(current_root)}), \
                    patch.object(management_setup, 'resolve_management_environment', return_value=current_root / 'venv'), \
                    patch.object(management_setup, 'run_logged_management_command') as current_commands:
                management_setup.prepare_management_renderer(object())
            current_arguments = [current_call.args[0] for current_call in current_commands.call_args_list]
            self.assertEqual([command[-1] for command in current_arguments[:-1]], ['build:field-renderer', 'build:battle-renderer'])
            self.assertEqual(Path(current_arguments[-1][1]).name, 'renderer_release.py')
            self.assertEqual(Path(current_arguments[-1][-1]), current_root / '.tmp')

    def test_prebuilt_release_needs_no_frontend(self):
        with patch.dict(os.environ, {'SLIME_RENDERER_RELEASE_PATH': '/release', 'FRONTEND_REPOSITORY_PATH':'/absent'}), \
                patch.object(management_setup, 'run_logged_management_command') as commands:
            management_setup.prepare_management_renderer(object())
        commands.assert_called_once()
        self.assertEqual(commands.call_args.args[0][-2:], ['--source', '/release'])

    def test_install_accepts_pinned_bundle_and_rejects_modified_bytes(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            current_root = Path(temporary_directory)
            current_source = current_root / 'source'
            current_vendor = current_root / 'vendor'
            current_source.mkdir()
            current_vendor.mkdir()
            current_bundle = b'export const renderer = 1;\n'
            current_manifest = {
                'package': '@slime/battle-renderer', 'version': '1.0.0',
                'source_repository': 'slime-engine', 'source_path': 'src/battle', 'engine_version': '0.4.0',
                'adapter_repository': 'slime-frontend', 'adapter_path': 'packages/battle-renderer',
                'files': {'battle-renderer.mjs': hashlib.sha256(current_bundle).hexdigest()},
            }
            for current_directory in (current_source, current_vendor):
                (current_directory / 'manifest.yaml').write_text(yaml.safe_dump(current_manifest))
            (current_source / 'battle-renderer.mjs').write_bytes(current_bundle)
            with patch.object(install_battle_renderer, 'RENDERER_VENDOR_DIRECTORY', current_vendor):
                install_battle_renderer.install_renderer_bundle(current_source)
                self.assertEqual((current_vendor / 'battle-renderer.mjs').read_bytes(), current_bundle)
                (current_source / 'battle-renderer.mjs').write_bytes(b'tampered')
                with self.assertRaisesRegex(ValueError, '해시 불일치'):
                    install_battle_renderer.install_renderer_bundle(current_source)
                self.assertEqual((current_vendor / 'battle-renderer.mjs').read_bytes(), current_bundle)

                (current_source / 'battle-renderer.mjs').write_bytes(current_bundle)
                (current_source / 'manifest.yaml').write_text(yaml.safe_dump({**current_manifest, 'version': '1.0.1'}))
                with self.assertRaisesRegex(ValueError, 'manifest가 채택된 버전'):
                    install_battle_renderer.install_renderer_bundle(current_source)
                self.assertEqual((current_vendor / 'battle-renderer.mjs').read_bytes(), current_bundle)



class SheetHeaderTests(unittest.TestCase):
    def test_coordinates_are_read_without_running_minified_code(self):
        data = '{"actor":{"x":5}}'
        for text in ('var sheets = '+data+';', 'const SLIME_RENDERER_SHEETS='+data+';\nthrow Error()'):
            self.assertEqual(embedded_sheets(text), json.loads(data))
        for invalid in ('{};', 'null;', data, data+';doSomething();'):
            with self.assertRaises(ValueError):
                embedded_sheets('const SLIME_RENDERER_SHEETS='+invalid)


if __name__ == '__main__':
    unittest.main()

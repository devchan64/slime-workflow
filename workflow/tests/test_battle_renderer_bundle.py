"""전투 렌더러 배포본의 버전 및 무결성 확인."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from workflow import install_battle_renderer
from workflow.common import management_setup


class BattleRendererBundleTest(unittest.TestCase):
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
            self.assertEqual([current_args[-1] for current_args in current_arguments[::2]], ['build:field-renderer', 'build:battle-renderer'])
            self.assertEqual([Path(current_args[1]).name for current_args in current_arguments[1::2]], ['install_field_renderer.py', 'install_battle_renderer.py'])
            self.assertEqual([Path(current_args[-1]).name for current_args in current_arguments[1::2]], ['2.3.4', '1.2.3'])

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
                'source_repository': 'slime-frontend', 'source_path': 'packages/battle-renderer',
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


if __name__ == '__main__':
    unittest.main()

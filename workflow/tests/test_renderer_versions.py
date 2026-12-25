"""실제 배포본을 수정하지 않고 렌더러 통합 점검을 검증한다."""
import base64
import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from workflow import renderer_release as release


class RendererVersionsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.frontend = self.root / 'frontend'
        self.archive = self.frontend / 'vendor/slime-engine-2.0.0.tgz'
        self.archive.parent.mkdir(parents=True)
        peers = {'phaser': '3.90.0'}
        metadata = json.dumps({'name': '@slime/engine', 'version': '2.0.0', 'peerDependencies': peers}).encode()
        with tarfile.open(self.archive, 'w:gz') as bundle:
            info = tarfile.TarInfo('package/package.json')
            info.size = len(metadata)
            bundle.addfile(info, io.BytesIO(metadata))
        path = 'file:vendor/slime-engine-2.0.0.tgz'
        game = {'dependencies': {'@slime/engine': path, **peers}}
        digest = base64.b64encode(hashlib.sha512(self.archive.read_bytes()).digest()).decode()
        packages = {'': game, 'node_modules/phaser': {'version': peers['phaser']},
                    'node_modules/@slime/engine': {'version': '2.0.0', 'resolved': path, 'peerDependencies': peers,
                                                   'integrity': 'sha512-' + digest}}
        (self.frontend / 'package.json').write_text(json.dumps(game))
        (self.frontend / 'package-lock.json').write_text(json.dumps({'packages': packages}))
        self.vendors = {kind: self.root / kind for kind in release.FILES}
        self.enterContext(patch.object(release, 'VENDORS', self.vendors))
        for name in ('field-surface', 'field-renderer', 'battle-renderer'):
            directory = self.frontend / 'packages' / name
            directory.mkdir(parents=True)
            (directory / 'package.json').write_text(json.dumps({
                'name': '@slime/' + name, 'version': '2.0.0', 'peerDependencies': peers}))
        for kind, vendor in self.vendors.items():
            vendor.mkdir()
            files = {}
            for name in release.FILES[kind]:
                (vendor / name).write_bytes(b'test')
                files[name] = hashlib.sha256(b'test').hexdigest()
            manifest = dict(package=f'@slime/{kind}-renderer', version='2.0.0', engine_version='2.0.0',
                            source_repository='slime-engine', source_path=f'src/{kind}', engine='Phaser 3.90.0',
                            adapter_repository='slime-frontend', adapter_path=f'packages/{kind}-renderer', files=files)
            (vendor / 'manifest.yaml').write_text(yaml.safe_dump(manifest))

        self.inputs = dict(engine_version='2.0.0', surface_version='2.0.0')
        self.enterContext(patch.object(release, 'release_inputs', return_value=self.inputs))
        self.lock = self.frontend / 'packages/renderer-release.lock.json'
        self.lock.write_text(json.dumps(release.release_record(self.inputs, self.vendors)))

    def test_matching_adapter_and_manifest_cannot_diverge_from_engine(self):
        package = self.frontend / 'packages/field-renderer/package.json'
        manifest = self.vendors['field'] / 'manifest.yaml'
        package.write_text(package.read_text().replace('2.0.0', '1.0.3'))
        manifest.write_text(manifest.read_text().replace('\nversion: 2.0.0', '\nversion: 1.0.3'))
        with self.assertRaisesRegex(ValueError, 'field 엔진 불일치'):
            release.check_versions(self.frontend)

    def test_surface_cannot_diverge_from_engine(self):
        surface = self.frontend / 'packages/field-surface/package.json'
        surface.write_text(surface.read_text().replace('2.0.0', '1.0.6'))
        with self.assertRaisesRegex(ValueError, '표면 엔진 불일치'):
            release.check_versions(self.frontend)

    def test_legacy_restore_requires_original_engine_and_hashes(self):
        for vendor in self.vendors.values():
            manifest = vendor / 'manifest.yaml'
            text = manifest.read_text().replace('engine_version: 2.0.0', 'engine_version: 0.7.2')
            manifest.write_text(text.replace('version: 2.0.0', 'version: 1.0.99'))
        for kind, vendor in self.vendors.items():
            release.read_bundle(kind, vendor, vendor)
        (self.vendors['battle'] / 'battle-renderer.mjs').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, '해시 불일치'):
            release.read_bundle('battle', self.vendors['battle'], self.vendors['battle'])

    def test_missing_lock_rejected(self):
        self.lock.unlink()
        with self.assertRaisesRegex(ValueError, '잠금 누락'):
            release.check_versions(self.frontend)

    def test_common_version_and_read_only_check(self):
        def snapshot():
            return {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        before = snapshot()
        release.check_versions(self.frontend)
        self.assertEqual(before, snapshot())

    def test_reports_version_and_hash_drift_together(self):
        path = self.vendors['field'] / 'manifest.yaml'
        path.write_text(path.read_text().replace('2.0.0', '1.0.0'))
        (self.vendors['battle'] / 'battle-renderer.mjs').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'field 엔진 불일치.*battle.*해시'):
            release.check_versions(self.frontend)

    def test_rejects_changed_engine_archive(self):
        self.archive.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'SHA-512'):
            release.check_versions(self.frontend)

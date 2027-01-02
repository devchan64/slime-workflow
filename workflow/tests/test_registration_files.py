"""등록 카탈로그 세대, 신규 이미지 및 일괄 파일 교체의 장애 경계."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import base64
import json
import os
import subprocess
import unittest

from PIL import Image
import yaml

from workflow.common import asset_registrations as registry
from workflow.common import registration_files as storage
from workflow.domains.map_assets import building_editor
from workflow.maintenance.resize_map_sprite_sources import resize_registered_sources


class RegistrationFileTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, SLIME_ASSETS_ROOT=str(self.root)))
        self.manifest = self.root/'ledger/manifest.yaml'
        self.manifest.parent.mkdir()
        self.manifest.write_bytes(b'A')
        self.marker = self.root/'.local/content-ledger/registration-pending.json'
        self.rows = []
        self.image = self.root/'assets/buildings/town-new-v1.png'
        self.image.parent.mkdir(parents=True)
        registry.catalog_snapshot.cache_clear()
        self.addCleanup(registry.catalog_snapshot.cache_clear)

    def test_read_only_catalog_skips_yaml_and_preserves_edit_bytes(self):
        self.rows.append(dict(managementId='test', path='assets/test.png', version='main',
                              sha256='b'*64, source=dict(label='테스트')))
        original = dict(schema_version=1, assets=self.rows)
        expected = yaml.dump(original, Dumper=yaml.CSafeDumper, allow_unicode=True, sort_keys=False).encode()
        with patch.object(registry.subprocess, 'run', return_value=self.response()) as reader:
            with patch.object(registry, '_editable_yaml', side_effect=AssertionError):
                raw, _ = registry.registration_catalog(self.root)
                self.assertEqual(json.loads(raw), original)
            self.assertEqual(registry.registration_bytes(self.root), expected)
            reader.assert_called_once()

    def test_aba_during_subprocess_cannot_acknowledge_unpublished_request(self):
        row = dict(managementId='new', version='v1', path='assets/audio/new.bin', sha256='a'*64, source={})
        request = dict(before=[], after=[row], manifest=sha256(b'A').hexdigest())
        with registry.registration_lock(self.root) as marker:
            registry.save_pending(marker, request)

        def read(*args, **kwargs):
            # 하위 프로세스는 B를 읽었지만 부모가 결과를 받기 전 이미 A로 돌아왔다.
            self.manifest.write_bytes(b'B')
            result = self.response()
            self.manifest.write_bytes(b'A')
            return result

        self.rows.append(row)
        with patch.object(registry.subprocess, 'run', side_effect=read), patch.object(registry, 'submit_registration') as send:
            with self.assertRaises(registry.RegistrationPending):
                registry.recover_registration(self.root)
            send.assert_not_called()
        self.assertTrue(self.marker.exists())
        self.assertEqual(registry.catalog_snapshot.cache_info().currsize, 0)
        self.rows.clear()
        with patch.object(registry.subprocess, 'run', return_value=self.response()) as reader, \
                patch.object(registry, 'submit_registration', side_effect=ConnectionError) as send:
            with self.assertRaises(registry.RegistrationPending):
                registry.recover_registration(self.root)
            reader.assert_called_once()
            send.assert_called_once_with(self.root, request)
        self.assertTrue(self.marker.exists())

    def response(self):
        return SimpleNamespace(stdout=json.dumps(dict(manifestHash=sha256(self.manifest.read_bytes()).hexdigest(),
            immutableImages=[], catalog=dict(schema_version=1, assets=self.rows))))

    def use_catalog(self):
        self.immutable = set()
        self.enterContext(patch.object(registry, 'registration_snapshot',
            side_effect=lambda root: (yaml.safe_dump(dict(schema_version=1, assets=self.rows)).encode(), self.immutable)))

    def building(self):
        self.use_catalog()
        png = Image.new('RGBA', (8, 8))
        png.putpixel((1, 1), (1, 2, 3, 255))
        stream = BytesIO()
        png.save(stream, format='PNG')
        self.enterContext(patch.object(building_editor, 'execute_content_api_request',
            side_effect=lambda method, *args: {'register':True} if method=='GET' else {'saved':True}))
        return dict(texture=self.image.stem, generation=1, requestId='register-test',
                    properties=dict(anchorX=0.5, anchorY=1), imageBase64=base64.b64encode(stream.getvalue()).decode())

    def test_existing_and_externally_replaced_building_are_preserved(self):
        request = self.building()
        self.image.write_bytes(b'existing')
        with self.assertRaisesRegex(ValueError, '이미 존재'):
            building_editor.execute_building_lifecycle(request, 'register')
        self.assertEqual(self.image.read_bytes(), b'existing')
        self.image.unlink()
        def replace(root, payload):
            external = root/'external'
            external.write_bytes(b'replaced')
            external.replace(self.image)
            raise subprocess.CalledProcessError(3, 'registration')
        with patch.object(registry, 'submit_registration', side_effect=replace):
            with self.assertRaisesRegex(RuntimeError, '외부 변경'):
                building_editor.execute_building_lifecycle(request, 'register')
        self.assertEqual(self.image.read_bytes(), b'replaced')
        self.assertFalse(self.marker.exists())

    def test_lost_building_ack_retains_png_and_retries_without_duplicate(self):
        request = self.building()
        with patch.object(registry, 'submit_registration', side_effect=TimeoutError):
            with self.assertRaises(registry.RegistrationPending):
                building_editor.execute_building_lifecycle(request, 'register')
        self.assertEqual(self.image.read_bytes(), base64.b64decode(request['imageBase64']))
        self.rows = json.loads(self.marker.read_bytes())['after']
        with patch.object(registry, 'submit_registration') as submit:
            self.assertTrue(building_editor.execute_building_lifecycle(request, 'register')['saved'])
            submit.assert_not_called()
        self.assertFalse(self.marker.exists())

    def prepare_batch(self):
        self.use_catalog()
        catalog = self.root/'assets/billboards/catalog.yaml'
        catalog.parent.mkdir()
        catalog.write_text('families: {}\nbillboards: []\n')
        paths = [self.image, self.image.with_name('town-other-v1.png')]
        locks = [self.root/name for name in ('sprite-assets.lock.yaml', 'map-assets.lock.yaml')]
        entries = []
        for path in paths:
            Image.new('RGBA', (800, 400)).save(path)
            digest = sha256(path.read_bytes()).hexdigest()
            source = path.relative_to(self.root).as_posix()
            self.rows.append(dict(managementId=path.stem, version='v1', path=source, source={},
                                  sha256=digest, width=800, height=400))
            entries.append(dict(path=source, source_path=source, sha256=digest))
        for lock in locks:
            lock.write_text(yaml.safe_dump(dict(schema_version=1, repository='slime-assets', files=entries)))
        return {path:path.read_bytes() for path in paths+locks}

    def test_last_lock_write_failure_restores_both_images_and_first_lock(self):
        originals = self.prepare_batch()
        install = storage.install_file
        def fail_last(path, before, after):
            if path.name == 'map-assets.lock.yaml':
                raise OSError('잠금 쓰기 실패')
            return install(path, before, after)
        with patch.object(storage, 'install_file', side_effect=fail_last), patch.object(registry, 'submit_registration') as send:
            with self.assertRaisesRegex(OSError, '잠금 쓰기 실패'):
                resize_registered_sources(self.root, self.root)
            send.assert_not_called()
        self.assertEqual(originals, {path:path.read_bytes() for path in originals})
        self.assertFalse(self.marker.exists())

    def test_stale_lock_blocks_entire_batch(self):
        originals = self.prepare_batch()
        lock = self.root/'map-assets.lock.yaml'
        data = yaml.safe_load(lock.read_bytes())
        data['files'][1]['sha256'] = 'f'*64
        lock.write_text(yaml.safe_dump(data))
        originals[lock] = lock.read_bytes()
        with self.assertRaisesRegex(ValueError, '잠금 해시 불일치'):
            resize_registered_sources(self.root, self.root)
        self.assertEqual(originals, {path:path.read_bytes() for path in originals})

    def test_batch_skips_immutable_image_and_updates_only_mutable_aliases(self):
        originals = self.prepare_batch()
        self.immutable.add(self.rows[0]['path'])
        def submit(root, request):
            self.assertEqual(request['before'], self.rows[1:])
            self.rows[1:] = request['after']
        with patch.object(registry, 'submit_registration', side_effect=submit) as send:
            resize_registered_sources(self.root, self.root)
            resize_registered_sources(self.root, self.root)
            send.assert_called_once()
        self.assertEqual(self.image.read_bytes(), originals[self.image])
        for name in ('sprite-assets.lock.yaml', 'map-assets.lock.yaml'):
            entries = yaml.safe_load((self.root/name).read_bytes())['files']
            for row, entry in zip(self.rows, entries, strict=True):
                self.assertEqual(row['sha256'], entry['sha256'])
                self.assertEqual(row['sha256'], sha256((self.root/row['path']).read_bytes()).hexdigest())

"""임시 에셋 저장소에서 전달 중단과 후속 편집의 경계를 확인한다."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from PIL import Image
import yaml

from workflow.common import asset_registrations as registry
from workflow.domains.map_assets import resize


class RegistrationRecoveryTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.manifest = self.root/'ledger/manifest.yaml'
        self.manifest.parent.mkdir()
        self.manifest.write_bytes(b'v1')
        self.marker = self.root/'.local/content-ledger/registration-pending.json'
        self.before = [dict(managementId=name, version='v1', path='assets/audio/'+name+'.bin',
                            sha256='a'*64, source={}) for name in ('one', 'two')]
        self.after = [dict(row, sha256='b'*64) for row in self.before]
        self.rows = self.before.copy()
        self.request = dict(before=self.before, after=self.after, manifest=sha256(b'v1').hexdigest())
        self.enterContext(patch.object(registry, 'registration_bytes', side_effect=self.catalog))
        with registry.registration_lock(self.root) as marker:
            registry.save_pending(marker, self.request)

    def catalog(self, root):
        return yaml.safe_dump(dict(schema_version=1, assets=self.rows), sort_keys=False).encode()

    def test_pending_request_blocks_resize_before_image_and_both_locks(self):
        image = self.root/'assets/billboards/sample.png'
        image.parent.mkdir(parents=True)
        Image.new('RGBA', (512, 256), (50, 100, 150, 128)).save(image)
        path = image.relative_to(self.root).as_posix()
        digest = sha256(image.read_bytes()).hexdigest()
        self.rows.append(dict(managementId='sample', version='v1', path=path,
                              sha256=digest, width=512, height=256, source={}))
        files = [image, self.marker]
        for name in ('sprite', 'map'):
            lock = self.root/(name+'-assets.lock.yaml')
            lock.write_text(yaml.safe_dump(dict(schema_version=1, repository='slime-assets',
                files=[dict(path='assets/test/a.png', source_path=path, sha256=digest)]), sort_keys=False))
            files.append(lock)
        previous = {path:path.read_bytes() for path in files}
        self.enterContext(patch.dict(os.environ, SLIME_ASSETS_ROOT=str(self.root), SLIME_FRONTEND_ROOT=str(self.root)))
        self.enterContext(patch.object(resize, 'RESIZE_STORAGE_DIRECTORY', self.root/'history'))
        with patch.object(registry, 'submit_registration', side_effect=ConnectionError) as submit:
            with self.assertRaises(registry.RegistrationPending):
                resize.resize_registered_image(dict(path=path, sha256=digest, size=128))
            submit.assert_called_once_with(self.root, self.request)
        self.assertEqual(previous, {path:path.read_bytes() for path in files})

    def test_retry_rebases_only_unchanged_targets_and_persists_before_send(self):
        other = dict(self.before[0], path='assets/audio/third.bin', managementId='third')
        self.rows.append(other)
        self.manifest.write_bytes(b'other generation')
        def submit(root, request):
            self.assertEqual(request, json.loads(self.marker.read_bytes()))
            self.assertEqual(request['manifest'], sha256(self.manifest.read_bytes()).hexdigest())
            self.rows[:2] = self.after
            raise TimeoutError('응답 유실')
        with patch.object(registry, 'submit_registration', side_effect=submit) as send:
            self.assertTrue(registry.recover_registration(self.root))
            self.assertFalse(registry.recover_registration(self.root))
            send.assert_called_once()
        self.assertEqual(self.rows, self.after + [other])

    def test_conflict_partial_or_moved_identity_preserves_pending(self):
        self.manifest.write_bytes(b'changed')
        original = self.marker.read_bytes()
        for row in (dict(self.before[0], name='conflict'), self.after[0],
                    dict(self.before[0], path='assets/audio/moved.bin')):
            self.rows[0] = row
            with self.subTest(row=row), patch.object(registry, 'submit_registration') as send:
                with self.assertRaisesRegex(registry.RegistrationConflict, 'one.bin'):
                    with registry.registration_edit(self.root):
                        self.fail('충돌 중 후속 편집 허용')
                send.assert_not_called()
                self.assertEqual(self.marker.read_bytes(), original)

    def test_manifest_race_defers_retry(self):
        def race(root):
            self.manifest.write_bytes(b'changed')
            return self.catalog(root)
        with patch.object(registry, 'registration_bytes', side_effect=race), patch.object(registry, 'submit_registration') as send:
            with self.assertRaisesRegex(registry.RegistrationPending, '세대'):
                registry.recover_registration(self.root)
            send.assert_not_called()
            self.assertEqual(json.loads(self.marker.read_bytes()), self.request)

    def test_concurrent_edit_waits_for_recovery_and_does_not_replay(self):
        sending, release, waiting, entered = Event(), Event(), Event(), Event()
        def submit(root, request):
            sending.set()
            if not release.wait(5):
                raise TimeoutError()
            self.rows[:] = self.after
        def edit():
            waiting.set()
            with registry.registration_edit(self.root):
                entered.set()
                self.assertFalse(self.marker.exists())
                self.assertEqual(self.rows, self.after)
        with patch.object(registry, 'submit_registration', side_effect=submit) as send, ThreadPoolExecutor(2) as pool:
            first = pool.submit(registry.recover_registration, self.root)
            self.assertTrue(sending.wait(3))
            second = pool.submit(edit)
            try:
                self.assertTrue(waiting.wait(3))
                self.assertFalse(entered.wait(0.1))
            finally:
                release.set()
            self.assertTrue(first.result(timeout=3))
            second.result(timeout=3)
            send.assert_called_once()

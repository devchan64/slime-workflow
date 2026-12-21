"""활성 자료와 불변 이력, 소비자 별칭을 구분하는 버전 검사."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from workflow.common.asset_version_audit import check_active_registrations, check_consumer_lock


class AssetVersionAuditTests(unittest.TestCase):
    def setUp(self):
        temporary_asset_directory = TemporaryDirectory()
        self.addCleanup(temporary_asset_directory.cleanup)
        self.asset_repository_root = Path(temporary_asset_directory.name).resolve()
        self.registered_source_path = 'assets/font-1.3.9.woff2'
        self.registered_asset_file = self.asset_repository_root / self.registered_source_path
        self.registered_asset_file.parent.mkdir()
        self.registered_asset_file.write_bytes(b'font')
        self.active_registration_entry = dict(path=self.registered_source_path, version='v1',
            sha256=sha256(b'font').hexdigest(), source={'upstream_version': '1.3.9'})
        self.consumer_lock_entry = dict(path='assets/font-v1.woff2', source_path=self.registered_source_path,
                                        sha256=self.active_registration_entry['sha256'])
        self.baseline_lock_data = dict(repository='slime-assets', schema_version=3, files=[self.consumer_lock_entry])

    def check_lock_entries(self, *consumer_lock_entries):
        validation_error_messages = []
        check_consumer_lock('ui-assets.lock.yaml', dict(self.baseline_lock_data, files=consumer_lock_entries),
                            self.baseline_lock_data, {self.registered_source_path: self.active_registration_entry},
                            validation_error_messages)
        return '\n'.join(validation_error_messages)

    def test_history_and_supplier_versions(self):
        validation_error_messages = []
        retired_registration_entry = dict(path='assets/old-v2.png', version='v2', source={'lifecycle_status':'retired'})
        active_registration_index = check_active_registrations(self.asset_repository_root,
            [retired_registration_entry, self.active_registration_entry], validation_error_messages)
        self.assertEqual(list(active_registration_index), [self.registered_source_path])
        self.assertEqual(validation_error_messages, [])
        self.assertEqual(self.check_lock_entries(self.consumer_lock_entry), '')

    def test_registration_version_and_digest(self):
        validation_error_messages = []
        self.registered_asset_file.write_bytes(b'changed')
        check_active_registrations(self.asset_repository_root,
            [dict(self.active_registration_entry, version='v1-r2')], validation_error_messages)
        self.assertEqual(len(validation_error_messages), 2)
        self.assertTrue(all(self.registered_source_path in message for message in validation_error_messages))

    def test_internal_animation_version(self):
        animation_document_bytes = b'{"version":"v2"}'
        (self.registered_asset_file.parent / 'idle-v1.animation.json').write_bytes(animation_document_bytes)
        validation_error_messages = []
        check_active_registrations(self.asset_repository_root, [dict(path='assets/idle-v1.animation.json',
            version='v1', sha256=sha256(animation_document_bytes).hexdigest())], validation_error_messages)
        self.assertIn('내부 버전', validation_error_messages[0])

    def test_lock_violation_locations(self):
        for changed_lock_fields, expected_error_text in [
            ({'path':'assets/font-v2.woff2'}, '확정 경로'),
            ({'path':'assets/font-v1-r1.woff2'}, '확정 경로'),
            ({'path':'assets/other-v1.woff2'}, '논리 경로 누락'),
            ({'source_path':'assets/unknown'}, '활성 등록 누락'),
            ({'source_path':'assets/../secret'}, '경로 이탈'),
            ({'version':'v2'}, '등록 버전'),
            ({'sha256':'0'*64}, 'SHA-256')]:
            with self.subTest(change=changed_lock_fields):
                validation_error_text = self.check_lock_entries(dict(self.consumer_lock_entry, **changed_lock_fields))
                self.assertIn('ui-assets.lock.yaml', validation_error_text)
                self.assertIn(expected_error_text, validation_error_text)
        self.assertIn('중복', self.check_lock_entries(self.consumer_lock_entry, self.consumer_lock_entry))

    def test_billboard_history_requires_matching_texture_and_source(self):
        previous_image_source = 'assets/billboards/tree-v1.png'
        immutable_image_digest = 'b'*64
        immutable_image_source = 'assets/billboards/versions/'+immutable_image_digest+'.png'
        logical_sprite_path = 'assets/structures/tree-v1.png'
        previous_registration_entry = dict(managementId='tree',version='v1',path=previous_image_source)
        source_registration_data = dict(billboardTextureKey='tree-v1',billboardImageVersion='source-sha256-'+immutable_image_digest,
                                        previousRegistrations=[previous_registration_entry])
        active_registration_entry = dict(managementId='tree',version='v1',path=immutable_image_source,
                                         sha256=immutable_image_digest,source=source_registration_data)
        for selected_texture_key, expected_error_count in [('tree-v1',0),('grass-v1',1)]:
            source_registration_data['billboardTextureKey'] = selected_texture_key
            validation_error_messages = []
            check_consumer_lock('slime-frontend/sprite-assets.lock.yaml',
                dict(repository='slime-assets',files=[dict(path=logical_sprite_path,source_path=immutable_image_source,
                                                          sha256=immutable_image_digest)]),
                dict(files=[dict(path=logical_sprite_path,source_path=previous_image_source)]),
                {immutable_image_source:active_registration_entry}, validation_error_messages)
            self.assertEqual(len(validation_error_messages),expected_error_count)

"""활성 자료와 불변 이력, 소비자 별칭을 구분하는 버전 검사."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from copy import deepcopy

from workflow.common.asset_version_audit import (
    check_active_registrations, check_asset_path, check_billboard_catalog, check_consumer_lock,
)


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

    def test_main_registration_and_candidate_paths(self):
        errors = []
        check_active_registrations(self.asset_repository_root, [dict(self.active_registration_entry, version='main')], errors)
        self.assertEqual(errors, [])
        for suffix in ('r1', 'r03', 'main-r1', 'v1-r2'):
            with self.assertRaises(ValueError):
                check_asset_path(f'assets/font-{suffix}.png')

    def check_lock_entries(self, *consumer_lock_entries):
        validation_error_messages = []
        check_consumer_lock('ui-assets.lock.yaml', dict(self.baseline_lock_data, files=list(consumer_lock_entries)),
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

    def test_nonfinal_paths_rejected_even_after_commit(self):
        for version in ('v1-edit-2026-01', 'v1.edit-id', 'v1.2', 'v1.02.3', 'v1_EDIT_2',
                        'v1r2', 'v1R2', 'v1r', 'v2r3', 'v1r02', 'v1rev2', 'v1test3', 'v1-r01',
                        'v1-r1', 'v1.r1', 'v1_r2', 'v1-test', 'v1-draft', 'v1-candidate-3'):
            with self.subTest(version=version):
                path = f'assets/tree-{version}.png'
                lock = dict(repository='slime-assets', files=[dict(self.consumer_lock_entry, path=path)])
                errors = []
                check_consumer_lock('ui-assets.lock.yaml', lock, lock,
                                    {self.registered_source_path: self.active_registration_entry}, errors)
                self.assertIn('확정 경로', str(errors))
                with self.assertRaisesRegex(ValueError, '확정 경로'):
                    check_asset_path(f'assets/{version}/tree.png')
        for path in ('tree-v1.png', 'tree-v1.animation.json', 'tree-v1-source.png', 'icon-v1-32.png',
                     'font-1.3.9.woff2', 'attack-v1/sheet.png', 'billboards/versions/'+'a'*64+'.png'):
            check_asset_path('assets/' + path)

    def test_billboard_history_requires_matching_texture_and_source(self):
        previous = dict(managementId='tree', version='v1', path='assets/billboards/tree-v1.png', sha256='a'*64)
        digest = 'b'*64
        immutable = 'assets/billboards/versions/'+digest+'.png'
        logical = 'assets/structures/tree-v1.png'
        baseline = dict(path=logical, source_path=previous['path'], sha256=previous['sha256'])
        registration = dict(managementId='tree', version='v1', path=immutable, sha256=digest,
                            source=dict(billboardTextureKey='tree-v1', billboardImageVersion='source-sha256-'+digest,
                                        previousRegistrations=[previous]))
        current = dict(repository='slime-assets', files=[dict(path=logical, source_path=immutable, sha256=digest)])

        def errors_for(entry=registration, prior=baseline):
            errors = []
            check_consumer_lock('slime-frontend/sprite-assets.lock.yaml', current,
                                dict(files=[prior]), {immutable:entry}, errors)
            return errors

        self.assertEqual(errors_for(), [])
        for field, value in [('managementId','wrong'), ('version','v2'), ('path','wrong'), ('sha256','c'*64)]:
            changed = deepcopy(registration)
            changed['source']['previousRegistrations'][0][field] = value
            with self.subTest(field=field):
                self.assertTrue(errors_for(changed))
        for field, value in [('billboardTextureKey','grass-v1'), ('billboardImageVersion','v1'),
                             ('previousRegistrations',[]), ('previousRegistrations',[None])]:
            changed = deepcopy(registration)
            changed['source'][field] = value
            self.assertTrue(errors_for(changed))
        self.assertTrue(errors_for(prior=dict(baseline, sha256='c'*64)))
        del baseline['sha256']
        self.assertTrue(errors_for())
        del previous['sha256']
        self.assertTrue(errors_for())

    def test_catalog_checks_consumer_pair_and_preserves_initial_db_version(self):
        digest = 'b'*64
        path = 'assets/billboards/versions/'+digest+'.png'
        image = dict(path=path, sha256=digest)
        registration = dict(image, managementId='tree', version='v1', source={'repository':'slime-workflow'})
        catalog = dict(billboards=[dict(texture_key='tree-v1', source_file=image,
                                       asset_ref=dict(management_id='tree', version='v1'))])
        entry = dict(path='assets/structures/tree-v1.png', source_path=path, sha256=digest)
        scenery = {'tree_v1':path}

        def errors_for(entries, textures):
            errors = []
            check_billboard_catalog(catalog, dict(files=entries), textures, {path:registration}, errors)
            return errors

        self.assertEqual(errors_for([entry], scenery), [])
        for entries, textures in [([], scenery), ([entry], {}), ([entry], {'tree_v1':'wrong'}),
                                  ([entry, entry], scenery), ([entry], dict(scenery, duplicate=path)),
                                  ([dict(entry, sha256='0'*64)], scenery),
                                  ([entry], dict(scenery, orphan='assets/billboards/orphan-v1.png'))]:
            with self.subTest(entries=entries, textures=textures):
                self.assertTrue(errors_for(entries, textures))
        registration['source']['billboardImageVersion'] = 'source-sha256-' + 'c'*64
        self.assertTrue(errors_for([entry], scenery))

    def test_committed_replacement_checks_preserved_original(self):
        original = self.asset_repository_root/'assets/buildings/tree-v1.png'
        original.parent.mkdir()
        original.write_bytes(b'original')
        digest = sha256(b'replacement').hexdigest()
        path = 'assets/billboards/versions/' + digest + '.png'
        active = self.asset_repository_root/path
        active.parent.mkdir(parents=True)
        active.write_bytes(b'replacement')
        previous = dict(managementId='tree', version='v1', path='assets/buildings/tree-v1.png',
                        sha256=sha256(original.read_bytes()).hexdigest())
        entry = dict(managementId='tree', version='v1', path=path, sha256=digest,
                     source=dict(billboardTextureKey='tree-v1', billboardImageVersion='source-sha256-'+digest,
                                 previousRegistrations=[previous]))
        errors = []
        check_active_registrations(self.asset_repository_root, [entry], errors)
        self.assertEqual(errors, [])
        previous['sha256'] = 'f'*64
        check_active_registrations(self.asset_repository_root, [entry], errors)
        self.assertIn('이전 빌보드 원본 SHA-256 불일치', str(errors))
        self.assertEqual(original.read_bytes(), b'original')

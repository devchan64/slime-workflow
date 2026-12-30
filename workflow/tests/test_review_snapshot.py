"""실시간 원장 교체와 스냅샷 캡처·소비의 경계를 임시 파일로 검증한다."""
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from workflow import build_frontend_review as builder
from workflow.domains.map_assets import source_consistency
from workflow.common import review_publication as publication
from workflow.common import review_snapshot as snapshot


REAL_INSPECTION = source_consistency.inspect_hermes_map_sources


class ReviewSnapshotTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.frontend = self.root / 'slime-frontend'
        self.frontend.mkdir()
        self.assets = self.root / 'slime-assets'
        self.storage = self.root / 'captures'
        self.enterContext(patch.object(snapshot, 'SNAPSHOT_DIRECTORY', self.storage))
        self.enterContext(patch.dict(os.environ, SLIME_ASSETS_ROOT=str(self.assets),
                                     SLIME_MAP_CONSUMER_LOCK=str(self.root / 'map-data.lock.yaml')))
        self.paths = publication.publication_paths(self.frontend)
        self.image = self.assets / 'assets/sprites/sample.png'
        self.policy = self.root / snapshot.TERRAIN_COST_DOCUMENT
        for path in (*self.paths, self.image, self.policy):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'A')
        self.image.write_bytes(b'a' * snapshot.CACHE_THRESHOLD)
        self.inspection = self.enterContext(patch.object(
            source_consistency, 'inspect_hermes_map_sources', return_value=dict(status='matched')
        ))
        self.select_generation()

    def select_generation(self):
        hashes = {str(path): sha256(path.read_bytes()).digest() for path in self.paths}
        self.generation = publication.publication_digest(self.paths, hashes)
        os.environ[publication.EXPECTED_PUBLICATION] = self.generation

    def capture(self):
        # 독립 테스트에서는 실제 Git 저장소 없이 추적 대상 목록만 제공한다.
        tracked = bytes(1).join(os.fsencode(path.name) for path in self.frontend.iterdir())
        self.enterContext(patch.object(snapshot.subprocess, 'run'))
        self.enterContext(patch.object(snapshot.subprocess, 'check_output', return_value=tracked))
        return snapshot.review_snapshot(self.frontend)

    def test_mixed_map_inputs_wait_before_snapshot_then_accept_synced_lock(self):
        relative = 'assets/maps/city_layouts/sample.yaml'
        source = self.assets / relative
        source.parent.mkdir(parents=True)
        source.write_bytes(b'new city')
        digest = sha256(source.read_bytes()).hexdigest()
        entry = dict(path=relative, sha256=sha256(b'old city').hexdigest())
        lock = dict(schema_version=1, repository='slime-assets', files=[entry])
        self.paths[1].write_text(json.dumps(lock))
        self.select_generation()
        self.inspection.side_effect = REAL_INSPECTION
        # 등록부 저장 형식만 격리하고 경로 집합과 SHA-256은 실제 사본에서 검사한다.
        self.enterContext(patch.object(source_consistency.RegistrationEdit, 'open',
                                       side_effect=lambda root: root / publication.MANIFEST_PATH))
        records = {relative: dict(sha256=digest)}
        self.enterContext(patch.object(source_consistency, 'load_registered_tiles',
                                       side_effect=lambda root: (root, records)))
        with patch('builtins.print') as log, self.assertRaisesRegex(publication.PublicationChanged, relative), self.capture():
            self.fail('이전 잠금으로 빌드를 시작했습니다.')
        log.assert_not_called()
        assets, copied_lock = self.inspection.call_args.args
        self.assertTrue(assets.is_relative_to(self.storage))
        self.assertFalse(copied_lock.exists())
        self.assertEqual(publication.publication_paths(self.frontend), self.paths)
        entry.update(sha256=digest)
        self.paths[1].write_text(json.dumps(lock))
        self.select_generation()
        # 잠금이 따라와도 등록부에 새 경로가 없으면 다음 발행까지 기다린다.
        registration = records.pop(relative)
        with self.assertRaisesRegex(publication.PublicationChanged, relative), self.capture():
            self.fail('미등록 맵을 포함한 빌드를 시작했습니다.')
        records[relative] = registration
        with self.capture() as frozen:
            self.assertTrue(frozen.exists())

    def test_direct_build_without_watcher_reports_mismatch(self):
        self.inspection.return_value = dict(status='mismatch', mismatched_paths=['sample.yaml'])
        with self.assertRaisesRegex(ValueError, 'sample.yaml'):
            builder.check_review_map_inputs()

    def test_unreadable_map_inputs_are_not_retried_as_publication(self):
        self.inspection.return_value = dict(status='unavailable', note='잠금 형식 오류')
        with self.assertRaisesRegex(ValueError, '잠금 형식 오류'), self.capture():
            self.fail('형식 오류를 무시했습니다.')

    def test_live_replacement_does_not_interrupt_render_or_final_publish(self):
        with self.capture() as frozen:
            original = snapshot.source_frontend(frozen)
            self.assertEqual(original, self.frontend)
            frozen_image = publication.asset_root(frozen) / 'assets/sprites/sample.png'
            self.assertFalse(frozen_image.samefile(self.image))
            for path in (*self.paths, self.image, self.policy):
                path.write_bytes(b'B')
            directory = self.assets / '.local/content-ledger'
            directory.mkdir(parents=True)
            with (directory / 'sprite-asset-update.lock').open('ab') as writer:
                fcntl.flock(writer, fcntl.LOCK_EX)
                with publication.checked_publication(frozen):
                    for path in publication.publication_paths(frozen):
                        self.assertEqual(path.read_bytes(), b'A')
                        self.assertEqual(path.stat().st_mode & 0o222, 0)
                    self.assertEqual(frozen_image.read_bytes(), b'a' * snapshot.CACHE_THRESHOLD)
                    self.assertEqual((frozen.parent / 'slime-server' / snapshot.TERRAIN_COST_DOCUMENT).read_bytes(), b'A')
        self.assertFalse(frozen.exists())
        self.assertEqual(publication.asset_root(self.frontend), self.assets)
        self.assertEqual(os.environ[publication.EXPECTED_PUBLICATION], self.generation)
        self.select_generation()
        with self.capture() as latest:
            self.assertEqual(publication.publication_paths(latest)[0].read_bytes(), b'B')
            self.assertEqual((publication.asset_root(latest) / 'assets/sprites/sample.png').read_bytes(), b'B')

    def test_capture_race_rejects_mixed_generation_and_cleans_up(self):
        copy = snapshot.copy_asset_inputs

        def replace_lock(*args):
            copy(*args)
            self.paths[1].write_bytes(b'B')

        with patch.object(snapshot, 'copy_asset_inputs', side_effect=replace_lock):
            with self.assertRaises(publication.PublicationChanged), self.capture():
                self.fail('혼합 세대를 빌드에 전달했습니다.')
        self.assertFalse(list(self.storage.glob(self.generation[:12] + '-*')))

    def test_snapshot_tampering_still_fails_and_restores_environment(self):
        with self.assertRaises(publication.PublicationChanged), self.capture() as frozen:
            lock = publication.publication_paths(frozen)[1]
            lock.unlink()
            lock.write_bytes(b'changed')
            publication.verify_publication(frozen)
        self.assertFalse(frozen.exists())
        self.assertEqual(publication.publication_paths(self.frontend), self.paths)

    def test_ui_reuse_requires_same_generation(self):
        live = self.root / 'live'
        for relative in [builder.SPRITE_INDEX, builder.MAP_DIRECTORY + '/' + builder.MAP_INDEX,
                         builder.MAP_DIRECTORY + '/' + builder.MAP_ENTRY, builder.REVIEW_LOG,
                         'animation-1/' + builder.ANCHOR_PAGE]:
            (live / relative).parent.mkdir(exist_ok=True, parents=True)
            (live / relative).touch()
        source = dict(frontendRepository=str(self.frontend), assets=[{}], pages=[dict(path='page')])
        with self.capture() as frozen:
            for digest in ('previous', self.generation):
                source['publicationDigest'] = digest
                (live / builder.SOURCE).write_text(json.dumps(source))
                self.assertEqual(builder.reusable_source(live, frozen) is not None, digest == self.generation)

    def test_external_asset_link_is_rejected(self):
        (self.assets / 'assets/link').symlink_to(self.paths[1])
        with self.assertRaisesRegex(ValueError, '외부 링크'), self.capture():
            self.fail('외부 원본을 그대로 연결했습니다.')

    def test_same_size_in_place_edit_never_changes_cached_snapshot(self):
        old = self.root / 'old'
        new = self.root / 'new'
        cache = self.root / 'cache'
        cache.mkdir()
        snapshot.copy_asset_inputs(self.assets, old, cache)
        previous = self.image.stat()
        self.image.write_bytes(b'b' * previous.st_size)
        os.utime(self.image, ns=(previous.st_atime_ns, previous.st_mtime_ns))
        snapshot.copy_asset_inputs(self.assets, new, cache)
        name = self.image.relative_to(self.assets)
        self.assertEqual((old / name).read_bytes(), b'a' * previous.st_size)
        self.assertEqual((new / name).read_bytes(), b'b' * previous.st_size)
        self.assertFalse((new / name).samefile(self.image))

    def test_corrupt_copy_is_rejected_even_if_original_never_changed(self):
        copy = snapshot.copy_frontend

        def mismatch(source, target):
            copy(source, target)
            lock = target / 'actor-ledger.lock.yaml'
            lock.unlink()
            lock.write_bytes(b'wrong generation')

        with patch.object(snapshot, 'copy_frontend', side_effect=mismatch):
            with self.assertRaises(publication.PublicationChanged), self.capture():
                self.fail('원본과 다른 복사본을 빌드에 전달했습니다.')
        self.assertEqual(publication.publication_paths(self.frontend), self.paths)

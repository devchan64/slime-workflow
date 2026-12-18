"""보존 경계와 최신 참조가 검토 목록에서 제외되는지 확인한다."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from scripts.review_tmp_usage import collect_review_candidates


class TemporaryReviewTests(unittest.TestCase):
    def test_review_excludes_recent_active_and_referenced_runs(self):
        with tempfile.TemporaryDirectory() as temporary_root_name:
            current_test_root = Path(temporary_root_name).resolve()
            workflow_repository_root = current_test_root/'slime-workflow'
            snapshot_bundle_root = workflow_repository_root/'.tmp/ui-review'
            frontend_bundle_root = current_test_root/'slime-frontend/.tmp'
            latest_review_record = {}
            expected_review_paths = set()
            for current_bundle_root, current_record_key in [(frontend_bundle_root, 'sourceBundle'), (snapshot_bundle_root, 'snapshotBundle')]:
                for current_run_index in range(5):
                    current_bundle_path = current_bundle_root/f'2026-01-01_00-00-0{current_run_index}-abcdef/ui-review'
                    current_bundle_path.mkdir(parents=True)
                    (current_bundle_path/'manifest.json').write_text('{"kind":"slime-ui-review","files":[{}]}')
                    (current_bundle_path.parent/'ui-review-source.json').write_text(json.dumps({'snapshotBundle':str(current_bundle_path)}))
                    for current_record_path in [current_bundle_path/'manifest.json', current_bundle_path.parent/'ui-review-source.json']:
                        os.utime(current_record_path, (100, 100 + current_run_index))
                    if current_run_index == 0:
                        latest_review_record[current_record_key] = str(current_bundle_path)
                    if current_run_index == 1:
                        expected_review_paths.add(current_bundle_path)
            latest_record_path = snapshot_bundle_root/'latest.json'
            latest_record_path.write_text(json.dumps(latest_review_record))
            for current_job_state in ['completed', 'running', 'failed']:
                current_job_path = workflow_repository_root/'.tmp/test/hermes-agent/jobs'/current_job_state
                current_job_path.mkdir(parents=True)
                (current_job_path/'status.json').write_text(json.dumps({
                    'status':current_job_state, 'exit_code':0, 'completed_at':'1970-01-01T00:00:00Z'}))
            completed_job_path = current_job_path.parent/'completed'
            self.assertFalse(list(collect_review_candidates(workflow_repository_root, 86400)))
            self.assertEqual({candidate_record_pair[1] for candidate_record_pair in collect_review_candidates(
                workflow_repository_root, 7 * 86400)}, expected_review_paths | {completed_job_path})
            latest_record_path.write_text('{}')
            self.assertEqual(list(collect_review_candidates(workflow_repository_root, 7 * 86400)),
                             [('Hermes 변경·재개 확인', completed_job_path)])


class AutomaticReviewCleanupTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        from scripts import cleanup_ui_reviews
        self.cleanup_review_cache = cleanup_ui_reviews.cleanup_review_cache
        current_temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(current_temp_directory.cleanup)
        self.current_test_root = Path(current_temp_directory.name).resolve()
        self.workflow_repository_root = self.current_test_root/'slime-workflow'
        self.snapshot_bundle_root = self.workflow_repository_root/'.tmp/ui-review'
        self.frontend_temporary_root = self.current_test_root/'slime-frontend/.tmp'
        self.current_pin_names = set()
        self.enterContext(patch.object(cleanup_ui_reviews, 'collect_bundle_pins', return_value=self.current_pin_names))
        self.current_bundle_pairs = [self.create_review_pair(current_run_index) for current_run_index in range(7)]
        self.latest_record_path = self.snapshot_bundle_root/'latest.json'
        self.latest_record_path.write_bytes((self.current_bundle_pairs[0][1].parent/'ui-review-source.json').read_bytes())

    def create_review_pair(self, current_run_index):
        import hashlib
        current_run_prefix = f'2026-01-01_00-00-0{current_run_index}-'
        current_source_hash = hashlib.sha256(current_run_prefix.encode()).hexdigest()
        current_source_path = self.frontend_temporary_root/(current_run_prefix+'abcdef')/'ui-review'
        current_snapshot_path = self.snapshot_bundle_root/(current_run_prefix+current_source_hash[:12])/'ui-review'
        for current_bundle_path in (current_source_path, current_snapshot_path):
            (current_bundle_path/'review').mkdir(parents=True)
            (current_bundle_path/'review/sample.html').write_text(current_run_prefix)
            (current_bundle_path/'manifest.json').write_text(json.dumps(dict(
                kind='slime-ui-review', schemaVersion=1, sourceCommit='a'*40, sourceDirty=False,
                createdAt='2026-01-01T00:00:00Z', pages=[dict(id='sample', label='Sample', path='review/sample.html')],
                files=[dict(path='review/sample.html', sha256=current_source_hash)])))
        (current_snapshot_path.parent/'ui-review-source.json').write_text(json.dumps(dict(
            sourceHash=current_source_hash, sourceRepository=str(self.frontend_temporary_root.parent),
            sourceBundle=str(current_source_path), snapshotBundle=str(current_snapshot_path))))
        for current_bundle_path in (current_source_path, current_snapshot_path):
            for current_file_path in (current_bundle_path.parent, *current_bundle_path.parent.rglob('*')):
                os.utime(current_file_path, (100, 100+current_run_index))
        return current_source_path, current_snapshot_path

    def test_only_old_verified_unreferenced_pairs_are_removed(self):
        self.current_pin_names.add(self.current_bundle_pairs[2][1].parent.name+'/ui-review')
        (self.current_bundle_pairs[3][1].parent/'.keep').touch()
        expected_review_paths = set(self.current_bundle_pairs[1])
        self.assertEqual(self.cleanup_review_cache(self.workflow_repository_root), expected_review_paths)
        self.assertTrue(all(current_bundle_path.exists() for current_bundle_path in expected_review_paths))
        self.assertEqual(self.cleanup_review_cache(self.workflow_repository_root, apply_cleanup=True), expected_review_paths)
        for current_bundle_pair in self.current_bundle_pairs:
            for current_bundle_path in current_bundle_pair:
                self.assertEqual(current_bundle_path.exists(), current_bundle_path not in expected_review_paths)
        self.assertFalse(self.cleanup_review_cache(self.workflow_repository_root, apply_cleanup=True))

    def test_shared_asset_survives_cleanup_of_another_bundle(self):
        import hashlib
        shared = None
        for bundle in (*self.current_bundle_pairs[1], *self.current_bundle_pairs[6]):
            asset = bundle/'assets/shared.js'
            asset.parent.mkdir()
            if shared is None:
                asset.write_bytes(b'shared')
                asset.chmod(0o444)
                shared = asset
            else:
                os.link(shared, asset)
            manifest = bundle/'manifest.json'
            record = json.loads(manifest.read_bytes())
            record['files'].append(dict(path='assets/shared.js', sha256=hashlib.sha256(b'shared').hexdigest()))
            manifest.write_text(json.dumps(record))
            for item in (asset, asset.parent, manifest, bundle):
                os.utime(item, (100, 100))
        removed = self.cleanup_review_cache(self.workflow_repository_root, apply_cleanup=True)
        self.assertTrue(set(self.current_bundle_pairs[1]) <= removed)
        for bundle in self.current_bundle_pairs[6]:
            self.assertEqual((bundle/'assets/shared.js').read_bytes(), b'shared')

    def test_mixed_modified_and_linked_bundles_protect_sources(self):
        current_changed_file = self.current_bundle_pairs[1][1]/'review/sample.html'
        current_changed_file.write_text('changed')
        os.utime(current_changed_file, (1, 1))
        (self.current_bundle_pairs[2][1]/'extra').write_text('preserve')
        (self.current_bundle_pairs[3][1]/'review/sample.html').unlink()
        (self.current_bundle_pairs[3][1]/'review/sample.html').symlink_to(current_changed_file)
        self.assertFalse(self.cleanup_review_cache(self.workflow_repository_root, apply_cleanup=True))
        self.assertTrue(current_changed_file.exists())

    def test_lock_and_bad_latest_block_cleanup(self):
        import fcntl
        with (self.snapshot_bundle_root/'.build.lock').open('a') as current_build_lock:
            fcntl.flock(current_build_lock, fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):
                self.cleanup_review_cache(self.workflow_repository_root, apply_cleanup=True)
        self.latest_record_path.write_text('{}')
        with self.assertRaises(KeyError):
            self.cleanup_review_cache(self.workflow_repository_root, apply_cleanup=True)
        self.assertTrue(all(current_bundle_path.exists() for current_bundle_pair in self.current_bundle_pairs
                            for current_bundle_path in current_bundle_pair))

    def test_recent_changes_and_keep_marker_preserve_both_copies(self):
        (self.current_bundle_pairs[1][1]/'manifest.json').touch()
        (self.current_bundle_pairs[2][1].parent/'.keep').touch()
        (self.current_bundle_pairs[3][1]/'review/sample.html').touch()
        self.assertFalse(self.cleanup_review_cache(self.workflow_repository_root, apply_cleanup=True))
        self.assertTrue(all(current_bundle_path.exists() for current_bundle_pair in self.current_bundle_pairs
                            for current_bundle_path in current_bundle_pair))

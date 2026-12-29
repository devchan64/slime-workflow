"""실제 파일 잠금과 임시 원장으로 리뷰 발행 경계를 확인한다."""
import fcntl
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from review import service
from workflow import build_frontend_review as builder
from workflow.common import review_publication as publication


class ReviewPublicationTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.frontend = self.root / 'frontend'
        self.frontend.mkdir()
        self.assets = self.root / 'slime-assets'
        env = patch.dict(os.environ, SLIME_ASSETS_ROOT=str(self.assets),
                         SLIME_MAP_CONSUMER_LOCK=str(self.root / 'consumer.yaml'))
        env.start()
        self.addCleanup(env.stop)
        self.paths = publication.publication_paths(self.frontend)
        self.manifest = self.paths[0]
        self.manifest.parent.mkdir(parents=True)
        self.manifest.write_text('A')
        snapshot = service.serve.snapshot_review_watch_paths(self.paths, digest_cache={})
        hashes = {path: digest for path, digest, _ in snapshot}
        os.environ[publication.EXPECTED_PUBLICATION] = publication.publication_digest(self.paths, hashes)

    def test_active_writer_defers_build_until_release(self):
        directory = self.assets / '.local/content-ledger'
        directory.mkdir(parents=True)
        with (directory / 'table-export.lock').open('wb') as writer:
            fcntl.flock(writer, fcntl.LOCK_EX)
            with self.assertRaises(publication.PublicationChanged):
                publication.verify_publication(self.frontend)

            def release_writer(_):
                fcntl.flock(writer, fcntl.LOCK_UN)

            with patch.object(service.time, 'sleep', side_effect=release_writer) as sleep, \
                    patch.object(service, 'build', side_effect=KeyboardInterrupt) as build, \
                    self.assertRaises(KeyboardInterrupt):
                service.watch(self.frontend, service.ReviewStatus())
            self.assertEqual(sleep.call_count, 2)
            self.assertFalse(build.call_args.kwargs['ui_only'])
            self.assertEqual(build.call_args.kwargs['expected_publication'],
                             os.environ[publication.EXPECTED_PUBLICATION])

    def test_child_rejects_changed_map_lock_before_npm(self):
        self.paths[1].write_text('new map generation')
        result = subprocess.run(
            [sys.executable, str(service.BUILD_SCRIPT), '--frontend-repo', str(self.frontend)],
            env={**os.environ, service.BUILD_ONLY: '1'}, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, os.EX_TEMPFAIL, result.stderr)
        self.assertIn('/review/publication-changed', result.stdout)
        self.assertNotIn('/asset-review-server/ui-build', result.stdout)

    def test_actor_lock_invalidates_bundle_and_publication(self):
        before = service.serve.calculate_frontend_review_source_hash(self.frontend)
        actor = self.frontend / 'actor-ledger.lock.yaml'
        actor.write_text('actor')
        self.assertNotEqual(before, service.serve.calculate_frontend_review_source_hash(self.frontend))
        with self.assertRaises(publication.PublicationChanged):
            publication.verify_publication(self.frontend)

    def test_change_during_render_preserves_live_review(self):
        live = self.root / '.tmp/manager-current'
        live.mkdir(parents=True)
        entry = live / 'preview.html'
        entry.write_text('previous')
        with patch.object(builder, 'WORKFLOW_REPO_ROOT', self.root), \
                patch.object(builder, '_render_frontend_review', side_effect=lambda *_: self.manifest.write_text('B')), \
                patch.object(builder, 'publish_review') as publish, self.assertRaises(publication.PublicationChanged):
            builder.build_frontend_review(self.frontend)
        publish.assert_not_called()
        self.assertEqual(entry.read_text(), 'previous')
        self.assertFalse(list(live.parent.glob('review-stage-*')))

    def test_interrupted_ui_build_retries_full_even_if_generation_reverts(self):
        ui = (('/tmp/frontend/src/app.ts', b'ui', 1),)
        snapshots = [(), ui, ui, ui, ui, ui, KeyboardInterrupt]
        with patch.object(service.serve, 'snapshot_review_watch_paths', side_effect=snapshots), \
                patch.object(service.time, 'sleep'), \
                patch.object(service, 'build', side_effect=[0, os.EX_TEMPFAIL, 0]) as build, \
                self.assertRaises(KeyboardInterrupt):
            service.watch(Path('/tmp/frontend'), service.ReviewStatus())
        self.assertEqual([call.kwargs['ui_only'] for call in build.call_args_list], [False, True, False])

    def test_npm_failure_only_defers_if_publication_changed(self):
        def failed_build(*args, **kwargs):
            self.manifest.write_text('B')
            return subprocess.CompletedProcess(args, 1, stdout='failed')

        with patch.object(service.serve.subprocess, 'run', side_effect=failed_build):
            with self.assertRaises(publication.PublicationChanged) as caught:
                service.serve.prepare_locked_review_bundle(self.frontend, self.root)
            self.assertIsInstance(caught.exception.__cause__, subprocess.CalledProcessError)
            self.manifest.write_text('A')
            with patch.object(service.serve.subprocess, 'run',
                              return_value=subprocess.CompletedProcess([], 1, stdout='failed')):
                with self.assertRaises(subprocess.CalledProcessError):
                    service.serve.prepare_locked_review_bundle(self.frontend, self.root)

    def test_map_read_error_preserves_original_diagnostic(self):
        def change_map():
            self.paths[1].write_text('B')
            raise ValueError('map mismatch')

        (self.assets / 'assets/ui').mkdir(parents=True)
        (self.frontend / 'package.json').touch()
        with patch.object(builder, 'WORKFLOW_REPO_ROOT', self.root), \
                patch.object(builder, 'check_review_map_inputs', side_effect=change_map), \
                self.assertRaises(publication.PublicationChanged) as caught:
            builder.build_frontend_review(self.frontend)
        self.assertEqual(str(caught.exception.__cause__), 'map mismatch')

    def test_interrupted_attempt_preserves_last_success(self):
        status = service.ReviewStatus()
        status.start()
        status.finish(0)
        previous = status.data['lastSuccess']
        status.start()
        status.finish(os.EX_TEMPFAIL)
        self.assertEqual(status.data['state'], 'waiting')
        self.assertEqual(status.data['lastSuccess'], previous)
        self.assertEqual(status.data['exitCode'], os.EX_TEMPFAIL)

    def test_publication_burst_resets_delay_but_ui_edits_do_not(self):
        first = ((str(self.manifest), b'A', 1),)
        second = ((str(self.manifest), b'B', 1),)
        ui = str(self.frontend / 'src/app.ts')
        snapshots = [(), first, first, second, second, second + ((ui, b'x', 1),),
                     second + ((ui, b'y', 1),), KeyboardInterrupt]
        attempts = []

        def record_attempt(*args, **kwargs):
            attempts.append((read.call_count, kwargs['ui_only']))
            return os.EX_TEMPFAIL if len(attempts) == 1 else 0

        with patch.object(service.serve, 'snapshot_review_watch_paths', side_effect=snapshots) as read, \
                patch.object(service.time, 'sleep'), patch.object(service, 'build', side_effect=record_attempt), \
                self.assertRaises(KeyboardInterrupt):
            service.watch(self.frontend, service.ReviewStatus())
        self.assertEqual(attempts, [(1, False), (7, False)])

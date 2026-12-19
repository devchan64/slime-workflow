"""연속 등록 시 전달 대기와 실제 복구 필요 상태를 구분한다."""
import fcntl
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from workflow.domains.character_animation.sprite_sheet_editor import hold_sprite_asset_update_lock


class SpritePublicationWaitTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.state = self.root / '.local/content-ledger'
        self.state.mkdir(parents=True)
        self.ready = self.state / 'sprite-ready.json'
        self.ready.touch()
        env = patch.dict(os.environ, SLIME_ASSETS_ROOT=str(self.root))
        env.start()
        self.addCleanup(env.stop)

    def test_worker_can_publish_between_attempts(self):
        def publish(seconds):
            with (self.state / 'sprite-asset-update.lock').open('a+b') as worker:
                fcntl.flock(worker, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.ready.unlink()
        with patch('time.sleep', side_effect=publish) as wait, hold_sprite_asset_update_lock() as root:
            self.assertEqual(root, self.root)
            wait.assert_called_once()
            with (self.state / 'sprite-asset-update.lock').open('a+b') as worker:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(worker, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_timeout_preserves_delivery(self):
        with patch('time.monotonic', side_effect=[0, 11]), self.assertRaisesRegex(ValueError, '반영 중'):
            with hold_sprite_asset_update_lock():
                self.fail()
        self.assertTrue(self.ready.exists())

    def test_incomplete_save_immediately_blocks_next_writer(self):
        (self.state / 'sprite-update-pending.json').touch()
        with patch('time.sleep') as wait, self.assertRaisesRegex(ValueError, '완료되지 않은'):
            with hold_sprite_asset_update_lock():
                self.fail()
        wait.assert_not_called()

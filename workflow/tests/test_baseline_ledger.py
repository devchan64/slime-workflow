"""워크플로우 전용 베이스라인의 복원과 변경 감지를 검증한다."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from workflow.common.baseline_ledger import baseline_digest, read_baselines, save_baseline, save_main_baseline, snapshot_path


class BaselineLedgerTests(unittest.TestCase):
    def test_snapshot_and_restore(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / 'baseline'
            path = 'player/default/sprite-sheets/idle.png'
            image = root / path
            image.parent.mkdir(parents=True)
            image.write_bytes(b'frame')
            metadata = {'layout': {'frame_count': 1}}
            coordinates = {'sha256': sha256(image.read_bytes()).hexdigest(), 'frames': [{}]}
            save_baseline(root, path, metadata, coordinates)
            ledger = snapshot_path(root, 'player-default')
            self.assertTrue(ledger.read_text().startswith('schema: 1\n'))
            inode = ledger.stat().st_ino
            original = baseline_digest(metadata, coordinates)
            save_baseline(root, path, metadata, coordinates, original)
            self.assertEqual(inode, ledger.stat().st_ino)
            metadata['description'] = '편집'
            save_baseline(root, path, metadata, coordinates, original)
            self.assertNotEqual(inode, ledger.stat().st_ino)
            with self.assertRaises(ValueError):
                save_baseline(root, path, metadata, coordinates, original)
            (root.parent / '.local/baseline/sheets.sqlite').unlink()
            self.assertEqual(read_baselines(root)[path][1:], (metadata, coordinates))
            original_text = ledger.read_text()
            for invalid in ['schema: 1', 'extra: true', 'schema: 2']:
                ledger.write_text(original_text + invalid + '\n')
                with self.assertRaises(ValueError):
                    read_baselines(root)
            ledger.write_text(original_text.replace('편집', '손상'))
            with self.assertRaises(ValueError):
                read_baselines(root)

    def test_saved_baseline_moves_to_main_without_overwriting_existing_file(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / 'baseline'
            path = 'player/default/sprite-sheets/slash-73frames-v1.png'
            target = path.replace('73frames-v1','1frames-main')
            image = root / path
            image.parent.mkdir(parents=True)
            image.write_bytes(b'frame')
            metadata = {'layout': {'frame_count': 1}}
            coordinates = {'sha256': sha256(image.read_bytes()).hexdigest(), 'frames': [{}]}
            save_baseline(root,path,metadata,coordinates)
            digest = baseline_digest(metadata,coordinates)
            (root/target).write_bytes(b'other')
            with self.assertRaises(ValueError):
                save_main_baseline(root,path,metadata,coordinates,digest)
            self.assertEqual((root/target).read_bytes(),b'other')
            (root/target).unlink()
            self.assertEqual(save_main_baseline(root,path,metadata,coordinates,digest),target)
            self.assertFalse(image.exists())
            self.assertEqual(list(read_baselines(root)),[target])
            self.assertEqual((root/target).read_bytes(),b'frame')

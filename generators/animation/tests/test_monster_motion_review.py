from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image

from generators.animation.monster_motion_review import inspect_motion


class MotionReviewTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.motion = dict(id='2026-12-27_08-00-00-12345678', frames=9, loop=True, first='idle', last='idle')
        self.job = self.root / self.motion['id']
        self.attempt = self.job / 'attempts' / ('a' * 32)
        self.attempt.mkdir(parents=True)
        hashes = []
        for index in range(9):
            path = self.attempt / f'output-{index:03}.png'
            Image.new('RGB', (8, 8), (index,) * 3).save(path)
            hashes.append(sha256(path.read_bytes()).hexdigest())
        for order in (1, 2):
            (self.job / f'reference-{order}.png').write_bytes((self.attempt / 'output-000.png').read_bytes())
        (self.job / 'request.json').write_text(json.dumps(dict(frames=9, reference_snapshots=[dict(sha256=hashes[0])]*2)))
        (self.job / 'status.json').write_text(json.dumps(dict(status='completed', attempt=self.attempt.name)))
        (self.job / 'current-attempt.json').write_text(json.dumps(dict(id=self.attempt.name)))
        (self.attempt / 'result.json').write_text(json.dumps(dict(attempt=self.attempt.name, fps=24, frames=9, output_sha256=hashes)))

    def review(self):
        return inspect_motion(self.root, self.motion, (8, 8), {})

    def test_boundary_only_for_loops(self):
        samples = self.review()['samples']
        self.assertEqual([s['sourceFrame'] for s in samples], [0, 4, 8])
        self.assertEqual([s['meanRgbChange'] for s in samples], [8, 4, 4])
        self.motion['loop'] = False
        self.assertIsNone(self.review()['samples'][0]['meanRgbChange'])

    def test_checks_even_unsampled_frames(self):
        (self.attempt / 'output-002.png').write_bytes(b'broken')
        with self.assertRaisesRegex(ValueError, '해시'):
            self.review()

    def test_unfinished_job_never_uses_old_output(self):
        (self.job / 'status.json').write_text(json.dumps(dict(status='queued')))
        self.assertNotIn('samples', self.review())

    def test_mismatched_attempt_rejected(self):
        (self.job / 'current-attempt.json').write_text(json.dumps(dict(id='b' * 32)))
        with self.assertRaisesRegex(ValueError, '회차'):
            self.review()

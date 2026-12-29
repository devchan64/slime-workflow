import unittest
from unittest.mock import patch

from generators.minimax_h3_image.preparation import ImagePreparationStage, ImagePreparationTimer


class ImagePreparationTests(unittest.TestCase):
    def test_monotonic_durations_are_per_job(self):
        with patch('time.monotonic', side_effect=[1, 3, 4, 4.5]):
            current_job_timer = ImagePreparationTimer()
            current_job_timer.begin_preparation_stage(ImagePreparationStage.CHECKSUM)
            current_job_timer.begin_preparation_stage(ImagePreparationStage.RUNTIME)
            current_job_timer.finish_preparation_stage()
            self.assertEqual(current_job_timer.completed_stage_seconds, {'checksum': 2, 'runtime': .5})
            self.assertEqual(ImagePreparationTimer().completed_stage_seconds, {})

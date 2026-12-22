import unittest
from types import SimpleNamespace

from workflow.generators.minimax_h3_ref2va.worker import use_video_only_decode


class VideoDecodeTest(unittest.TestCase):
    def test_workflow_preserves_denoising_and_video(self):
        blocks = dict.fromkeys(['denoise.after_denoise', 'decode.video', 'decode.audio'])
        use_video_only_decode(SimpleNamespace(_blocks=SimpleNamespace(sub_blocks=blocks)))
        self.assertEqual(list(blocks), ['denoise.after_denoise', 'decode.video'])

    def test_nested_decode(self):
        decode = SimpleNamespace(sub_blocks=dict.fromkeys(['video', 'audio']))
        use_video_only_decode(SimpleNamespace(_blocks=SimpleNamespace(sub_blocks={'decode': decode})))
        self.assertEqual(list(decode.sub_blocks), ['video'])

    def test_missing_video_leaves_graph_unchanged(self):
        blocks = {'decode.audio': None}
        with self.assertRaises(RuntimeError):
            use_video_only_decode(SimpleNamespace(_blocks=SimpleNamespace(sub_blocks=blocks)))
        self.assertIn('decode.audio', blocks)

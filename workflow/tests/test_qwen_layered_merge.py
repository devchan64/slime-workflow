import unittest

from PIL import Image, ImageDraw

from workflow.generators.qwen_image_layered.edge_merge import merge_source_edges


class LayeredMergeTest(unittest.TestCase):
    def test_preserve_alpha_and_blend_only_inside(self):
        source = Image.new('RGB', (32, 32), 'white')
        layer = Image.new('RGBA', source.size, (10, 10, 10, 4))
        ImageDraw.Draw(source).rectangle((8, 8, 23, 23), fill=(100, 100, 100))
        ImageDraw.Draw(layer).rectangle((8, 8, 23, 23), fill=(20, 20, 20, 210))
        layer.putpixel((7, 16), (30, 30, 30, 90))
        merged = merge_source_edges(source, layer)
        self.assertEqual(merged.getchannel('A').tobytes(), layer.getchannel('A').tobytes())
        self.assertEqual([merged.getpixel((x, 16))[0] for x in range(7, 12)],
                         [30, 20, 20, 60, 100])

    def test_empty_layer_skipped(self):
        self.assertIsNone(merge_source_edges(Image.new('RGB', (16, 16)), Image.new('RGBA', (16, 16))))

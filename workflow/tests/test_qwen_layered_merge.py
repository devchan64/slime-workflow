import unittest

from PIL import Image, ImageDraw

from workflow.generators.qwen_image_layered.edge_merge import clean_sprite_alpha, merge_source_edges


class LayeredMergeTest(unittest.TestCase):
    def test_clean_background_and_blend_only_inside(self):
        source = Image.new('RGB', (32, 32), 'white')
        layer = Image.new('RGBA', source.size, (10, 10, 10, 4))
        ImageDraw.Draw(source).rectangle((8, 8, 23, 23), fill=(100, 100, 100))
        ImageDraw.Draw(layer).rectangle((8, 8, 23, 23), fill=(20, 20, 20, 210))
        layer.putpixel((7, 16), (30, 30, 30, 90))
        merged = merge_source_edges(source, layer)
        self.assertEqual([merged.getpixel((x, 16))[3] for x in (0, 3, 6, 7, 8)], [0, 2, 4, 90, 210])
        self.assertEqual(layer.getpixel((0, 16))[3], 4)
        self.assertEqual([merged.getpixel((x, 16))[0] for x in range(7, 12)],
                         [30, 20, 20, 60, 100])

    def test_empty_layer_skipped(self):
        self.assertIsNone(merge_source_edges(Image.new('RGB', (16, 16)), Image.new('RGBA', (16, 16))))

    def test_enclosed_background_and_separate_component(self):
        layer = Image.new('RGBA', (80, 64), (90, 40, 10, 5))
        draw = ImageDraw.Draw(layer)
        draw.rectangle((10, 10, 54, 54), fill=(120, 80, 60, 255))
        draw.rectangle((16, 16, 48, 48), fill=(30, 50, 70, 12))
        draw.rectangle((68, 20, 72, 24), fill=(1, 2, 3, 255))
        layer.putpixel((31, 31), (80, 20, 30, 80))
        layer.putpixel((1, 1), (1, 2, 3, 255))
        report = {}
        result = clean_sprite_alpha(layer, report)
        self.assertEqual(result.convert('RGB').tobytes(), layer.convert('RGB').tobytes())
        self.assertEqual([result.getpixel(p)[3] for p in [(1, 1), (30, 30), (31, 31), (70, 22)]], [0, 0, 80, 255])
        self.assertEqual(report['remaining'], 0)
        self.assertGreater(report['interior_candidates'], 0)

import unittest

from PIL import Image

from workflow.common.image_texture import Direction, measure_texture


class ImageTextureTests(unittest.TestCase):
    def test_direction_and_uneven_zones(self):
        image = Image.new('L', (4, 2))
        image.putdata([0, 255, 0, 0] * 2)
        self.assertEqual(measure_texture(image, direction=Direction.VERTICAL)['mean'], 0)
        row = measure_texture(image, direction=Direction.HORIZONTAL)
        self.assertEqual(row['zones'], [255, 0, None])
        self.assertEqual(row['mean'], 170)
        both = measure_texture(image)
        self.assertEqual((both['pairs'], both['mean']), (10, 102))

    def test_alpha_requires_two_visible_neighbors(self):
        image = Image.new('RGBA', (3, 2))
        image.putpixel((0, 0), (255, 255, 255, 255))
        image.putpixel((0, 1), (0, 0, 0, 128))
        with self.assertRaisesRegex(ValueError, '이웃 픽셀'):
            measure_texture(image)
        result = measure_texture(image, min_alpha=128)
        self.assertEqual(result['zones'], [255, None, None])
        self.assertEqual(result['pairs'], 1)

    def test_invalid_parameters(self):
        image = Image.new('RGB', (12, 8))
        for area in [(0, 0, 2, 1), (0.9, 0, 0.5, 1), (0, 0, 0.01, 1)]:
            with self.subTest(area=area), self.assertRaises(ValueError):
                measure_texture(image, area)
        with self.assertRaises(ValueError):
            measure_texture(image, min_alpha=0)

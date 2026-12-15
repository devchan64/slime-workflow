import unittest
from PIL import Image, ImageDraw
from workflow.generators.qwen_image_layered.line_composite import combine_line_layer, restore_line_over_merged


class LineCompositeTests(unittest.TestCase):
    def test_detects_only_overlapping_dark_line_layer(self):
        base=Image.new('RGBA',(100,100)); ImageDraw.Draw(base).rectangle((25,15,75,90),fill=(140,70,40,255))
        line=Image.new('RGBA',(100,100)); ImageDraw.Draw(line).rectangle((30,20,70,85),outline=(0,0,0,255),width=2)
        background=Image.new('RGBA',(100,100),'white')
        result=combine_line_layer([background,base,line])
        self.assertIsNotNone(result)
        self.assertEqual(result[1:],(1,2))
        self.assertEqual(result[0].getpixel((30,20)),(0,0,0,255))

    def test_rejects_detached_or_ambiguous_line(self):
        base=Image.new('RGBA',(100,100)); ImageDraw.Draw(base).rectangle((25,15,75,90),fill=(140,70,40,255))
        line=Image.new('RGBA',(100,100)); ImageDraw.Draw(line).rectangle((0,0,20,20),outline=(0,0,0,255),width=2)
        self.assertIsNone(combine_line_layer([base,line]))
        line=Image.new('RGBA',(100,100)); ImageDraw.Draw(line).rectangle((30,20,70,85),outline=(0,0,0,255),width=2)
        self.assertIsNone(combine_line_layer([base,line,line]))

    def test_line_one_pixel_outside_base_is_detected(self):
        base=Image.new('RGBA',(100,100)); ImageDraw.Draw(base).rectangle((25,15,75,90),fill=(140,70,40,255))
        line=Image.new('RGBA',(100,100)); ImageDraw.Draw(line).rectangle((24,14,76,91),outline=(0,0,0,255),width=2)
        result=combine_line_layer([base,line])
        self.assertIsNotNone(result)
        self.assertEqual(result[1:],(0,1))

    def test_restores_line_without_expanding_cleaned_alpha(self):
        merged=Image.new('RGBA',(2,1));merged.putpixel((0,0),(200,150,100,255))
        line=Image.new('RGBA',(2,1),(0,0,0,255))
        result=restore_line_over_merged(merged,line)
        self.assertEqual(result.getpixel((0,0)),(0,0,0,255))
        self.assertEqual(result.getpixel((1,0))[3],0)

if __name__ == '__main__':
    unittest.main()

import unittest
from PIL import Image, ImageDraw
from workflow.generators.qwen_image_layered.line_composite import combine_line_layer, restore_line_over_merged, merge_line_candidate, restore_small_internal_holes


class LineCompositeTests(unittest.TestCase):
    def test_restores_small_enclosed_foreground_but_not_white_or_open_gaps(self):
        source=Image.new('RGB',(80,80),'white');ImageDraw.Draw(source).rectangle((10,10,69,69),fill=(180,90,60))
        layer=Image.new('RGBA',(80,80));draw=ImageDraw.Draw(layer);draw.rectangle((10,10,69,69),fill=(80,40,20,255))
        draw.rectangle((20,20,23,23),fill=(0,0,0,0));draw.rectangle((40,40,43,43),fill=(0,0,0,0));draw.rectangle((30,10,33,25),fill=(0,0,0,0))
        ImageDraw.Draw(source).rectangle((40,40,43,43),fill='white')
        result=restore_small_internal_holes(source,layer)
        self.assertEqual(result.getpixel((21,21)),(180,90,60,255))
        self.assertEqual(result.getpixel((41,41))[3],0)
        self.assertEqual(result.getpixel((31,20))[3],0)

    def test_final_source_merge_restores_inner_color_after_line_composite(self):
        source=Image.new('RGB',(100,100),'white')
        ImageDraw.Draw(source).rectangle((25,15,75,90),fill=(140,70,40))
        base=Image.new('RGBA',(100,100));ImageDraw.Draw(base).rectangle((25,15,75,90),fill=(140,70,40,255))
        line=Image.new('RGBA',(100,100));ImageDraw.Draw(line).rectangle((30,20,70,85),outline=(0,0,0,255),width=2)
        result=merge_line_candidate(source,[base,line])
        self.assertIsNotNone(result)
        self.assertEqual(result[0].getpixel((30,20))[:3],(140,70,40))
        self.assertEqual(result[1:],(0,1))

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

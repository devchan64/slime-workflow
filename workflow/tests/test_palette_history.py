import base64
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from workflow.common.management_gateway import execute_management_command, resolve_management_command
from workflow.domains.character_animation import palette_history


def encode_test_image(image_width_pixels, test_fill_color):
    image_byte_stream = BytesIO()
    Image.new('RGBA', (image_width_pixels, 2), test_fill_color).save(image_byte_stream, 'PNG')
    return base64.b64encode(image_byte_stream.getvalue()).decode('ascii')


class PaletteHistoryTests(unittest.TestCase):
    def setUp(self):
        self.history_root_path = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(palette_history, 'PALETTE_HISTORY_ROOT', self.history_root_path))
        self.save_payload_value = dict(
            source=encode_test_image(4, 'white'), before=encode_test_image(4, 'black'),
            result=encode_test_image(2, 'black'),
            settings=dict(name='test.png', width=1, height=2, columns=2, rows=1, optimize=True,
                          cleanup=False, palette=['000000'], sourcePalette=['000000'], processing={}))

    def run_palette_command(self, operation_command_name, command_payload_value):
        self.assertEqual(resolve_management_command('character-animation', operation_command_name,
            command_payload_value), ('POST', '/character-animation/' + operation_command_name.replace('-', '/')))
        return execute_management_command('character-animation', operation_command_name, command_payload_value)

    def test_palette_snapshot_roundtrip(self):
        first_saved_record = self.run_palette_command('palette-save', self.save_payload_value)
        second_saved_record = self.run_palette_command('palette-save', self.save_payload_value)
        self.assertNotEqual(first_saved_record['id'], second_saved_record['id'])
        self.assertEqual(len(self.run_palette_command('palette-history', {})['items']), 2)
        for image_field_name in ('source', 'before', 'result'):
            loaded_image_record = self.run_palette_command('palette-load', dict(
                id=first_saved_record['id'], image=image_field_name))
            self.assertEqual(loaded_image_record['png'], self.save_payload_value[image_field_name])

    def test_invalid_or_missing_snapshot_never_published(self):
        for invalid_image_fields in ({'before': 'bad-data'}, {'result': self.save_payload_value['source']},
                                     {'before': self.save_payload_value['result']}):
            with self.assertRaises(ValueError):
                self.run_palette_command('palette-save', self.save_payload_value | invalid_image_fields)
        self.assertFalse(list(self.history_root_path.iterdir()))
        with self.assertRaises(ValueError):
            self.run_palette_command('palette-load', {'id': '../', 'image': 'before'})
        with self.assertRaises(ValueError):
            self.run_palette_command('palette-load', {'id': 'invalid', 'image': '../source'})

    def test_resize_reuses_before_and_preserves_raw_source(self):
        first_saved_record = self.run_palette_command('palette-save', self.save_payload_value)
        resize_request_data = dict(id=first_saved_record['id'], width=1, height=1, cleanup=False)
        preview = self.run_palette_command('palette-resize', dict(resize_request_data, dryRun=True))
        self.assertNotIn('id', preview)
        self.assertEqual(len(self.run_palette_command('palette-history', {})['items']), 1)
        saved = self.run_palette_command('palette-resize', resize_request_data)
        self.assertEqual(preview['sha256'], saved['sha256'])
        self.assertEqual(saved['settings']['palette'], ['000000'])
        self.assertEqual(saved['settings']['processing']['parentId'], first_saved_record['id'])
        self.assertEqual(saved['settings']['cleanup'], False)
        for image in ('source', 'before'):
            snapshot = self.run_palette_command('palette-load', dict(id=saved['id'], image=image))
            self.assertEqual(snapshot['png'], self.save_payload_value[image])
        page = self.run_palette_command('palette-history', {'limit':1, 'offset':1})
        self.assertEqual((page['total'], len(page['items'])), (2, 1))

    def test_resize_rejects_invalid_inputs_before_save(self):
        valid = dict(png=self.save_payload_value['before'], width=1, height=1)
        for invalid in (dict(columns=3), dict(id='../'), dict(width=True), dict(height=0),
                        dict(dryRun='false'), dict(sourcePalette=['ZZZZZZ']), dict(path='/tmp/file')):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.run_palette_command('palette-resize', valid | invalid)
        self.assertFalse(list(self.history_root_path.iterdir()))

    def test_cli_palette_files_and_overwrite_protection(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from workflow.common.management_gateway import execute_gateway_arguments

        source = self.history_root_path / 'input.png'
        output = self.history_root_path / 'out.png'
        palette = self.history_root_path / 'out.hex'
        source.write_bytes(base64.b64decode(self.save_payload_value['before']))
        arguments = ['palette-resize','--input',str(source),'--width','1','--height','1',
                     '--columns','2','--no-cleanup','--no-optimize','--output',str(output),'--hex-output',str(palette)]
        with patch('workflow.common.management_gateway.execute_management_command',
                   side_effect=lambda service, command, payload, address:
                       execute_management_command(service, command, payload)), redirect_stdout(StringIO()):
            self.assertEqual(execute_gateway_arguments('character-animation', arguments), 0)
            with self.assertRaises(ValueError):
                execute_gateway_arguments('character-animation', arguments)
        with Image.open(output) as image:
            self.assertEqual(image.size, (2, 1))
        self.assertEqual(palette.read_text().splitlines(), ['000000'])
        records = self.run_palette_command('palette-history', {})['items']
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]['settings']['processing']['margin'], 2)
        self.assertFalse(records[0]['settings']['cleanup'])
        self.assertFalse(records[0]['settings']['optimize'])

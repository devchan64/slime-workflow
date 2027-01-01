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

    def test_fringe_preview_and_save_keep_original_grid_and_color(self):
        image = Image.new('RGBA', (6, 2), 'black')
        image.putpixel((0, 0), (17, 18, 19, 0))
        image.putpixel((1, 0), (240, 240, 240, 255))
        image.putpixel((2, 0), (255, 255, 255, 255))
        image.putpixel((3, 0), (0, 0, 0, 0))
        image.putpixel((4, 0), (240, 240, 240, 255))
        image.putpixel((3, 1), (255, 255, 255, 255))
        buffer = BytesIO()
        image.save(buffer, 'PNG')
        encoded = base64.b64encode(buffer.getvalue()).decode()
        settings = dict(self.save_payload_value['settings'], width=3, palette=['000000','F0F0F0','FFFFFF'])
        parent = self.run_palette_command('palette-save', dict(source=encoded, before=encoded,
                                                               result=encoded, settings=settings))
        payload = dict(id=parent['id'], fringe=dict(keepColors=['ffffff']), dryRun=True)
        preview = self.run_palette_command('palette-resize', payload)
        self.assertEqual(preview['verification'], dict(counts=[1,1], removed=2, outsideChanged=0))
        self.assertFalse(preview['saved'])
        self.assertEqual(len(list(self.history_root_path.iterdir())), 1)
        saved = self.run_palette_command('palette-resize', dict(payload, dryRun=False))
        self.assertEqual(preview['sha256'], saved['sha256'])
        self.assertNotEqual(saved['id'], parent['id'])
        self.assertEqual(self.run_palette_command('palette-load', dict(id=parent['id'],image='result'))['png'], encoded)
        updated = self.run_palette_command('palette-load', dict(id=saved['id'],image='result'))
        for x in (1,4):
            image.putpixel((x,0), (0,0,0,0))
        self.assertEqual(Image.open(BytesIO(base64.b64decode(updated['png']))).tobytes(), image.tobytes())
        no_change = self.run_palette_command('palette-resize', dict(payload,id=saved['id'],dryRun=False))
        self.assertFalse(no_change['saved'])
        self.assertEqual(len(list(self.history_root_path.iterdir())), 2)

    def test_fringe_rejects_invalid_inputs(self):
        for rules in (None, {'brightness': True}, {'maxChroma': 256}, {'keepColors':['#fff']}):
            with self.assertRaises(ValueError):
                self.run_palette_command('palette-resize',dict(id='invalid', fringe=rules, dryRun=True))

    def test_palette_reset_scope_and_confirmation(self):
        run = self.run_palette_command
        preview = lambda: run('palette-reset-preview', {})
        self.assertFalse(preview()['can_reset'])
        saved = run('palette-save', self.save_payload_value)['id']
        blocked = run('palette-save', self.save_payload_value)['id']
        extra = self.history_root_path / blocked / 'extra.txt'
        extra.write_text('keep')
        outside = self.history_root_path / 'other'
        outside.mkdir()
        request = dict(action='reset', expected_jobs=preview()['jobs'])
        for invalid in [{}, dict(request, action='delete'), dict(request, expected_jobs=[])]:
            with self.assertRaises(ValueError):
                run('palette-reset', invalid)
        run('palette-marker', dict(id=saved, marked=True))
        with self.assertRaises(ValueError):
            run('palette-reset', request)
        request['expected_jobs'] = preview()['jobs']
        run('palette-save', self.save_payload_value)
        with self.assertRaises(ValueError):
            run('palette-reset', request)
        targets = preview()
        self.assertEqual(targets['job_count'], 2)
        self.assertIn('마커 이력 1건', targets['notice'])
        self.assertEqual(targets['blocked_jobs'][0]['id'], blocked)
        result = run('palette-reset', dict(action='reset', expected_jobs=targets['jobs']))
        self.assertEqual(result['deleted_jobs'], 2)
        self.assertGreater(result['deleted_bytes'], 0)
        self.assertFalse(preview()['can_reset'])
        self.assertTrue(outside.is_dir())
        self.assertEqual(extra.read_text(), 'keep')
        self.assertTrue((extra.parent / 'result.png').is_file())

    def test_palette_history_marker(self):
        saved = self.run_palette_command('palette-save', self.save_payload_value)
        other = self.run_palette_command('palette-save', self.save_payload_value)
        for invalid in [dict(id=saved['id']), dict(id=saved['id'], marked=1), dict(id='../', marked=True)]:
            with self.assertRaises(ValueError):
                self.run_palette_command('palette-marker', invalid)
        for marked in (True, False):
            request = dict(id=saved['id'], marked=marked)
            self.assertEqual(self.run_palette_command('palette-marker', request), request)
            records = {row['id']: row for row in self.run_palette_command('palette-history', {})['items']}
            self.assertIs(records[saved['id']]['marked'], marked)
            self.assertNotIn('marked', records[other['id']])
            self.assertEqual(records[saved['id']]['settings'], saved['settings'])
        self.run_palette_command('palette-delete', dict(id=saved['id'], confirm=True))

    def test_palette_permanent_deletion(self):
        saved = self.run_palette_command('palette-save', self.save_payload_value)
        other = self.run_palette_command('palette-save', self.save_payload_value)
        request = dict(id=saved['id'], confirm=True)
        for invalid in [dict(id=saved['id']), dict(request, confirm=1), dict(request, id='../')]:
            with self.assertRaises(ValueError):
                self.run_palette_command('palette-delete', invalid)
        record_directory_path = self.history_root_path / saved['id']
        unexpected_file_path = record_directory_path / 'extra.txt'
        unexpected_file_path.touch()
        with self.assertRaises(ValueError):
            self.run_palette_command('palette-delete', request)
        unexpected_file_path.unlink()
        self.assertEqual(self.run_palette_command('palette-delete', request), {'deleted': saved['id']})
        self.assertFalse(record_directory_path.exists())
        self.assertEqual([row['id'] for row in self.run_palette_command('palette-history', {})['items']], [other['id']])
        with self.assertRaises(ValueError):
            self.run_palette_command('palette-load', dict(id=saved['id'], image='result'))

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

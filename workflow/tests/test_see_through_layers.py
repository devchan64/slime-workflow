import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image

from workflow.common.management_gateway import identify_management_command, resolve_management_command
from workflow.generators.see_through import layer_commands as commands


class LayerCommandsTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.job = '2026-12-18_11-15-55-40910e71'
        self.folder = root/self.job/'attempts'/('a'*32)
        self.folder.mkdir(parents=True)
        (root/self.job/'status.json').write_text(json.dumps(dict(status='completed', attempt='a'*32)))
        for name in ('reference-1.psd', 'reference-1_depth.psd'):
            (self.folder/name).write_bytes(b'8BPS')
        layers = [dict(name=name, x=0, y=0, width=4, height=5) for name in ('face', 'eye')]
        buffer = io.BytesIO()
        Image.new('RGBA', (1024, 1024), (20, 40, 80, 255)).save(buffer, 'PNG')
        for p in (patch.object(commands, 'JOBS', root),
                  patch.object(commands, 'read_preview', return_value={'layers': layers}),
                  patch.object(commands.subprocess, 'run', return_value=type('Result', (), {'stdout':buffer.getvalue()}))):
            p.start()
            self.addCleanup(p.stop)

    def call(self, action, **kwargs):
        cmd = 'layers-' + action
        payload = dict(id=self.job, **kwargs)
        method, path = resolve_management_command('see-through', cmd, payload)
        self.assertEqual(identify_management_command(path, method, payload), ('see-through', cmd, payload))
        return commands.execute_layers(cmd, payload)

    def test_review_save_reload(self):
        edit = dict(order=[1,2], manual=[2], visible=[1], strokes=[dict(points=[[1,2]],radius=3,value=-1)])
        preview = self.call('preview', edit=edit)
        self.assertFalse((self.folder/'output-000.png').exists())
        with self.assertRaises(ValueError):
            self.call('save', edit={}, review=preview['review'])
        saved = self.call('save', edit=edit, review=preview['review'])
        self.assertTrue(saved['verified'])
        self.assertEqual(saved['rgba_sha256'], preview['rgba_sha256'])
        current = self.call('inspect')
        for key in edit:
            self.assertEqual(current[key], edit[key])
        self.assertEqual((self.folder/'reference-1.psd').read_bytes(), b'8BPS')
        with self.assertRaises(ValueError):
            self.call('save', edit=edit, review=preview['review'])

    def test_path_round_trip_and_limits(self):
        path = dict(subtract=False, points=[[x,y]*3 for x,y in [(2,2),(4,2),(2,4)]])
        layer = dict(dx=-1, dy=3, white=False, feather=1, paths=[path])
        edit = dict(restores=[layer])
        preview = self.call('preview', edit=edit)
        self.assertEqual(preview['order'], [3,2,1])
        self.call('save', edit=edit, review=preview['review'])
        current = self.call('inspect')
        self.assertEqual(current['restores'], [layer])
        self.assertEqual(current['layers'][-1]['number'], 3)
        self.assertEqual(self.call('preview', edit={'restores':[]})['order'], [2,1])
        for bad in (dict(layer, dx=True), dict(layer, feather=33), dict(layer, paths=[]),
                    dict(layer, paths=[dict(path, subtract=True)]),
                    dict(layer, paths=[dict(path, points=[[1,2]]*3)])):
            with self.assertRaises(ValueError):
                self.call('preview', edit=dict(restores=[bad]))
        self.assertEqual(self.call('inspect')['restores'], [layer])

    def test_invalid_inputs(self):
        for edit in ({'visible':[]}, {'order':[1,1]}, {'manual':[True]}, {'visible':[0]}, {'png':'x'}):
            with self.assertRaises(ValueError):
                self.call('preview', edit=edit)
        with self.assertRaises(ValueError):
            commands.execute_layers('layers-inspect', {'id':'../bad'})
        (self.folder/'reference-1_depth.psd').unlink()
        with self.assertRaises(ValueError):
            self.call('inspect')

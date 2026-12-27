import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from generators.music.contracts import build_music_request, verify_music_request
from generators.music.examples import minimax_map_examples
from workflow.domains.music.generation import MusicGenerationManager
from workflow.domains.hermes_agent import audio_operations


class MiniMaxStemsTests(unittest.TestCase):
    def test_map_vocal_requests(self):
        import yaml
        original = Path(__file__).resolve().parents[2] / 'generators/music/heartmula/examples.yaml'
        originals = {row['id']: row['request'] for row in yaml.safe_load(original.read_text())['examples']}
        rows = minimax_map_examples()
        self.assertEqual(len({row['id'] for row in rows}),30)
        for row in rows:
            request = build_music_request('music-minimax',row['request'])
            self.assertEqual(verify_music_request('music-minimax',request),request)
            self.assertEqual(request['duration_seconds'],360)
            self.assertTrue(request['separate_mr'])
            for field in ('lyrics','seed'):
                self.assertEqual(request[field],originals[row['id']][field])

    def test_separation_opt_in(self):
        request = build_music_request('music-minimax',{'prompt':'test'})
        self.assertNotIn('separate_mr',request)
        for service, option in [('music-minimax',1),('music-heartmula',True)]:
            with self.assertRaises(ValueError):
                build_music_request(service,{'prompt':'test','lyrics':'test','separate_mr':option})

    def test_finished_stems_are_visible(self):
        service = 'music-minimax'
        manager = MusicGenerationManager(service)
        identifier = '2026-12-24_00-00-00-12345678'
        with TemporaryDirectory() as directory:
            manager.job_storage_root = Path(directory)
            root = Path(directory)/identifier
            attempt = 'a'*32
            output = root/'attempts'/attempt
            output.mkdir(parents=True)
            names = ['music','mr','vocals']
            for name in names:
                for suffix in ('.wav','.mp3'):
                    (output/(name+suffix)).touch()
            (root/'status.json').write_text(json.dumps({'status':'completed','attempt':attempt}))
            (root/'result.json').write_text(json.dumps({'format':'wav','attempt':attempt,
                'separation':{'device':'cuda'},'mp3_outputs':{name:{'filename':name+'.mp3'} for name in names}}))
            status = manager.execute_music_command('status',{'id':identifier})
            with patch.object(audio_operations,'execute_management_command',return_value=status),patch(
                    'workflow.domains.music.generation.MusicGenerationManager',return_value=manager):
                job = audio_operations.read_hermes_audio_source_job(service,identifier)
            self.assertEqual([track['label'] for track in job['tracks']],['원곡','MR','분리 보컬'])
            for name, track in zip(names,job['tracks']):
                for extension in ('wav','mp3'):
                    self.assertTrue(track[extension].endswith('/'+name+'.'+extension))

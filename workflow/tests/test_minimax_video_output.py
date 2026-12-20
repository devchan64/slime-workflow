import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from generators.minimax_h3.video_output import detach_audio_decoder, save_with_optional_audio, silent_request
from workflow.common.minimax_failure_guard import record_outcome


class OutputTests(unittest.TestCase):
    def test_decoder_is_deferred(self):
        audio = object()
        blocks = {'denoise': object(), 'decode.video': object(), 'decode.audio': audio}
        pipe = SimpleNamespace(_blocks=SimpleNamespace(sub_blocks=blocks))
        self.assertIs(detach_audio_decoder(pipe), audio)
        self.assertEqual(list(blocks), ['denoise', 'decode.video'])

    def test_skip_and_explicit_sound(self):
        sound = Mock()
        save = Mock(return_value=['hash'])
        for prompt in ('overall_soundscape: N/A\nnon_diegetic_music: N/A', 'Walk sprite'):
            self.assertEqual(save_with_optional_audio(None, [], {'prompt':prompt}, save, sound), (['hash'], 'skipped'))
        sound.assert_not_called()
        for prompt in ('non_diegetic_music: N/A', 'sprite\noverall_soundscape: footsteps',
                       'overall_soundscape: N/A\nnon_diegetic_music: piano'):
            self.assertFalse(silent_request({'prompt':prompt}))
        self.assertEqual(save_with_optional_audio(None, [], {'prompt':'dialogue'}, save, sound)[1], 'included')
        sound.assert_called_once()

    @patch('traceback.print_exc')
    def test_audio_failure_preserves_video(self, log):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / 'preview.mp4'
            def save(root, frames, rate):
                self.assertEqual(rate, 24)
                video.write_bytes(b'silent')
                return ['hash']
            def fail():
                self.assertEqual(video.read_bytes(), b'silent')
                raise RuntimeError('miopenStatusUnknownError')
            args = (Path(folder), [], {'prompt':'sound'}, save)
            self.assertEqual(save_with_optional_audio(*args, fail), (['hash'], 'fallback'))
            self.assertEqual(video.read_bytes(), b'silent')
            with self.assertRaises(InterruptedError):
                save_with_optional_audio(*args, Mock(side_effect=InterruptedError))
            with self.assertRaises(OSError):
                save_with_optional_audio(*args[:3], Mock(side_effect=OSError), fail)


class GuardTests(unittest.TestCase):
    def test_pause_is_scoped_to_waiting_service_and_resets(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            queue, jobs = root/'queue', root/'jobs'
            queue.mkdir()
            job = jobs/'job'
            for name, status in [('waiting','queued'), ('running','running'), ('other','queued'), ('cancel','queued')]:
                path = (root if name=='other' else jobs)/name
                path.mkdir(parents=True)
                (path/'status.json').write_text(json.dumps(dict(status=status)))
                (queue/(name+'.json')).write_text(json.dumps(dict(path=str(path))))
            (jobs/'cancel'/'cancel.request').touch()
            def fail(i, error='miopenStatusUnknownError'):
                attempt = f'{i:032x}'
                path = job/'attempts'/attempt
                path.mkdir(parents=True, exist_ok=True)
                (path/'error.json').write_text(json.dumps(dict(error=error)))
                record_outcome(queue,jobs,job,dict(status='failed',attempt=attempt))
            fail(1)
            fail(1)
            record_outcome(queue,jobs,job,dict(status='completed'))
            fail(2)
            fail(3,'different')
            fail(4)
            self.assertEqual(list(root.rglob('pause.request')), [])
            fail(5)
            self.assertEqual(list(root.rglob('pause.request')), [jobs/'waiting'/'pause.request'])

"""MR 분리 재개는 같은 요청과 같은 원곡에만 허용한다."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import wave

from generators.music.runtime import calculate_music_checksum
from generators.music.stem_recovery import restore_stem_source, save_stem_source
from workflow.common.generation_records import write_record_atomically


class StemRecoveryTests(TestCase):
    def test_reuse_original_or_stop_if_changed(self):
        with TemporaryDirectory() as directory:
            attempts = Path(directory) / 'attempts'
            source = attempts / ('a' * 32)
            target = attempts / ('b' * 32)
            source.mkdir(parents=True)
            target.mkdir()
            request = dict(prompt_sha256='test', seed=5412)
            self.assertIsNone(restore_stem_source(target, request))
            write_record_atomically(source / 'request.json', request)
            write_record_atomically(source / 'minimax-termination.json', dict(pipeline_status='completed'))
            with wave.open(str(source / 'music.wav'), 'wb') as audio:
                audio.setparams((2, 2, 44100, 0, 'NONE', ''))
                audio.writeframes(bytes(400))
            checksum = calculate_music_checksum(source / 'music.wav')
            save_stem_source(source, dict(attempt=source.name, output_sha256=checksum,
                                          sample_rate=44100, prompt_sha256='test'))
            result = restore_stem_source(target, request)
            self.assertEqual(result['restored_from_attempt'], source.name)
            self.assertEqual(result['attempt'], target.name)
            self.assertEqual(calculate_music_checksum(target / 'music.wav'), checksum)
            with self.assertRaisesRegex(ValueError, '요청 불일치'):
                restore_stem_source(target, dict(request, seed=5413))
            (source / 'music.wav').write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError, '해시 불일치'):
                restore_stem_source(target, request)

"""GPU 없이 MiniMax 단계 전환, 이전 시도 격리와 공용 추정 표본을 검사한다."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from generators.music.minimax_progress import MiniMaxTelemetryRecorder, legacy_denoise_progress
from generators.music.worker import collect_music_durations
from generators.music.runtime import calculate_music_checksum
from workflow.domains.music.generation import MusicGenerationManager


class MiniMaxProgressTests(TestCase):
    def test_current_attempt_progress_and_pipeline_restoration(self):
        with TemporaryDirectory() as directory:
            job = Path(directory)
            attempt = job / 'attempts' / ('a' * 32)
            attempt.mkdir(parents=True)
            (job / 'current-attempt.json').write_text(json.dumps({'id': attempt.name}))
            status = job / 'status.json'
            status.write_text('{"status":"running"}')
            manager = MusicGenerationManager('music-minimax')
            recorder = MiniMaxTelemetryRecorder(attempt, 1, [])
            recorder.current_run_state.update(attempt=attempt.name, generation_id=job.name)
            original = lambda total: SimpleNamespace(n=0, total=total)
            block = SimpleNamespace(progress_bar=original)
            core = SimpleNamespace(sub_blocks={'denoise': block})
            pipeline = SimpleNamespace(blocks=SimpleNamespace(sub_blocks={'denoise': core}))
            trace = {'sampled_audio_frames': 125, 'frame_rate': 25}
            with self.assertRaises(InterruptedError), recorder.observe_pipeline(pipeline, trace):
                recorder.save_generation_metrics()
                result = manager.read_music_status(job)
                self.assertEqual(result['metrics']['generated_audio_seconds'], 5)
                self.assertIsNone(result['estimate']['estimated_progress'])
                bar = block.progress_bar(total=960)
                bar.n = 257
                recorder.save_generation_metrics()
                result = manager.read_music_status(job)
                self.assertEqual(result['metrics']['worker_progress']['step'], 257)
                self.assertEqual(result['metrics']['step_total'], 960)
                self.assertEqual(result['estimate']['sample_count'], 0)
                bar.n = 960
                recorder.save_generation_metrics()
                result = manager.read_music_status(job)
                self.assertNotIn('worker_progress', result['metrics'])
                self.assertEqual(result['metrics']['stage'], 'decoding')
                raise InterruptedError()
            self.assertIs(block.progress_bar, original)
            status.write_text('{"status":"queued"}')
            self.assertNotIn('metrics', manager.read_music_status(job))

    def test_old_log_requires_heartbeat_from_this_attempt(self):
        log = ('2026-12-31T13:38:03+09:00/generation/inference step=0/1 elapsed=716s\n'
               '\r 27%|██ | 257/960 [02:03<05:25, 2.17it/s]'
               '2026-12-31T13:38:08+09:00/generation/inference step=0/1 elapsed=721s')
        self.assertEqual(legacy_denoise_progress(log, '2026-12-31T13:26:00+09:00')['step'], 257)
        self.assertIsNone(legacy_denoise_progress(log, '2026-12-31T13:38:05+09:00'))
        self.assertIsNone(legacy_denoise_progress(log, None))

    def test_compatible_lyrics_only_for_same_arrangement_and_gpu(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            attempt = root / 'one/attempts/a'
            attempt.mkdir(parents=True)
            checksum = calculate_music_checksum(Path(__file__).resolve().parents[2] / 'generators/music/runtime.py')
            request = dict(service='music-minimax', lyrics='[Verse]\n바람', separate_mr=True)
            (attempt / 'request.json').write_text(json.dumps(request))
            (attempt / 'metrics.json').write_text(json.dumps(dict(gpu_name='gpu',status='completed',elapsed_seconds=100)))
            (attempt / 'result.json').write_text(json.dumps(dict(runtime_sha256=checksum)))
            self.assertEqual(collect_music_durations(root, dict(request, lyrics='[Verse]\n하늘'), 'gpu'), [100])
            for changes in [dict(lyrics='[Verse]'), dict(lyrics='[Chorus]\n바람'), dict(separate_mr=False)]:
                self.assertEqual(collect_music_durations(root, dict(request, **changes), 'gpu'), [])
            self.assertEqual(collect_music_durations(root, request, 'other'), [])

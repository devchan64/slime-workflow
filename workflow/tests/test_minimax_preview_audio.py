"""생성기 런타임의 FFmpeg로 짧은 오디오와 병합한 최종 영상을 검사한다."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from generators.minimax_h3.contracts import PYTHON


class PreviewAudioDurationTests(unittest.TestCase):
    def test_short_audio_preserves_all_107_video_frames(self):
        try:
            import imageio_ffmpeg
        except ModuleNotFoundError:
            if Path(sys.executable) == PYTHON or not PYTHON.is_file():
                self.skipTest('영상 생성기 FFmpeg 런타임이 필요합니다.')
            subprocess.run([str(PYTHON), '-m', 'unittest', self.id()], check=True)
            return
        from generators.minimax_h3.worker import mux_preview_audio
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            def run_ffmpeg(*arguments):
                return subprocess.run([ffmpeg, '-v', 'error', *arguments],
                                      check=True, capture_output=True).stdout

            run_ffmpeg('-f', 'lavfi', '-i', 'color=size=32x32:rate=24',
                       '-frames:v', '107', '-c:v', 'libx264', str(root / 'preview.mp4'))
            run_ffmpeg('-f', 'lavfi', '-i', 'sine=duration=0.5:sample_rate=32000',
                       str(root / 'audio.wav'))
            mux_preview_audio(root, 107, 24)
            frames = run_ffmpeg('-i', str(root / 'preview.mp4'), '-map', '0:v:0',
                                '-f', 'framemd5', '-')
            self.assertEqual(sum(line.startswith(b'0,') for line in frames.splitlines()), 107)
            audio = run_ffmpeg('-i', str(root / 'preview.mp4'), '-map', '0:a:0',
                               '-ar', '32000', '-ac', '1', '-f', 's16le', '-')
            self.assertGreaterEqual(len(audio) // 2, round(107 / 24 * 32000) - 1)
            self.assertTrue(any(audio[:16000]))

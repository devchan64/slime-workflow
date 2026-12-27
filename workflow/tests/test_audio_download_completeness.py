import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from workflow.common import audio_model_download


class AudioDownloadCompletenessTests(unittest.TestCase):
    def test_retired_service_has_no_download_sources_or_receipt(self):
        service = 'music-unregistered'
        self.assertNotIn(service, audio_model_download.AUDIO_DOWNLOAD_PROFILES)
        self.assertFalse(audio_model_download.inspect_audio_download_files(service))
        with self.assertRaises(ValueError):
            audio_model_download.resolve_audio_download_sources(service)
        with self.assertRaises(ValueError):
            audio_model_download.resolve_audio_receipt_file(service, Path('.'), 'config.json')

    def test_dasheng_receipt_rejects_path_traversal(self):
        with TemporaryDirectory() as directory:
            for name in ('../outside', '/absolute', 'model/../outside'):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    audio_model_download.resolve_audio_receipt_file('sfx-dasheng-audiogen', Path(directory), name)

    def test_old_receipt_with_only_unrelated_file_is_not_ready(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            model = root/'.model'/'music'/'sfx-dasheng-audiogen'
            unrelated = model/'model'/'unrelated.txt'
            unrelated.parent.mkdir(parents=True)
            unrelated.write_text('not a model')
            info = unrelated.stat()
            sources = (('repo/model', 'a'*40, 'model'),)
            receipt = root/'.local/model-preparation/dasheng-model/files.json'
            receipt.parent.mkdir(parents=True)
            receipt.write_text(json.dumps({'sources': [list(source) for source in sources],
                                           'files': {'model/unrelated.txt': [info.st_size, info.st_mtime_ns, info.st_ctime_ns]}}))
            with patch.object(audio_model_download, 'WORKFLOW_ROOT_DIRECTORY', root), \
                 patch.object(audio_model_download, 'resolve_music_paths', return_value=(None, model, None)), \
                 patch.object(audio_model_download, 'resolve_audio_download_sources', return_value=sources):
                self.assertFalse(audio_model_download.inspect_audio_download_files('sfx-dasheng-audiogen'))
                from workflow.common.management_gateway import ManagementCommandGateway
                from workflow.tests.test_management_gateway import GatewayContractTest
                handler = GatewayContractTest().create_request_handler('/management/command',
                    {'service': 'sfx-dasheng-audiogen', 'command': 'download-model-status', 'payload': {}})
                with patch('workflow.common.model_prepare_process.inspect_registered_preparation', return_value='idle'):
                    self.assertTrue(ManagementCommandGateway({'sfx-dasheng-audiogen': Mock()}).handle(handler))
                self.assertFalse(json.loads(handler.wfile.getvalue())['ready'])

    def test_incomplete_offline_directory_does_not_create_ready_receipt(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            model = root/'.model'/'music'/'sfx-dasheng-audiogen'
            sources = (('repo/model', 'a'*40, 'model'),)
            def incomplete(**options):
                target = Path(options['local_dir'])
                target.mkdir(parents=True, exist_ok=True)
                (target/'unrelated.txt').write_text('not a model')
                return str(target)
            with patch.object(audio_model_download, 'WORKFLOW_ROOT_DIRECTORY', root), \
                 patch.object(audio_model_download, 'resolve_music_paths', return_value=(None, model, None)), \
                 patch.object(audio_model_download, 'resolve_audio_download_sources', return_value=sources), \
                 patch('workflow.common.model_huggingface_download.tracked_snapshot_download', side_effect=incomplete):
                with self.assertRaisesRegex(ValueError, '필수 모델 파일'):
                    audio_model_download.download_audio_model_files('sfx-dasheng-audiogen')
                self.assertFalse(audio_model_download.inspect_audio_download_files('sfx-dasheng-audiogen'))
            self.assertEqual((model/'model'/'unrelated.txt').read_text(), 'not a model')

    def test_empty_required_weight_does_not_create_ready_receipt(self):
        from workflow.common.model_offline_audio_check import REQUIRED
        with TemporaryDirectory() as directory:
            root = Path(directory)
            model = root/'.model'/'music'/'sfx-dasheng-audiogen'
            sources = (('repo/model', 'a'*40, 'model'),)
            def incomplete(**options):
                target = Path(options['local_dir'])
                target.mkdir(parents=True, exist_ok=True)
                for name in REQUIRED['sfx-dasheng-audiogen']['dasheng-audiogen']:
                    (target/name).write_bytes(b'' if name == 'model.safetensors' else b'fixture')
                return str(target)
            with patch.object(audio_model_download, 'WORKFLOW_ROOT_DIRECTORY', root), \
                 patch.object(audio_model_download, 'resolve_music_paths', return_value=(None, model, None)), \
                 patch.object(audio_model_download, 'resolve_audio_download_sources', return_value=sources), \
                 patch('workflow.common.model_huggingface_download.tracked_snapshot_download', side_effect=incomplete):
                with self.assertRaisesRegex(ValueError, 'model.safetensors'):
                    audio_model_download.download_audio_model_files('sfx-dasheng-audiogen')
                self.assertFalse(audio_model_download.inspect_audio_download_files('sfx-dasheng-audiogen'))
            self.assertEqual((model/'model'/'model.safetensors').stat().st_size, 0)


if __name__ == '__main__':
    unittest.main()

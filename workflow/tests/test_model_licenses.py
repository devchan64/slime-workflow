import copy
import hashlib
from pathlib import Path
import tempfile
import unittest

from workflow.common.model_catalog import validate_catalog
from workflow.common.model_licenses import inspect_model_licenses, prepare_model_licenses


class ModelLicenseTest(unittest.TestCase):
    def setUp(self):
        self.data = b'license text\n'
        self.catalog = {'schema_version': 1, 'components': [{
            'id': 'example', 'label': 'Example', 'kind': 'model', 'path': 'example',
            'services': ['example'], 'source': 'example/model', 'revision': 'a' * 40,
            'license_download': {'profiles': ['example'], 'files': [{
                'path': 'nested/LICENSE', 'size': len(self.data),
                'sha256': hashlib.sha256(self.data).hexdigest()}]}}]}

    def test_catalog_license_profiles_have_a_preparation_worker(self):
        from workflow.common.model_catalog import read_catalog
        from workflow.common.model_prepare_worker import MODEL_PREPARATION_PROFILES
        profiles = {profile for component in read_catalog()['components']
                    for profile in (component.get('license_download') or {}).get('profiles', [])}
        # Fun Control runs its own GPU-queue preparation worker.
        self.assertEqual(profiles - set(MODEL_PREPARATION_PROFILES), {'wan22-fun-control'})

    def test_wan_shared_files_use_the_later_matching_distribution_card(self):
        from generators.wan_fun.prepare import FUN_SHARED_MODEL_SOURCES
        from workflow.common.model_catalog import read_catalog
        from workflow.common.model_download_progress import matches_model_download
        components = {c['id']: c for c in read_catalog()['components']}
        for identifier, file_key, digest, profiles in (
            ('wan-umt5-fp16', 'encoder', '7b8850f1961e1cf8a77cca4c964a358d303f490833c6c087d0cff4b2f99db2af', {'wan22-fun-control', 'wan22-i2v-assets'}),
            ('wan-21-vae', 'vae', '2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b', {'wan22-fun-control', 'wan22-i2v-assets', 'wan-vace', 'wan22-vace-q8'}),
        ):
            with self.subTest(component=identifier):
                item = components[identifier]
                self.assertEqual(FUN_SHARED_MODEL_SOURCES[file_key][3], digest)
                self.assertEqual(set(item['license_download']['profiles']), profiles)
                self.assertEqual(item['license_download']['files'][0]['source']['revision'], 'd6258323e18f14c60d37899da97ca555f3118259')
        for service in ('wan22-fun-control', 'wan22-i2v-assets', 'wan22-vace'):
            self.assertTrue(matches_model_download(service, 'Comfy-Org/Wan-2.1/README.md'))

    def test_vace_q8_registers_its_shared_runtime_documents(self):
        from generators.wan_vace.contracts import VACE_MODEL_FILES, VACE_ENCODER_IDENTIFIER, VACE_ENCODER_REVISION
        from workflow.common.model_catalog import read_catalog
        components = {c['id']: c for c in read_catalog()['components']}
        self.assertEqual(VACE_MODEL_FILES['tokenizer'][2], 'e3909a67b780650b35cf529ac782ad2b6b26e6d1f849d3fbb6a872905f452458')
        source = components['wan-vace-assets']['license_download']['files'][0]['source']
        self.assertEqual((source['repository'], source['revision']), (VACE_ENCODER_IDENTIFIER, VACE_ENCODER_REVISION))
        for identifier in ('wan-vace-assets', 'umt5-xxl-encoder-bf16', 'umt5-xxl-tokenizer-vace', 'wan-21-vae'):
            self.assertIn('wan22-vace-q8', components[identifier]['license_download']['profiles'])

    def test_download_is_pinned_verified_and_reused(self):
        calls = []
        def download(**options):
            calls.append(options)
            path = Path(options['local_dir']) / options['filename']
            path.parent.mkdir(parents=True)
            path.write_bytes(self.data)
            return path
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'licenses'
            self.assertEqual(inspect_model_licenses('example', catalog=self.catalog, root=root), 'missing')
            self.assertEqual(inspect_model_licenses('other', catalog=self.catalog, root=root), 'undeclared')
            result = prepare_model_licenses('example', catalog=self.catalog, root=root, download=download)
            self.assertEqual(inspect_model_licenses('example', catalog=self.catalog, root=root), 'ready')
            self.assertEqual(Path(result[0]).read_bytes(), self.data)
            self.assertEqual(calls[0]['revision'], 'a' * 40)
            prepare_model_licenses('example', catalog=self.catalog, root=root, download=download)
            self.assertEqual(len(calls), 1)
            Path(result[0]).write_bytes(b'changed')
            self.assertEqual(inspect_model_licenses('example', catalog=self.catalog, root=root), 'invalid')
            with self.assertRaises(ValueError):
                prepare_model_licenses('example', catalog=self.catalog, root=root, download=download)
            self.assertEqual(Path(result[0]).read_bytes(), b'changed')

    def test_bad_download_and_path_escape_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            def download(**options):
                path = Path(options['local_dir']) / 'bad'
                path.write_bytes(b'bad')
                return path
            with self.assertRaises(ValueError):
                prepare_model_licenses('example', catalog=self.catalog, root=directory, download=download)
            self.assertFalse((Path(directory) / 'example/nested/LICENSE').exists())
            bad = copy.deepcopy(self.catalog)
            bad['components'][0]['license_download']['files'][0]['path'] = '../LICENSE'
            with self.assertRaises(ValueError):
                validate_catalog(bad)

    def test_symlink_destination_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'licenses'
            root.mkdir()
            (root / 'example').symlink_to(Path(directory), target_is_directory=True)
            self.assertEqual(inspect_model_licenses('example', catalog=self.catalog, root=root), 'invalid')
            with self.assertRaises(ValueError):
                prepare_model_licenses('example', catalog=self.catalog, root=root, download=lambda **kwargs: None)

    def test_symlink_above_license_root_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            destination = directory / 'destination'
            destination.mkdir()
            (directory / 'linked').symlink_to(destination, target_is_directory=True)
            root = directory / 'linked' / 'licenses'
            self.assertEqual(inspect_model_licenses('example', catalog=self.catalog, root=root), 'invalid')
            with self.assertRaises(ValueError):
                prepare_model_licenses('example', catalog=self.catalog, root=root, download=lambda **kwargs: None)
            self.assertFalse((destination / 'licenses').exists())

    def test_verified_installed_document_is_reused_without_network(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            installed = directory / 'models/example/nested/LICENSE'
            installed.parent.mkdir(parents=True)
            installed.write_bytes(self.data)
            def no_network(**options):
                self.fail('검증된 설치본이 있는데 다운로드했습니다')
            result = prepare_model_licenses('example', catalog=self.catalog, root=directory / 'licenses',
                                            model_root=directory / 'models', download=no_network)
            installed.write_bytes(b'edited')
            self.assertEqual(Path(result[0]).read_bytes(), self.data)

    def test_flux_prepared_model_can_prepare_only_licenses(self):
        from unittest.mock import patch
        from workflow.domains.image.flux_image_generation import FluxImageGenerationManager
        manager = FluxImageGenerationManager('flux-image')
        with patch.object(manager, 'inspect_flux_model_status', return_value={'generation_ready': True}), \
             patch('workflow.common.model_licenses.inspect_model_licenses', return_value='missing'), \
             patch('workflow.common.model_prepare_process.inspect_registered_preparation', return_value='idle'), \
             patch('workflow.common.model_prepare_process.start_registered_preparation', return_value={'preparation_status': 'running'}) as start:
            manager.start_flux_model_preparation()
        self.assertTrue(start.call_args.kwargs['licenses_only'])

    def test_official_license_source_is_bounded_and_verified(self):
        from io import BytesIO
        from unittest.mock import patch
        from workflow.common.model_download_records import observe_model_download_records, track_model_download
        catalog = copy.deepcopy(self.catalog)
        entry = catalog['components'][0]['license_download']['files'][0]
        entry['source_url'] = 'https://www.apache.org/licenses/LICENSE-2.0.txt'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch('workflow.common.model_licenses.urlopen', return_value=BytesIO(self.data)) as source, \
                 patch('workflow.common.model_licenses.track_model_download', side_effect=lambda name: track_model_download(name, root / 'records')):
                prepare_model_licenses('example', catalog=catalog, root=root / 'licenses',
                                       model_root=root / 'missing', download=lambda **kwargs: self.fail('Hub 호출'))
            source.assert_called_once_with(entry['source_url'], timeout=30)
            record = observe_model_download_records(root / 'records')[0]
            self.assertEqual((record['model'], record['status'], record['bytes']), ('licenses/example/example/nested/LICENSE', 'completed', len(self.data)))
            with patch('workflow.common.model_licenses.urlopen', return_value=BytesIO(b'wrong')), \
                 patch('workflow.common.model_licenses.track_model_download', side_effect=lambda name: track_model_download(name, root / 'failed-records')):
                with self.assertRaises(ValueError):
                    prepare_model_licenses('example', catalog=catalog, root=root / 'other', model_root=root / 'missing')
            self.assertEqual(observe_model_download_records(root / 'failed-records')[0]['status'], 'failed')
        entry['source_url'] = 'https://example.com/license'
        with self.assertRaises(ValueError):
            validate_catalog(catalog)

    def test_failed_publication_marks_document_download_failed(self):
        from io import BytesIO
        from unittest.mock import patch
        from workflow.common.model_download_records import observe_model_download_records, track_model_download
        catalog = copy.deepcopy(self.catalog)
        catalog['components'][0]['license_download']['files'][0]['source_url'] = 'https://www.apache.org/licenses/LICENSE-2.0.txt'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch('workflow.common.model_licenses.urlopen', return_value=BytesIO(self.data)), \
                 patch('workflow.common.model_licenses.track_model_download', side_effect=lambda name: track_model_download(name, root / 'records')), \
                 patch('workflow.common.model_licenses.os.link', side_effect=OSError('저장 실패')):
                with self.assertRaises(OSError):
                    prepare_model_licenses('example', catalog=catalog, root=root / 'licenses', model_root=root / 'missing')
            self.assertEqual(observe_model_download_records(root / 'records')[0]['status'], 'failed')
            self.assertFalse((root / 'licenses/example/nested/LICENSE').exists())

    def test_external_git_document_requires_immutable_safe_source(self):
        from workflow.common.model_catalog import valid_license_source_url
        prefix = 'https://raw.githubusercontent.com/owner/repository/'
        self.assertTrue(valid_license_source_url(prefix + 'a' * 40 + '/docs/LICENSE.txt'))
        for invalid in (prefix + 'main/LICENSE', prefix + 'a' * 40 + '/../LICENSE',
                        prefix + 'a' * 40 + '/LICENSE?download=1', 'http://raw.githubusercontent.com/owner/repository/' + 'a' * 40 + '/LICENSE'):
            self.assertFalse(valid_license_source_url(invalid))

    def test_existing_audio_model_starts_license_only(self):
        import json
        from unittest.mock import Mock, patch
        from workflow.common.management_gateway import ManagementCommandGateway
        from workflow.tests.test_management_gateway import GatewayContractTest
        gateway = ManagementCommandGateway({'sfx-dasheng-audiogen': Mock()})
        handler = GatewayContractTest().create_request_handler('/management/command', {
            'service': 'sfx-dasheng-audiogen', 'command': 'download-model', 'payload': {}})
        with patch('workflow.domains.music.generation.MusicGenerationManager'), \
             patch('workflow.common.audio_model_download.inspect_audio_download_files', return_value=True), \
             patch('workflow.common.model_licenses.inspect_model_licenses', return_value='missing'), \
             patch('workflow.common.model_prepare_process.inspect_registered_preparation', return_value='idle'), \
             patch('workflow.common.model_prepare_process.start_registered_preparation', return_value={'preparation_status': 'running'}) as start:
            self.assertTrue(gateway.handle(handler))
        self.assertTrue(start.call_args.kwargs['licenses_only'])
        result = json.loads(handler.wfile.getvalue())
        self.assertFalse(result['ready'])
        self.assertTrue(result['generation_ready'])
        self.assertEqual(result['license_status'], 'missing')

    def test_installed_gateway_models_request_only_missing_licenses(self):
        import json
        from unittest.mock import Mock, patch
        from workflow.common.management_gateway import ManagementCommandGateway
        from workflow.tests.test_management_gateway import GatewayContractTest
        for service, inspector in (
            ('wan22-fighting-lora', 'generators.wan_vace.fighting_lora.inspect_fighting_lora'),
            ('wan22-vace-lightning', 'generators.wan_vace.lightning_lora.inspect_lightning_loras'),
            ('wan22-animate2-lightx2v', 'generators.wan_animate2.lightx2v_assets.inspect_lightx2v'),
        ):
            with self.subTest(service=service):
                gateway = ManagementCommandGateway({service: Mock()})
                handler = GatewayContractTest().create_request_handler('/management/command', {
                    'service': service, 'command': 'prepare', 'payload': {'action': 'prepare'}})
                with patch(inspector, return_value=True), \
                     patch('workflow.common.model_licenses.inspect_model_licenses', return_value='missing'), \
                     patch('workflow.common.model_prepare_process.inspect_registered_preparation_strict', return_value='idle'), \
                     patch('workflow.common.model_prepare_process.start_registered_preparation', return_value={'preparation_status': 'running'}) as start:
                    self.assertTrue(gateway.handle(handler))
                self.assertTrue(start.call_args.kwargs['licenses_only'])
                result = json.loads(handler.wfile.getvalue())
                self.assertFalse(result['ready'])
                self.assertTrue(result['model_files_ready'])
                self.assertEqual(result['license_status'], 'missing')

    def test_invalid_registered_license_blocks_prepare(self):
        from unittest.mock import patch
        from workflow.common.model_licenses import add_license_status, license_preparation_needed
        with patch('workflow.common.model_licenses.inspect_model_licenses', return_value='invalid'):
            status = add_license_status({'ready': True, 'message': '모델 준비'}, 'example')
            self.assertFalse(status['ready'])
            self.assertTrue(status['model_files_ready'])
            self.assertFalse(status['can_prepare'])
            with self.assertRaises(ValueError):
                license_preparation_needed('example')

    def test_catalog_exposes_per_component_license_status(self):
        from unittest.mock import patch
        from workflow.common.model_catalog import catalog_overview
        with patch('workflow.common.model_licenses.inspect_component_licenses', return_value='missing'):
            result = catalog_overview(self.catalog, {'models': []}, include_manifests=False)
        self.assertEqual(result['components'][0]['license_status'], 'missing')
        self.assertEqual(result['components'][0]['declaration']['license_download']['files'][0]['path'], 'nested/LICENSE')

    def test_animationgpt_catalog_preserves_both_sources(self):
        from workflow.common.model_catalog import read_catalog
        item = next(item for item in read_catalog()['components'] if item['id'] == 'animationgpt')
        declaration = item['license_download']
        self.assertEqual(declaration['license'], 'mit')
        self.assertIn('animationgpt', declaration['profiles'])
        documents = {entry['path']: entry for entry in declaration['files']}
        self.assertEqual(set(documents), {'README.md', 'LICENSE.animationGPT', 'LICENSE.MotionGPT'})
        self.assertIn('/a660b28fecaa4e65c19d7df54fdd2fed16a5e5fb/LICENSE', documents['LICENSE.animationGPT']['source_url'])
        from workflow.common.animationgpt_model_download import MOTIONGPT_REVISION
        self.assertIn('/' + MOTIONGPT_REVISION + '/LICENSE', documents['LICENSE.MotionGPT']['source_url'])

    def test_animationgpt_author_documents_identify_reference_distribution(self):
        from workflow.common.model_catalog import read_catalog
        item = next(c for c in read_catalog()['components'] if c['id'] == 'animationgpt-author')
        self.assertIn('animationgpt', item['license_download']['profiles'])
        files = {f['path']: f for f in item['license_download']['files']}
        self.assertEqual(files['README.Kijai.md']['source']['repository'], 'Kijai/AnimationGPT_pruned')
        self.assertIn('FP16', item['usage_note'])

    def test_shared_minimax_encoder_documents_follow_all_consumers(self):
        from generators.minimax_h3.assets import FILES
        from workflow.common.model_catalog import read_catalog
        from workflow.common.model_download_progress import matches_model_download
        item = next(item for item in read_catalog()['components'] if item['id'] == 'qwen3vl-32b-minimax-h3-int8-convrot')
        encoder = next(entry for entry in FILES if entry[0].name == 'qwen3vl_32b_minimax_h3_int8_convrot.safetensors')
        self.assertEqual(encoder[2], 'bc2ced0fbea64757fa9acddccfc0b3f4819d1dcf1da6c124d690d368be283923')
        self.assertEqual(item['source'], 'Comfy-Org/MiniMax-H3-Image')
        self.assertEqual(set(item['license_download']['profiles']), {'minimax-h3-image-licenses', 'minimax-h3-i2v-licenses', 'minimax-h3-ref2va'})
        for service in ('minimax-h3-image-licenses', 'minimax-h3-i2v-licenses', 'minimax-h3-ref2va-licenses'):
            self.assertTrue(matches_model_download(service, 'Comfy-Org/MiniMax-H3-Image/README.md'))

    def test_i2v_base_documents_follow_actual_weight_source(self):
        from generators.wan_i2v.assets import FILES
        from workflow.common.model_catalog import read_catalog
        item = next(item for item in read_catalog()['components'] if item['id'] == 'wan22-i2v-assets')
        base_sources = {(repo, revision) for path, repo, revision, *_ in FILES if path.startswith('base/')}
        self.assertEqual(base_sources, {(item['source'], item['revision'])})
        self.assertIn('wan22-i2v-assets', item['license_download']['profiles'])
        self.assertEqual(item['license_download']['license'], 'apache-2.0')

    def test_translation_licenses_follow_model_and_prepare_separately(self):
        import json
        from unittest.mock import Mock, patch
        from generators.prompt_translation.prepare import TRANSLATION_MODEL_REVISION
        from workflow.common.management_gateway import ManagementCommandGateway
        from workflow.common.model_catalog import read_catalog
        from workflow.tests.test_management_gateway import GatewayContractTest
        item = next(item for item in read_catalog()['components'] if item['id'] == 'translation-model')
        self.assertEqual(item['revision'], TRANSLATION_MODEL_REVISION)
        self.assertEqual(item['license_download']['license'], 'gemma')
        self.assertIn('prompt-translation-model', item['license_download']['profiles'])
        gateway = ManagementCommandGateway({'prompt-translation': Mock()})
        handler = GatewayContractTest().create_request_handler('/management/command', {
            'service': 'prompt-translation', 'command': 'prepare', 'payload': {'action': 'prepare'}})
        with patch('generators.prompt_translation.prepare.inspect_translation_model_files', return_value=True), \
             patch('workflow.common.model_licenses.inspect_model_licenses', return_value='missing'), \
             patch('workflow.common.model_prepare_process.inspect_registered_preparation', return_value='idle'), \
             patch('workflow.common.model_prepare_process.start_registered_preparation', return_value={'preparation_status': 'running'}) as start:
            self.assertTrue(gateway.handle(handler))
        self.assertTrue(start.call_args.kwargs['licenses_only'])
        self.assertFalse(json.loads(handler.wfile.getvalue())['ready'])

    def test_vace_base_documents_follow_actual_weight_source(self):
        from generators.wan_vace.contracts import VACE_MODEL_IDENTIFIER, VACE_MODEL_REVISION
        from workflow.common.model_catalog import read_catalog
        item = next(item for item in read_catalog()['components'] if item['id'] == 'wan-vace-official')
        self.assertEqual((item['source'], item['revision']), (VACE_MODEL_IDENTIFIER, VACE_MODEL_REVISION))
        self.assertIn('wan-vace', item['license_download']['profiles'])
        self.assertEqual(item['license_download']['license'], 'apache-2.0')

    def test_fun_base_documents_follow_actual_weight_source(self):
        from generators.wan_fun.contracts import FUN_MODEL_IDENTIFIER, FUN_MODEL_REVISION
        from workflow.common.model_catalog import read_catalog
        from workflow.domains.wan_fun.generation import inspect_fun_model_status
        from unittest.mock import patch
        item = next(item for item in read_catalog()['components'] if item['id'] == 'wan-fun-control')
        self.assertEqual((item['source'], item['revision']), (FUN_MODEL_IDENTIFIER, FUN_MODEL_REVISION))
        self.assertIn('wan22-fun-control', item['license_download']['profiles'])
        with patch('workflow.domains.wan_fun.generation.inspect_fun_assets', return_value={'ready': True, 'message': '모델 파일 준비'}), \
             patch('workflow.common.model_licenses.inspect_model_licenses', return_value='missing'):
            status = inspect_fun_model_status()
        self.assertFalse(status['ready'])
        self.assertTrue(status['model_files_ready'])
        self.assertEqual(status['license_status'], 'missing')

    def test_fun_pose_dependencies_include_license_preparation(self):
        from workflow.common.model_catalog import read_catalog
        components = {item['id']: item for item in read_catalog()['components']}
        for component_id in ('yolox-l', 'dwpose-ll-ucoco-384'):
            self.assertIn('wan22-fun-control', components[component_id]['license_download']['profiles'])

    def test_all_declared_profiles_have_preparation_and_progress_paths(self):
        from workflow.common.model_catalog import read_catalog
        from workflow.common.model_download_progress import MODEL_LICENSE_PROFILES
        from workflow.common.model_prepare_worker import MODEL_PREPARATION_PROFILES
        profiles = {profile for item in read_catalog()['components']
                    for profile in item.get('license_download', {}).get('profiles', [])}
        self.assertFalse(profiles - set(MODEL_PREPARATION_PROFILES) - {'wan22-fun-control'})
        self.assertFalse(profiles - set(MODEL_LICENSE_PROFILES.values()))

    def test_demucs_license_declares_versioned_source(self):
        from workflow.common.model_catalog import read_catalog
        from generators.music.heartmula.separation import DEMUCS_CHECKPOINT_NAME
        item = next(item for item in read_catalog()['components'] if item['id'] == 'heartmula-demucs')
        declaration = item['license_download']
        self.assertEqual(declaration['license'], 'mit')
        self.assertIn('heartmula-model', declaration['profiles'])
        self.assertEqual(DEMUCS_CHECKPOINT_NAME, '955717e8-8726e21a.th')
        self.assertEqual({entry['path'] for entry in declaration['files']}, {'LICENSE', 'README.md', 'files.txt', 'htdemucs.yaml'})
        self.assertTrue(all('/ef66d254cd6d558e207eeff2c4b8d053db2e77dd/' in entry['source_url'] for entry in declaration['files']))

    def test_kimodo_license_sources_cover_pinned_component_cards(self):
        import yaml
        from workflow.common.model_catalog import read_catalog
        item = next(item for item in read_catalog()['components'] if item['id'] == 'kimodo')
        records = item['license_download']['files']
        declared_sources = {(entry['source']['repository'], entry['source']['revision']) for entry in records if 'source' in entry}
        assets = yaml.safe_load(Path('generators/kimodo/config/assets.yaml').read_text())['models']
        self.assertEqual(declared_sources, {(asset['repository'], asset['revision']) for asset in assets})
        llama = next(entry for entry in records if entry['path'] == 'llama3/LICENSE')
        self.assertTrue(llama['source_url'].endswith('sha256:' + llama['sha256']))
        catalog = read_catalog()
        entry = next(e for c in catalog['components'] if c['id'] == 'kimodo' for e in c['license_download']['files'] if e['path'] == 'llama3/LICENSE')
        entry['sha256'] = '0' * 64
        with self.assertRaises(ValueError):
            validate_catalog(catalog)

    def test_minimax_shared_vae_and_turbo_licenses_cover_both_video_profiles(self):
        from workflow.common.model_catalog import read_catalog
        item = next(item for item in read_catalog()['components'] if item['id'] == 'minimax-h3-diffusers')
        declaration = item['license_download']
        self.assertEqual(set(declaration['profiles']), {'minimax-h3-i2v-licenses', 'minimax-h3-ref2va'})
        sources = {(record['source']['repository'], record['source']['revision']) for record in declaration['files']}
        self.assertEqual(sources, {('MiniMaxAI/MiniMax-H3', '12253298adb81e36757eabebb81d2ba1c0cc70cc'),
                                   ('lightx2v/Minimax-h3-Turbo', 'ff0edf44b7a96e1b1b4a0c84287dfe9f6a7d133e')})

    def test_component_documents_can_have_distinct_pinned_sources(self):
        catalog = copy.deepcopy(self.catalog)
        component = catalog['components'][0]
        component['source'] = component['revision'] = None
        entry = component['license_download']['files'][0]
        entry['source'] = {'repository': 'publisher/model', 'revision': 'b' * 40, 'path': 'LICENSE'}
        calls = []
        def download(**options):
            calls.append(options)
            path = Path(options['local_dir']) / options['filename']
            path.write_bytes(self.data)
            return path
        with tempfile.TemporaryDirectory() as directory:
            prepare_model_licenses('example', catalog=catalog, root=Path(directory) / 'licenses',
                                   model_root=Path(directory) / 'models', download=download)
        self.assertEqual((calls[0]['repo_id'], calls[0]['revision'], calls[0]['filename']),
                         ('publisher/model', 'b' * 40, 'LICENSE'))
        entry['source']['path'] = '../LICENSE'
        with self.assertRaises(ValueError):
            validate_catalog(catalog)

    def test_ref2va_license_service_starts_only_document_preparation(self):
        import json
        from unittest.mock import Mock, patch
        from workflow.common.management_gateway import ManagementCommandGateway, resolve_management_command
        from workflow.tests.test_management_gateway import GatewayContractTest
        service = 'minimax-h3-ref2va-licenses'
        with self.assertRaises(ValueError):
            resolve_management_command(service, 'prepare', {'action': 'prepare', 'extra': True})
        gateway = ManagementCommandGateway({service: Mock()})
        handler = GatewayContractTest().create_request_handler('/management/command', {
            'service': service, 'command': 'prepare', 'payload': {'action': 'prepare'}})
        with patch('workflow.common.model_licenses.inspect_model_licenses', return_value='missing'), \
             patch('workflow.common.model_prepare_process.inspect_registered_preparation', return_value='idle'), \
             patch('workflow.common.model_prepare_process.start_registered_preparation', return_value={'preparation_status': 'running'}) as start:
            self.assertTrue(gateway.handle(handler))
        self.assertEqual(start.call_args.args[1], 'minimax-h3-ref2va')
        self.assertTrue(start.call_args.kwargs['licenses_only'])
        result = json.loads(handler.wfile.getvalue())
        self.assertTrue(result['license_only'])
        self.assertFalse(result['ready'])

    def test_image_license_service_starts_only_document_preparation(self):
        import json
        from unittest.mock import Mock, patch
        from workflow.common.management_gateway import ManagementCommandGateway
        from workflow.tests.test_management_gateway import GatewayContractTest
        service = 'minimax-h3-image-licenses'
        gateway = ManagementCommandGateway({service: Mock()})
        handler = GatewayContractTest().create_request_handler('/management/command', {
            'service': service, 'command': 'prepare', 'payload': {'action': 'prepare'}})
        with patch('workflow.common.model_licenses.inspect_model_licenses', return_value='missing'), \
             patch('workflow.common.model_prepare_process.inspect_registered_preparation', return_value='idle'), \
             patch('workflow.common.model_prepare_process.start_registered_preparation', return_value={'preparation_status': 'running'}) as start:
            self.assertTrue(gateway.handle(handler))
        self.assertEqual(start.call_args.args[1], service)
        self.assertTrue(start.call_args.kwargs['licenses_only'])
        result = json.loads(handler.wfile.getvalue())
        self.assertTrue(result['license_only'])
        self.assertFalse(result['ready'])

    def test_visual_model_license_matches_pinned_model_and_service(self):
        import json
        from unittest.mock import Mock, patch
        from workflow.common.management_gateway import ManagementCommandGateway
        from workflow.common.model_catalog import read_catalog
        from workflow.domains.image.flux_visual_review import MODEL_ID, REVISION
        from workflow.tests.test_management_gateway import GatewayContractTest
        item = next(item for item in read_catalog()['components'] if item['id'] == 'flux-report-vision')
        self.assertEqual((item['source'], item['revision']), (MODEL_ID, REVISION))
        service = 'flux-report-vision-licenses'
        self.assertIn(service, item['license_download']['profiles'])
        gateway = ManagementCommandGateway({service: Mock()})
        handler = GatewayContractTest().create_request_handler('/management/command', {
            'service': service, 'command': 'prepare', 'payload': {'action': 'prepare'}})
        with patch('workflow.common.model_licenses.inspect_model_licenses', return_value='missing'), \
             patch('workflow.common.model_prepare_process.inspect_registered_preparation', return_value='idle'), \
             patch('workflow.common.model_prepare_process.start_registered_preparation', return_value={'preparation_status': 'running'}) as start:
            self.assertTrue(gateway.handle(handler))
        self.assertEqual(start.call_args.args[1], service)
        self.assertTrue(start.call_args.kwargs['licenses_only'])
        self.assertTrue(json.loads(handler.wfile.getvalue())['license_only'])

    def test_license_only_cli_uses_registered_gateway_commands(self):
        import contextlib
        import io
        from unittest.mock import patch
        from workflow.common.management_gateway import LICENSE_ONLY_SERVICES, execute_gateway_cli
        for service in LICENSE_ONLY_SERVICES:
            for action, command, payload in (('status', 'model-status', {}), ('prepare', 'prepare', {'action': 'prepare'})):
                with self.subTest(service=service, action=action), \
                     patch('workflow.common.management_gateway.execute_management_command', return_value={'ready': False}) as execute, \
                     contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(execute_gateway_cli(['model', action, service]), 0)
                self.assertEqual(execute.call_args.args[:3], (service, command, payload))

    def test_license_progress_identifies_documents_without_weights(self):
        from workflow.common.model_download_progress import matches_model_download
        self.assertTrue(matches_model_download('flux-report-vision-licenses', 'HuggingFaceTB/SmolVLM-500M-Instruct/README.md'))
        self.assertFalse(matches_model_download('flux-report-vision-licenses', 'HuggingFaceTB/SmolVLM-500M-Instruct/model.safetensors'))
        self.assertTrue(matches_model_download('minimax-h3-image-licenses', 'MiniMaxAI/MiniMax-H3-Image/LICENSE'))
        self.assertTrue(matches_model_download('minimax-h3-ref2va-licenses', 'lightx2v/Minimax-h3-Turbo/NOTICE'))
        self.assertTrue(matches_model_download('wan22-vace', 'licenses/wan-vace/wan-vace-official/LICENSE.apache-2.0.txt'))
        self.assertFalse(matches_model_download('wan22-vace-q8', 'licenses/wan-vace/wan-vace-official/LICENSE.apache-2.0.txt'))

    def test_installed_video_models_request_only_missing_licenses(self):
        import threading
        from unittest.mock import patch
        from workflow.domains.kimodo.generation import KimodoGenerationManager
        from workflow.domains.wan_animate2.generation import AnimateTwoGenerationManager
        from workflow.domains.wan_vace.generation import VaceVideoGenerationManager
        cases = (
            (KimodoGenerationManager, 'start_model_preparation', 'workflow.domains.kimodo.generation', 'inspect_kimodo_assets'),
            (AnimateTwoGenerationManager, 'start_model_download', 'workflow.domains.wan_animate2.generation', 'inspect_animate_assets'),
            (VaceVideoGenerationManager, 'start_model_download', 'workflow.domains.wan_vace.generation', 'inspect_vace_assets'),
        )
        for cls, method, module, inspector in cases:
            with self.subTest(manager=cls.__name__):
                manager = object.__new__(cls)
                manager.current_request_lock = threading.RLock()
                with patch(module + '.' + inspector, return_value={'ready': True}), \
                     patch(module + '.inspect_registered_preparation', return_value='idle'), \
                     patch(module + '.start_registered_preparation', return_value={'preparation_status': 'running'}) as start, \
                     patch('workflow.common.model_licenses.inspect_model_licenses', return_value='missing'):
                    getattr(manager, method)()
                self.assertTrue(start.call_args.kwargs['licenses_only'])


if __name__ == '__main__':
    unittest.main()

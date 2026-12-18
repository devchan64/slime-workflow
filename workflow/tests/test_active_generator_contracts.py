"""현행 생성기 서비스, 원본 조회 및 공용 구현의 등록 계약."""
from pathlib import Path
import re
import unittest

from workflow.common.generator_availability import read_priorities
from workflow.common.generator_usage import GENERATOR_USAGE_PATHS
from workflow.common.management_gateway import (
    MANAGEMENT_SERVICE_COMMANDS, MANAGEMENT_SERVICE_ROUTES,
    RETIRED_GENERATOR_SERVICES, resolve_management_command,
)
from workflow.common.model_catalog import read_catalog
from workflow.common.model_prepare_worker import MODEL_PREPARATION_PROFILES
from workflow.common.source_history_catalog import (
    SOURCE_HISTORY_AUDIO_SERVICES, SOURCE_HISTORY_GENERATOR_SERVICES,
)

ROOT = Path(__file__).resolve().parents[2]


class ActiveGeneratorContracts(unittest.TestCase):
    def test_active_registries(self):
        services = set(MANAGEMENT_SERVICE_COMMANDS)
        histories = set(SOURCE_HISTORY_AUDIO_SERVICES + SOURCE_HISTORY_GENERATOR_SERVICES)
        self.assertTrue({'minimax-h3-image', 'minimax-h3-i2v', 'minimax-h3-ref2va',
                         'kimodo', 'dwpose'} <= histories <= services)
        registered = services | set(MANAGEMENT_SERVICE_ROUTES) | set(GENERATOR_USAGE_PATHS)
        registered.update(MODEL_PREPARATION_PROFILES)
        for component in read_catalog()['components']:
            registered.update(component['services'])
            registered.update(component.get('optional_services', []))
            registered.update(component.get('license_download', {}).get('profiles', []))
        priorities = read_priorities()
        for kind in ('image', 'video_first_frame'):
            registered.update(priorities[kind])
        self.assertEqual(registered & RETIRED_GENERATOR_SERVICES, set())
        for service in RETIRED_GENERATOR_SERVICES:
            for command in ('history', 'history-observe', 'status', 'resume', 'prepare', 'generate'):
                with self.subTest(service=service, command=command), self.assertRaises(ValueError):
                    resolve_management_command(service, command, {})

    def test_no_retired_entry_points(self):
        retired = re.compile(r'(?<![\w-])(?:' + '|'.join(map(re.escape, RETIRED_GENERATOR_SERVICES - {'expression'}))
                             + r')(?![\w-])|generators[./]wan_(?:fun|vace|animate)|hermes-(?:flux|video-form)-')
        for name in ('gui/app.jsx', 'gui/generatorPageRegistry.mjs', 'gui/ServiceRegistry.jsx',
                     'workflow/common/management_runtime.py', 'workflow/common/gpu_job_queue.py',
                     'workflow/common/management_setup_plan.py', 'workflow/domains/hermes_agent/service.py'):
            with self.subTest(name=name):
                self.assertNotRegex((ROOT / name).read_text(), retired)

    def test_runtime_requirement_includes_exist(self):
        for path in (ROOT / 'generators').glob('**/requirements*.txt'):
            for line in path.read_text().splitlines():
                if line.startswith(('-c ', '-r ')):
                    with self.subTest(path=path, line=line):
                        self.assertTrue((path.parent / line.split()[1]).is_file())

    def test_old_history_addresses_cannot_restore_or_redirect(self):
        from http.server import SimpleHTTPRequestHandler
        from tempfile import TemporaryDirectory
        from fastapi.testclient import TestClient
        from workflow.common.management_asgi import build_management_application

        with TemporaryDirectory() as directory:
            root = Path(directory)
            menu = root / 'menu.json'
            menu.write_text('{"pages":[]}')
            app = build_management_application(SimpleHTTPRequestHandler, root, menu, 8770, [])
            with TestClient(app) as client:
                for path in ('/image-generation-21/', '/image-generation-2511/',
                             '/management/frame/qwen-image-layered-generator/?view=history',
                             '/management/frame/see-through-generator/',
                             '/management/assistant/qwen-archive/?service=qwen-21',
                             '/management/frame/wan22-vace-generator/',
                             '/management/assistant/fun-control/',
                             '/management/assistant/flux-image-history/',
                             '/management/assistant/vace-input/2026-11-24_11-17-24-15f79014/edit_video'):
                    with self.subTest(path=path):
                        response = client.get(path, follow_redirects=False)
                        self.assertIn(response.status_code, (404, 410))
                        self.assertNotIn('location', response.headers)

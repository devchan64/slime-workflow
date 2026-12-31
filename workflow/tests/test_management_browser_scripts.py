"""독립 실행 가능한 워크플로 브라우저 계약을 공용 회귀 실행기에 연결한다."""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
ANCHOR_SCRIPT = Path(__file__).with_name('animation_anchor_ui.test.mjs')


def node_scripts():
    for directory in (ROOT / 'gui', Path(__file__).parent, *sorted((ROOT / 'generators').glob('*/tests'))):
        for pattern in ('*.test.mjs', 'test_*.mjs', 'test_*.cjs'):
            for script in sorted(directory.glob(pattern)):
                if script.resolve() != ANCHOR_SCRIPT.resolve():
                    yield script.relative_to(ROOT)


def node_test(script):
    def check(self):
        result = subprocess.run(['node', str(script)], cwd=ROOT, capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, 0, f'{script}\n{result.stdout}{result.stderr}')
    return check


class ManagementBrowserScriptTests(unittest.TestCase):
    def test_generated_anchor_editor_contract(self):
        self.check_editor(8, 'character-animation-anchor-review')

    def test_standing_anchor_editor_contract(self):
        self.check_editor(4, 'character-standing-anchor-review')

    def check_editor(self, count, artifact):
        import json
        import tempfile
        from gui.ui_assets import read_animation_anchor_template
        current_direction_names = ('down_left', 'down_right', 'up_left', 'up_right')
        current_frame_records = [
            {'frameId': f'{current_direction_name}.{current_frame_index}', 'direction': current_direction_name,
             'image': current_direction_name + '.png', 'rect': {'x': current_frame_index * 100, 'y': 0, 'width': 100, 'height': 100},
             'anchor': {'x': 50, 'y': 90}, 'contacts': [{'x': 50, 'y': 90}], 'endpoints': []}
            for current_direction_name in current_direction_names for current_frame_index in range(count)
        ]
        current_source_metadata = {
            'animationId': 'isolated-walk', 'animationVersion': 'r26.10' if count == 8 else 'r1', 'coordinateMode': 'anchor',
            'description': '격리 검증용 합성 프레임', 'artifactType': artifact,
            'sheets': [{'image': current_direction_name + '.png', 'sha256': '0' * 64} for current_direction_name in current_direction_names],
            'gameRenderMetrics': {'tileWidth': 64, 'tileHeight': 32, 'characterHeight': 60},
            'runtimeScale': {'baseHeight': 60, 'sourceHeight': 100},
        }
        current_page_source = read_animation_anchor_template().replace('__FRAME_RECORDS__', json.dumps(current_frame_records)).replace('__SOURCE_METADATA__', json.dumps(current_source_metadata))
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_page_path = Path(current_directory_name) / 'anchors.html'
            current_page_path.write_text(current_page_source)
            current_process_result = subprocess.run(
                ['node', str(ANCHOR_SCRIPT), str(current_page_path), artifact],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(current_process_result.returncode, 0, current_process_result.stdout + current_process_result.stderr)


for script in node_scripts():
    name = 'test_node_' + str(script).replace('/', '_').replace('.', '_').replace('-', '_')
    if hasattr(ManagementBrowserScriptTests, name):
        raise ValueError(f'Duplicate Node test: {script}')
    setattr(ManagementBrowserScriptTests, name, node_test(script))

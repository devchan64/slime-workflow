"""건물 등록 입력의 ID와 이미지 제한 안내 연결을 확인한다."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


class BuildingRegistrationUiTests(unittest.TestCase):
    def test_registration_input_descriptions(self):
        gui = Path(__file__).resolve().parents[2] / 'gui'
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory) / 'building.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'), 'BuildingEditor.jsx', '--bundle', '--platform=node', '--format=cjs', '--external:react', '--outfile='+str(bundle)], cwd=gui, check=True, capture_output=True)
            script = """const React=require('react'),server=require('react-dom/server'),Form=require(process.argv[1]).BuildingRegistration;
              process.stdout.write(server.renderToStaticMarkup(React.createElement(Form,{generation:1,busy:false,setBusy:()=>{},onRegistered:()=>{}})));"""
            markup = subprocess.check_output(['node', '-e', script, str(bundle)], cwd=gui, text=True, env={**os.environ, 'NODE_PATH':str(gui/'node_modules')})
        for name, text in [('texture', 'town-으로 시작'), ('image', '최대 16MiB')]:
            element = re.search(r'<input[^>]*name="'+name+r'"[^>]*>', markup).group()
            identifier = re.search(r'aria-describedby="([^"]+)"', element).group(1)
            self.assertRegex(markup, r'id="'+re.escape(identifier)+r'">[^<]*'+text)

    def test_asset_list_uses_card_gallery_and_exposes_selected_state(self):
        gui = Path(__file__).resolve().parents[2] / 'gui'
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory) / 'building.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'), 'BuildingEditor.jsx', '--bundle', '--platform=node', '--format=cjs', '--external:react', '--outfile='+str(bundle)], cwd=gui, check=True, capture_output=True)
            script = """const React=require('react'),server=require('react-dom/server'),List=require(process.argv[1]).BuildingAssetList;
              const assets=[{texture:'town-long-building-v1',imageSha256:'a'.repeat(64),maps:[{name:'서점',map:'grainstead'}]},{texture:'town-other-v1'}];
              process.stdout.write(server.renderToStaticMarkup(React.createElement(List,{assets,selected:assets[0].texture,disabled:false,generation:7,onSelect:()=>{}})));"""
            markup = subprocess.check_output(['node', '-e', script, str(bundle)], cwd=gui, text=True, env={**os.environ, 'NODE_PATH':str(gui/'node_modules')})
        card_container = re.search(r'<div class="([^"]+)"><article class="ui-gallery-card"', markup)
        self.assertIsNotNone(card_container)
        self.assertIn('ui-card-gallery', card_container[1].split())
        self.assertNotIn('ui-option-grid', card_container[1].split())
        self.assertIn('aria-label="건물 카드 갤러리"', markup)
        self.assertIn('placeholder="건물 이름 또는 ID 검색"', markup)
        self.assertIn('aria-label="건물 페이지 이동"', markup)
        self.assertEqual(markup.count('aria-pressed="true"'), 1)
        self.assertEqual(markup.count('aria-pressed="false"'), 1)
        self.assertIn('선택한 건물 · 서점 · town-long-building-v1', markup)
        self.assertLess(markup.index('aria-label="건물 페이지 이동"'), card_container.start())
        self.assertEqual(markup.count('<article class="ui-gallery-card"'), 2)
        self.assertIn('<strong>서점</strong>', markup)
        self.assertIn('/management/assistant/building-image/town-long-building-v1?sha256=' + 'a'*64, markup)
        self.assertIn('/management/assistant/building-image/town-other-v1?generation=7', markup)
        self.assertIn('<code>town-long-building-v1</code>', markup)
        self.assertIn('aria-label="건물 ID 복사 · town-long-building-v1"', markup)
        self.assertIn('aria-label="서점 · grainstead · town-long-building-v1 상세 보기"', markup)
        self.assertIn('<strong>town-other-v1</strong>', markup)


if __name__ == '__main__':
    unittest.main()

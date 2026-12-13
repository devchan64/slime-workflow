import os
from pathlib import Path
import subprocess
import tempfile
import unittest

class HistoryInputMediaUiTests(unittest.TestCase):
    def test_saved_media_thumbnails_and_untrusted_url(self):
        gui=Path(__file__).resolve().parents[2]/'gui'
        with tempfile.TemporaryDirectory() as directory:
            bundle=Path(directory)/'preview.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'),'HistoryInputPreview.jsx','--bundle','--platform=node','--format=cjs','--external:react','--outfile='+str(bundle)],cwd=gui,check=True,capture_output=True)
            script="""const React=require('react'),server=require('react-dom/server'),assert=require('node:assert/strict'),Preview=require(process.argv[1]).default;
            const prefix='/management/assistant/vace-input/2026-11-24_11-17-24-15f79014/';
            const html=server.renderToStaticMarkup(React.createElement(Preview,{request:{images:[prefix+'reference'],edit_video:prefix+'edit_video'}}));
            assert.ok(html.includes('src="'+prefix+'reference"'));assert.ok(html.includes('src="'+prefix+'edit_video"'));
            const bad=server.renderToStaticMarkup(React.createElement(Preview,{request:{images:['https://example.com/image.png'],edit_video:'https://example.com/video.mp4'}}));
            assert.ok(!bad.includes('src="https://example.com/'));assert.ok(bad.includes('미리보기를 불러올 수 없습니다.'));
            const badVideo=server.renderToStaticMarkup(React.createElement(Preview,{request:{pose_video:'https://example.com/video.mp4'}}));
            assert.ok(badVideo.includes('포즈 영상'));assert.ok(badVideo.includes('미리보기를 불러올 수 없습니다.'));assert.ok(!badVideo.includes('src="https://example.com/'));
            const translated=server.renderToStaticMarkup(React.createElement(Preview,{service:'prompt-translation',request:{text:'안녕하세요',target_language:'zh-CN',glossary:[{source:'로봇',target:'robot'}],check_terms:[{source:'이슬론',target:'Iseulon',source_ref:'용어집'}],model_id:'model-a'}}));
            assert.match(translated,/한국어 원문/);assert.match(translated,/안녕하세요/);assert.match(translated,/중국어 간체/);assert.match(translated,/로봇 → robot/);assert.match(translated,/번역 검사 용어/);assert.match(translated,/이슬론 → Iseulon · 출처: 용어집/);assert.match(translated,/번역 모델 · model-a/);assert.doesNotMatch(translated,/&quot;target_language&quot;/);assert.doesNotMatch(translated,/&quot;check_terms&quot;/);
            const unknown=server.renderToStaticMarkup(React.createElement(Preview,{service:'prompt-translation',request:{target_language:'fr',glossary:[{unexpected:true}]}}));
            assert.match(unknown,/&quot;target_language&quot;/);assert.match(unknown,/&quot;unexpected&quot;/);
            const extended=server.renderToStaticMarkup(React.createElement(Preview,{service:'prompt-translation',request:{glossary:[{source:'원문',target:'translation',note:'추가 정보'}]}}));
            assert.match(extended,/사용자가 지정한 용어/);assert.match(extended,/추가 정보/);
            const unknownCheck=server.renderToStaticMarkup(React.createElement(Preview,{service:'prompt-translation',request:{check_terms:[{source:'a',target:'b',source_ref:'c',note:'보존'}]}}));assert.match(unknownCheck,/보존/);
            const music=server.renderToStaticMarkup(React.createElement(Preview,{service:'music-heartmula',request:{prompt:'soft piano',lyrics:'[verse] 안녕',duration_seconds:5,seed:17}}));
            assert.match(music,/음악 태그/);assert.match(music,/가사·구간 태그/);assert.ok(music.includes('[verse] 안녕'));assert.match(music,/최대 출력 시간 5초/);assert.doesNotMatch(music,/&quot;lyrics&quot;/);
            const sound=server.renderToStaticMarkup(React.createElement(Preview,{service:'sfx-dasheng-audiogen',request:{prompt:'rain',loop_request:true}}));assert.match(sound,/효과음 설명/);assert.match(sound,/반복 구조 · 요청/);assert.doesNotMatch(sound,/&quot;loop_request&quot;/);"""
            subprocess.run(['node','-e',script,str(bundle)],cwd=gui,check=True,capture_output=True,text=True,env={**os.environ,'NODE_PATH':str(gui/'node_modules')})

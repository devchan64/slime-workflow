import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class AudioNavigationUiTests(unittest.TestCase):
    def test_minimax_separate_form_and_legacy_job_link(self):
        gui = Path(__file__).resolve().parents[2] / 'gui'
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory) / 'minimax.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'), 'MiniMaxMusicPage.jsx',
                            '--bundle', '--platform=node', '--format=cjs', '--external:react',
                            '--external:react-dom', '--outfile='+str(bundle)], cwd=gui, check=True, capture_output=True)
            script = r"""const React=require('react'),server=require('react-dom/server'),
                assert=require('node:assert/strict'),Page=require(process.argv[1]).default;
              function render(search){
                global.location={pathname:'/management/frame/music-minimax/',search};
                return server.renderToStaticMarkup(React.createElement(Page));
              }
              const form=render('?session=demo');
              assert.match(form,/MiniMax Music 3 음악 생성/);
              for(const label of ["구조화 입력","자유 입력","Global Metadata","Vocal Details","Arrangement","[Instrumental]","[Outro]"]) assert.ok(form.includes(label));
              assert.match(form,/audio-history.*service=music-minimax&amp;session=demo/);
              assert.match(form,/생성 요청 검토/);
              assert.doesNotMatch(form,/class="generator-history/);
              const history=render('?job=invalid&session=demo');
              assert.match(history,/작업 ID를 확인할 수 없습니다/);
              assert.match(history,/music-minimax[/][?]session=demo/);
              assert.doesNotMatch(history,/생성 요청 검토/);
              assert.doesNotMatch(render('?job=2026-01-01_00-00-00-abcd1234'),/작업 ID를 확인할 수 없습니다/);"""
            subprocess.run(['node','-e',script,str(bundle)], cwd=gui, check=True,
                           env={**os.environ,'NODE_PATH':str(gui/'node_modules')})

    def test_history_marker_filter_is_available_for_registered_audio_services(self):
        gui=Path(__file__).resolve().parents[2]/'gui'
        with tempfile.TemporaryDirectory() as directory:
            bundle=Path(directory)/'history.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'),'AudioHistoryPage.jsx','--bundle','--platform=node','--format=cjs','--external:react','--external:react-dom','--outfile='+str(bundle)],cwd=gui,check=True,capture_output=True)
            script="""const React=require('react'),server=require('react-dom/server'),assert=require('node:assert/strict'),Page=require(process.argv[1]).default;
              for(const service of ['music-minimax','music-heartmula','sfx-dasheng-audiogen']){
                global.location={search:'?service='+service};
                assert.match(server.renderToStaticMarkup(React.createElement(Page)),/현재 전체 · 마커 ON 보기/);
              }
              for(const service of ['invalid','constructor','toString','__proto__']){global.location={search:'?service='+service};assert.match(server.renderToStaticMarkup(React.createElement(Page)),/지원하지 않는 생성기/);}"""
            subprocess.run(['node','-e',script,str(bundle)],cwd=gui,check=True,capture_output=True,text=True,env={**os.environ,'NODE_PATH':str(gui/'node_modules')})

    def test_music_and_effect_standalone_and_embedded_have_navigation(self):
        gui=Path(__file__).resolve().parents[2]/'gui'
        with tempfile.TemporaryDirectory() as directory:
            bundle=Path(directory)/'audio.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'),'SoundEffectPage.jsx','--bundle','--platform=node','--format=cjs','--external:react','--external:react-dom','--outfile='+str(bundle)],cwd=gui,check=True,capture_output=True)
            script="""global.location={pathname:'/',search:'',href:'http://localhost/'};global.sessionStorage={getItem:()=>null};
              const React=require('react'),server=require('react-dom/server'),pages=require(process.argv[1]);
              for(const name of ['default','HeartmulaPage'])for(const embedded of [false,true])console.log(server.renderToStaticMarkup(React.createElement(pages[name],{embedded,session:'s'})));"""
            lines=subprocess.check_output(['node','-e',script,str(bundle)],cwd=gui,text=True,env={**os.environ,'NODE_PATH':str(gui/'node_modules')}).splitlines()
        self.assertEqual(len(lines),4)
        for index, markup in enumerate(lines):
            if index >= 2:
                self.assertIn('HeartMuLa는 사용 중단',markup)
                self.assertIn('/management/frame/music-minimax/',markup)
                self.assertNotIn('기본 입력을 불러오는 중입니다.',markup)
                continue
            self.assertIn('기본 입력을 불러오는 중입니다.',markup)
            if index % 2:
                self.assertIn('aria-label="생성기 영역 이동"',markup)
                self.assertIn('결과는 이력에서 작업을 선택하면 볼 수 있습니다.',markup)
                self.assertIn('생성 이력</legend>',markup)
            else:
                self.assertIn('aria-label="생성기 페이지 이동"',markup)
                self.assertIn('/management/frame/audio-history/?service=',markup)
                self.assertIn('생성기 생성이력 (새 탭)',markup)



if __name__=='__main__':
    unittest.main()

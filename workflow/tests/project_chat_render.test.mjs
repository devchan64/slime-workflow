import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';

const root=new URL('../../gui/',import.meta.url);
const require=createRequire(new URL('package.json',root));
const React=require('react');
const {renderToStaticMarkup}=require('react-dom/server');
const {outputFiles}=await require('esbuild').build({
  absWorkingDir:fileURLToPath(root),platform:'node',format:'cjs',external:['react','react-dom','cmdk'],
  bundle:true,write:false,loader:{'.css':'empty'},
  stdin:{resolveDir:fileURLToPath(root),contents:`
    export {default as Chat} from './HermesProjectChat.jsx';
    export {default as Answer} from './ChatMarkdown.jsx';
    export {QueueJobControls} from './SelectedHistoryDeletion.jsx';
  `}
});
const entry={exports:{}};
new Function('module','exports','require',outputFiles[0].text)(entry,entry.exports,require);
const {Chat,Answer,QueueJobControls}=entry.exports;
const render=(component,props)=>renderToStaticMarkup(React.createElement(component,props));

test('하단 메뉴 안에만 도구 탐색이 있고 GPU와 작업 일정은 직접 연다',()=>{
  globalThis.window={innerWidth:1300};
  globalThis.location=new URL('http://localhost/management/frame/hermes-agent/?chat=sample');
  globalThis.localStorage=globalThis.sessionStorage={getItem:key=>key==='ws_slime-draft-sample'?'임시 입력':null};
  try{
    const form=render(Chat).match(/<form.*?<\/form>/s)[0];
    const menu=form.match(/<details class="composer-menu".*?<\/details>/s)[0];
    assert.match(menu,/<summary>메뉴<\/summary>/);
    assert.match(menu,/도구 탐색/);
    assert.doesNotMatch(menu,/운영 작업 이력|관리 명령 검색|서비스 등록 상태|콘텐츠 DB 상태/);
    assert.match(menu,/billing\/credit-grants/);
    assert.match(menu,/대화 모델/);
    assert.match(menu,/qwen3.8-27b-local/);
    assert.match(menu,/gpt-6.2-sol/);
    const bar=form.replace(menu,'');
    assert.doesNotMatch(bar,/도구 탐색|대화 모델|<select/);
    assert.match(bar,/GPU 현황/);
    assert.match(bar,/작업 일정/);
    assert.match(bar,/임시 입력/);
  }finally{
    for(const key of ['window','location','localStorage','sessionStorage'])delete globalThis[key];
  }
});

test('공식 응답의 표와 로컬 결과 이미지는 표시하고 원격 이미지는 자동 요청하지 않는다',()=>{
  const html=render(Answer,{text:'|열|값|\n|---|---|\n|A|1|\n\n/management/assistant/hermes-image/2026-12-16_12-34-56-aaaaaaaa\n\n![remote](https://example.org/image.png)'});
  assert.match(html,/<table/);
  assert.match(html,/src="\/management\/assistant\/hermes-image\//);
  assert.doesNotMatch(html,/src="https:/);
});

test('GPU 작업 관리에 생성 이력 삭제가 노출되지 않는다',()=>{
  const html=render(QueueJobControls,{service:'minimax-h3-i2v',id:'2026-12-16_12-34-56-aaaaaaaa',queued:true});
  assert.match(html,/우선 실행 검토/);
  assert.doesNotMatch(html,/이력 삭제/);
});

test('MEDIA 줄은 원본 경로와 파일명을 보존하고 미리보기 및 세 가지 아이콘을 제공한다',()=>{
  const base='/home/test/ws_slime/slime-workflow/.tmp/test/2026-12-16_17-50-19/2026-12-16_17-50-19-fc3c9b2c/';
  const path=base+'openai-image.png';
  const html=render(Answer,{text:`완료\nMEDIA:${path}\nMEDIA:${base}한 글.mp4\nMEDIA:${base}sound.wav\n끝`});
  assert.ok(html.includes('src="/management/assistant/hermes-media?path='+encodeURIComponent(path)+'"'));
  assert.ok(html.includes('title="'+path+'"'));
  assert.match(html,/<img .*alt="openai-image.png"/);
  assert.match(html,/<video .*controls/);
  assert.match(html,/<audio .*controls/);
  assert.match(html,/target="_blank" rel="noopener noreferrer"/);
  assert.match(html,/download="openai-image.png"/);
  for(const action of ['새 창에서 열기','다운로드','경로 복사']){
    assert.equal(html.split('aria-label="'+action+'"').length,4);
  }
  assert.doesNotMatch(html,/MEDIA:/);
  assert.match(html,/완료.*끝/s);
});

test('코드 블록, 원격 주소와 일반 파일은 자동으로 열지 않는다',()=>{
  const html=render(Answer,{text:'```\nMEDIA:/a.png\n```\n\nMEDIA:https://example.org/a.png\nMEDIA:/a.txt\nMEDIA:/a.svg'});
  assert.doesNotMatch(html,/hermes-media|<img/);
});

test('레이아웃 저장소가 차단되어도 대화 입력창을 연다', () => {
  globalThis.window = { innerWidth: 1300 };
  globalThis.location = new URL('http://localhost/management/frame/hermes-agent/');
  globalThis.sessionStorage = { getItem: () => null };
  globalThis.localStorage = { getItem() { throw new Error('denied'); } };
  try {
    assert.match(render(Chat), /<form/);
  } finally {
    delete globalThis.localStorage;
    delete globalThis.sessionStorage;
    delete globalThis.window;
    delete globalThis.location;
  }
});

test('잘못된 패널 폭은 기본값으로 복원하고 저장 거부를 화면에 전파하지 않는다', async () => {
  const { chatLayoutKeys, readChatPanelWidth, saveLayoutPreference } =
    await import('../../gui/chatLayoutPreferences.mjs');
  globalThis.localStorage = {
    getItem: key => key === 'hermes-session-width' ? '320' : 'Infinity',
    setItem() { throw new Error('denied'); },
  };
  try {
    assert.equal(readChatPanelWidth(chatLayoutKeys.sessionWidth, 288), 320);
    assert.equal(readChatPanelWidth(chatLayoutKeys.panelWidth, 480), 480);
    assert.doesNotThrow(() => saveLayoutPreference(chatLayoutKeys.panelWidth, 640));
  } finally {
    delete globalThis.localStorage;
  }
});

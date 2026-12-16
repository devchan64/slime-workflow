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
  const html=render(QueueJobControls,{service:'qwen-image-layered',id:'2026-12-16_12-34-56-aaaaaaaa',queued:true});
  assert.match(html,/우선 실행 검토/);
  assert.doesNotMatch(html,/이력 삭제/);
});

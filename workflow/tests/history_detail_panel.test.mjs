import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';

const ui = createRequire(new URL('../../gui/package.json',import.meta.url));
const React = ui('react');
const {renderToStaticMarkup} = ui('react-dom/server');
const source = readFileSync(new URL('../../gui/HistoryDetailPanel.jsx',import.meta.url),'utf8');
const {code} = ui('esbuild').transformSync(source,{loader:'jsx',format:'cjs'});
const component = {};
new Function('require','module',code)(ui,component);
const panel = component.exports.default;

test('생성·작가 상세는 복귀와 결과를 제어 버튼보다 먼저 표시한다',()=>{
  const html=renderToStaticMarkup(React.createElement(panel,{
    jobId:'job-a',panelId:'detail-a',onClose(){},result:'선택한 결과',
  },'입력 보기'));
  assert.match(html,/id="detail-a" tabindex="-1"[^>]*aria-label="작업 상세 · job-a"/i);
  assert.match(html,/작업 상세.*이력 목록으로.*선택한 결과.*입력 보기/);
  assert.doesNotMatch(html,/다시 찾기/);
});

test('목록 범위 밖 안내와 조회 실패를 구분하고 결과를 유지한다',()=>{
  for(const failed of [false,true]){
    const html=renderToStaticMarkup(React.createElement(panel,{
      jobId:'job-b',message:'조회 안내',onRetry:failed?()=>{}:undefined,result:'결과 유지',
    }));
    assert.ok(html.includes(failed?'role="alert"':'role="status"'));
    assert.equal(html.includes('이력에서 다시 찾기'),failed);
    assert.match(html,/조회 안내.*결과 유지/);
  }
});

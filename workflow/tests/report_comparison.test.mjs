import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';

const root=new URL('../../gui/',import.meta.url);
const require=createRequire(new URL('package.json',root));
const React=require('react');
const {renderToStaticMarkup}=require('react-dom/server');
const {outputFiles} = await require('esbuild').build({
  absWorkingDir:fileURLToPath(root), platform:'node', format:'cjs', external:['react'],
  bundle:true, write:false, entryPoints:['ui/ReportReview.jsx'],
});
const entry = {exports:{}};
new Function('module','exports','require',outputFiles[0].text)(entry,entry.exports,require);

function renderItem(comparison) {
  const item = {id:'art', question:'이 후보를 채택할까요?', status:'pending', comparison};
  return renderToStaticMarkup(React.createElement(entry.exports.ReportItem, {item, value:'pending'}));
}

function approvalDisabled(html) {
  return html.match(/<input\b[^>]*value="approved"[^>]*>/)[0].includes('disabled');
}

test('비교 이미지 두 장은 질문 앞에 배치하고 로드 전 승인을 막는다', () => {
  const before = '/비교 #1/before.webp';
  const after = '/비교 #1/after.webp';
  const html = renderItem({before, after});
  const positions = [before, after].map(path => html.indexOf('src="/management/assistant/hermes-media?path='+encodeURIComponent(path)+'"'));
  assert.ok(positions[0] >= 0 && positions[0] < positions[1] && positions[1] < html.indexOf('이 후보를'));
  assert.ok(approvalDisabled(html));
});

test('누락된 비교 문항만 오류를 표시하고 일반 문항은 승인할 수 있다', () => {
  const missing = renderItem(null);
  assert.match(missing, /role="alert"/);
  assert.ok(approvalDisabled(missing));
  assert.equal(approvalDisabled(renderItem(undefined)), false);
});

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

test('설명이 없어도 질문 다음에 전후 그림을 놓고 로드 전 승인을 막는다', () => {
  const before = '/비교 #1/before.webp';
  const after = '/비교 #1/after.webp';
  const html = renderItem({before, after});
  const positions = [before, after].map(path => html.indexOf('src="/management/assistant/hermes-media?path='+encodeURIComponent(path)+'"'));
  const question = html.indexOf('이 후보를');
  assert.ok(question >= 0 && question < positions[0] && positions[0] < positions[1]);
  assert.ok(positions[1] < html.indexOf('role="radiogroup"'));
  assert.ok(approvalDisabled(html));
});

test('누락된 비교 문항만 오류를 표시하고 일반 문항은 승인할 수 있다', () => {
  const missing = renderItem(null);
  assert.match(missing, /role="alert"/);
  assert.ok(approvalDisabled(missing));
  assert.equal(approvalDisabled(renderItem(undefined)), false);
});

import {groupQuestionNotes} from "../../gui/ui/reportSections.mjs";

test('질문 순서가 달라도 장면 번호와 명시한 ID로 설명을 연결한다', () => {
  const ids = new Set(['art-2','art-20']);
  const rows = [{text:'20 · r1 → r3 · 후보', node:'A'}, {id:'art-2', text:'설명', node:'B'}];
  const notes = groupQuestionNotes(rows, ids);
  assert.deepEqual(groupQuestionNotes([{...rows[0], text:'20 · r3 → r26.10 · 후보'}, rows[1]], ids), notes);
  assert.equal(notes.get('art-2'), 'B');
  assert.equal(notes.get('art-20'), 'A');
  assert.equal(groupQuestionNotes([rows[0], rows[0]], ids), null);
  assert.equal(groupQuestionNotes([...rows, {text:'공통 주의사항'}], ids), null);
  assert.equal(groupQuestionNotes([{...rows[0], id:'unknown'}], ids), null);
});

test('확정한 문항도 질문, 설명, 비교 이미지, 답변 순서로 한 번만 표시한다', () => {
  const item = {id:'art-2',question:'두 번째 후보를 채택할까요?',status:'done',
    comparison:{before:'/before.webp',after:'/after.webp'}};
  const html = renderToStaticMarkup(React.createElement(entry.exports.ReportItem,{item,note:'변경 근거'}));
  const positions = [item.question,'변경 근거','<img','처리 완료'].map(text => html.indexOf(text));
  assert.ok(positions.every((value,i) => value >= 0 && (!i || value > positions[i-1])));
  assert.equal(html.split(item.question).length,2);
});

test('원화를 변경 전과 후보 앞에 표시하고 로드 전 승인을 막는다', () => {
  const html = renderItem({reference:'reference.webp', before:'before.webp', after:'after.webp'});
  assert.match(html, /참조 원화.*reference\.webp.*before\.webp.*after\.webp/s);
  assert.ok(approvalDisabled(html));
});

test('검토 시작 시의 메모를 순서대로 저장하고 실패하면 검토를 보류한다', async () => {
  const saves = new Map();
  const calls = [];
  assert.equal(await entry.exports.savePendingMemos(saves), true);
  saves.set('a', async () => {
    calls.push('a');
    saves.clear();
    return true;
  });
  saves.set('b', async () => { calls.push('b'); return false; });
  saves.set('c', async () => { calls.push('c'); return true; });
  assert.equal(await entry.exports.savePendingMemos(saves), false);
  assert.deepEqual(calls, ['a', 'b']);
});

const choices = [
  {id:'first', label:'첫 구도', decision:'approved'},
  {id:'second', label:'다음 구도', decision:'approved'},
  {id:'keep', label:'현행 유지', decision:'rejected'},
];

test('검수 지점의 마크다운은 표와 강조를 표시하고 외부 자원과 원시 HTML을 배제한다', () => {
  const item = {id:'shot', question:'어느 구도입니까?',status:'pending', choices,
    focus:'**시선**\n\n|현행|후보|\n|---|---|\n|위|옆|\n\n<script>alert(1)</script>\n\n![외부](https://example.org/a.png)'};
  const html = renderToStaticMarkup(React.createElement(entry.exports.ReportItem,{item,value:'pending'}));
  for(const text of ['검수할 지점','<strong>시선</strong>','<table>','판단 선택지','승인 · 다음 구도','반려 · 현행 유지']) assert.ok(html.includes(text));
  assert.doesNotMatch(html, /<script|<img|example.org/);
});

test('비교 로딩 중 모든 맞춤 승인안을 잠그고 완료 뒤에도 채택한 안을 표시한다', () => {
  const item = {id:'shot', question:'구도', status:'pending',choices, comparison:{before:'a',after:'b'}};
  const html = renderToStaticMarkup(React.createElement(entry.exports.ReportItem,{item,value:'pending'}));
  for (const id of ['first','second','keep']) {
    const radio = html.match(new RegExp('<input[^>]*value="'+id+'"[^>]*>'))[0];
    assert.equal(radio.includes('disabled'),id!=='keep');
  }
  const done=renderToStaticMarkup(React.createElement(entry.exports.ReportItem,{item:{...item,status:'done',choice_id:'second'}}));
  assert.match(done,/처리 완료 · 다음 구도/);
});

test('다른 페이지의 항목은 메모 초안을 유지할 수 있도록 숨기고 저장 오류가 난 항목을 알린다',async () => {
  const item={id:'art-32',question:'후보 확인',status:'pending',memo:'기준 메모'};
  const html=renderToStaticMarkup(React.createElement(entry.exports.ReportItem,{item,hidden:true,number:32}));
  assert.match(html,/<li[^>]*hidden[^>]*data-item-id="art-32"/);
  assert.match(html,/기준 메모/);
  const errors=[];
  const ok=await entry.exports.savePendingMemos(new Map([['art-32',async()=>false]]),id=>errors.push(id));
  assert.equal(ok,false);
  assert.deepEqual(errors,['art-32']);
});

test('문항 범위의 물결표를 보존하고 명시적인 취소선만 적용한다', () => {
  const html = renderToStaticMarkup(React.createElement(entry.exports.ReportMarkdown, null,
    '1~12번 · 13~25번 · ~~제외~~'));
  assert.match(html, /1~12번 · 13~25번 · <del>제외<\/del>/);
});

test('필터 결과의 처음과 끝에서만 해당 방향의 문항 이동을 막는다', () => {
  const matches = [3, 20, 26].map(number => ({number, item:{
    id:String(number), question:'확인', status:'pending',
  }}));
  const navigation = {result:{matches, total:matches.length, visible:[matches[1]]}};
  for (const row of matches) {
    const html = renderToStaticMarkup(React.createElement(entry.exports.ReportItem, {...row, navigation}));
    const [previous, next] = html.match(/<button[^>]*>/g);
    assert.match(previous, /aria-label="이전 문항"/);
    assert.match(next, /aria-label="다음 문항"/);
    if (row.number !== 20) assert.match(html, /aria-describedby="[^"]+".*문항입니다/s);
    assert.equal(previous.includes('disabled'), row.number === 3);
    assert.equal(next.includes('disabled'), row.number === 26);
  }
});

test('상세 진행률은 임시 선택을 확정 수와 구분하고 처리 현황을 표시한다', () => {
  const progress = {total:10, approved:4, rejected:2, processing:1, done:3};
  const html = renderToStaticMarkup(React.createElement(entry.exports.ReportOverview, {
    progress, answers:[{}, {}],
  }));
  assert.match(html, /답변 확정 6 \/ 10/);
  assert.match(html, /확정 전 선택 2/);
  assert.match(html, /미선택 2/);
  assert.match(html, /AI 처리 완료 3 \/ 4 · 처리 중 1/);
});

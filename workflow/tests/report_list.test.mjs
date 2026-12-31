import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {listQuery, readListQuery, reportPage, returnTarget} from '../../gui/ui/reportList.mjs';

const root = new URL('../../gui/', import.meta.url);
const require = createRequire(new URL('package.json', root));
const React = require('react');
const {renderToStaticMarkup} = require('react-dom/server');
const {outputFiles} = await require('esbuild').build({
  absWorkingDir:fileURLToPath(root), platform:'node', format:'cjs', external:['react'],
  bundle:true, write:false, entryPoints:['ui/ReportList.jsx'],
});
const entry = {exports:{}};
new Function('module','exports','require',outputFiles[0].text)(entry,entry.exports,require);
const row = (id, approved, rejected) => ({
  report_id:'demo-'+id, title:'검수 '+id, created_at:'2026-12-27T08:00:00Z',
  progress:{total:2, approved, rejected, done:0, processing:0},
});
const reports = [row(1,0,0), row(2,1,0), row(3,0,2), row(4,2,0), {...row(5),progress:null}];

test('조회 실패는 전체에만 포함하며 승인과 반려가 모두 확정 건수에 들어간다', () => {
  for (const [state, ids] of Object.entries({all:[1,2,3,4,5], unanswered:[1], partial:[2], complete:[3,4]})) {
    const query = readListQuery('?answerState='+state);
    assert.deepEqual(reportPage(reports, query).rows.map(row => row.report_id), ids.map(id => 'demo-'+id));
  }
  const query = readListQuery('?answerState=complete&reportSearch=DEMO-4');
  assert.equal(reportPage(reports,query).total,1);
  assert.equal(reportPage(reports,{...query,term:'검수 2'}).total,0);
});

test('상세 왕복 시 검색 조건을 유지하고 마지막 페이지가 비면 이전 범위로 이동한다', () => {
  const query = readListQuery('?session=test&reportSearch=결과%26검수&answerState=partial&reportSize=16&reportPage=2');
  const detail = listQuery(query, {report:'demo-2'});
  const back = listQuery(readListQuery(detail), {focus:'demo-2'});
  assert.deepEqual(readListQuery(back), query);
  assert.equal(returnTarget(back), 'demo-2');
  assert.equal(new URLSearchParams(back).has('report'), false);
  const result = reportPage(reports, {...query,term:''});
  assert.equal(result.page, 1);
  assert.equal(result.first,1);
  assert.equal(result.last,1);
  assert.deepEqual(readListQuery('?reportPage=-5&answerState=broken&reportSize=0'), readListQuery(''));
});

test('공용 카드와 검색 도구, 마지막 페이지의 범위 및 답변 상태 표시', () => {
  const html = renderToStaticMarkup(React.createElement(entry.exports.default, {
    reports:Array.from({length:10}, (_,i) => row(i,1,1)), search:'?reportPage=2',
  }));
  assert.match(html,/gallery-toolbar/);
  assert.match(html,/ui-card-gallery/);
  assert.equal(html.match(/class="ui-gallery-card/g)?.length,2);
  assert.match(html,/aria-label="이동할 리포트 페이지"[^>]*value="2"/);
  assert.match(html,/9–10 \/ 10/);
  assert.match(html,/답변 완료 · 2\/2/);
  assert.match(html,/data-tone="completed"/);
  assert.match(html,/aria-label="다음 페이지"[^>]*disabled/);
  assert.match(html,/reportPage=2&amp;report=demo-8/);
  assert.match(html,/목록 새로고침/);
});

test('검색어에 맞는 다른 상태의 건수와 필터 해제 경로를 제공한다', () => {
  const search = '?reportSearch=demo-3&answerState=unanswered';
  const result = reportPage(reports, readListQuery(search));
  assert.deepEqual(result.counts, {all:1, unanswered:0, partial:0, complete:1});
  assert.equal(result.total, 0);
  const html = renderToStaticMarkup(React.createElement(entry.exports.default, {reports, search}));
  assert.match(html, /전체 상태에서 보기 \(1건\)/);
  assert.equal(reportPage(reports, readListQuery('')).counts.all, 5);
});

test('등록 순서가 바뀌면 복귀 카드의 새 페이지를 찾고 상태 조건은 유지한다', () => {
  const rows = Array.from({length:20}, (_,i) => row(i,0,0));
  const query = readListQuery('?answerState=unanswered');
  assert.equal(reportPage(rows,query,'demo-9').page,2);
  rows[9] = row(9,2,0);
  assert.equal(reportPage(rows,query,'demo-9').page,1);
});

test('목록 카드에서 승인과 반려를 합산하고 남은 문항과 AI 처리 수를 구분한다', () => {
  const progress = {total:12, approved:7, rejected:2, done:4, processing:1};
  const html = renderToStaticMarkup(React.createElement(entry.exports.ReportProgress, {progress}));
  assert.match(html, /답변 중 · 9\/12/);
  assert.match(html, /미응답 3건/);
  assert.match(html, /<progress[^>]*value="9"[^>]*max="12"/);
  assert.match(html, /AI 처리 완료 4\/7 · 처리 중 1/);
});

test('조회 중이거나 상태를 모르는 리포트에는 진행률과 남은 건수를 표시하지 않는다', () => {
  for (const progress of [undefined, null]) {
    const html = renderToStaticMarkup(React.createElement(entry.exports.ReportProgress, {progress}));
    assert.doesNotMatch(html, /<progress|미응답/);
    assert.match(html, progress === undefined ? /조회 중/ : /확인 불가/);
  }
});

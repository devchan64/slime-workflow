import test from "node:test";
import assert from "node:assert/strict";
import {bulkCandidates, checkBulkComparisons, countProgress, describeProgress, selectedAnswers} from "../../gui/ui/reportProgress.mjs";

test("답변 완료와 AI 처리 완료를 구분한다", () => {
  const progress = (...states) => countProgress(states.map(status => ({status})));
  assert.equal(describeProgress(progress("pending")), "미응답 · 0/1");
  assert.equal(describeProgress(progress("approved","pending")), "답변 중 · 1/2");
  assert.equal(describeProgress(progress("rejected")), "답변 완료 · 1/1");
  const summary = progress("approved","rejected","processing","done");
  assert.equal(describeProgress(summary), "답변 완료 · 4/4");
  assert.deepEqual(summary, {total:4, approved:3, rejected:1, processing:1, done:1});
  assert.equal(describeProgress(progress("unknown")), "답변 상태 확인 불가");
});

test("선택한 미응답만 원문 순서로 검토한다", () => {
  const items = ["pending","done","pending","pending"].map((status,id) => ({id,status,question:String(id)}));
  const choices = new Map([[3,"approved"], [1,"approved"], [0,"rejected"]]);
  assert.deepEqual(selectedAnswers(items,choices), [
    {id:0,question:"0",decision:"rejected"}, {id:3,question:"3",decision:"approved"},
  ]);
});

test('확정 목록은 같은 승인 판정이라도 선택지 ID와 이름을 구분한다', () => {
  const items = [{id:'one', question:'구도', status:'pending', choices:[
    {id:'a',label:'정면',decision:'approved'}, {id:'b',label:'측면',decision:'approved'},
  ]}];
  assert.deepEqual(selectedAnswers(items,new Map([['one','b']])),[
    {id:'one',question:'구도',choice_id:'b',label:'측면',decision:'approved'},
  ]);
});

test("일괄 판단은 모든 페이지에서 미선택 문항과 단일한 안만 고른다", () => {
  const items = Array.from({length:7}, (_, id) => ({id:String(id), status:"pending"}));
  items[1].status = "approved";
  items[2].status = "rejected";
  items[3].status = "processing";
  items[4].status = "done";
  items[5].choices = [
    {id:"a",decision:"approved"}, {id:"b",decision:"approved"}, {id:"keep",decision:"rejected"},
  ];
  const choices = new Map([["0","rejected"]]);
  const approvals = bulkCandidates(items, choices, "approved");
  assert.deepEqual(approvals.map(row => row.item.id), ["6"]);
  const rejections = bulkCandidates(items, choices, "rejected");
  assert.deepEqual(rejections.map(row => row.value), ["keep","rejected"]);
  assert.deepEqual([...choices], [["0","rejected"]]);
  const draft = new Map(rejections.map(({item,value}) => [item.id,value]));
  assert.equal(selectedAnswers(items, draft)[0].choice_id, "keep");
});

test("일괄 승인 전에 참조와 전후 이미지를 확인하고 누락과 로드 실패를 보고한다", async () => {
  const items = [undefined, null, {before:"old",after:"new",reference:"ref"}, {before:"bad",after:"skip"}]
    .map((comparison,id) => ({id,status:"pending",comparison}));
  const loaded = [];
  const failed = await checkBulkComparisons(bulkCandidates(items,new Map(),"approved"), async path => {
    if (path === "bad") throw new Error();
    loaded.push(path);
  });
  assert.deepEqual(loaded, ["ref","old","new"]);
  assert.deepEqual(failed.sort(), [1,3]);
});

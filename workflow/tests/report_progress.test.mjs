import test from "node:test";
import assert from "node:assert/strict";
import {countProgress, describeProgress, selectedAnswers} from "../../gui/ui/reportProgress.mjs";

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

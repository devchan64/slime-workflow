import test from "node:test";
import assert from "node:assert/strict";
import {itemSizes, defaultItems, initialItem, itemFilter, itemLocationUrl, itemPage, pageForItem,
  nextUnanswered} from "../../gui/ui/reportItems.mjs";
import {bulkCandidates, canChooseItem, selectedAnswers} from "../../gui/ui/reportProgress.mjs";

const items = Array.from({length:55}, (_, index) => ({
  id:"sample-"+(index+1), question:"질문 "+(index+1), status:"pending",
  focus:index === 50 ? "한밤중 · CS-SAMPLE-SC0021" : "",
}));
const choices = new Map([["sample-2","approved"],["sample-51","rejected"]]);

test("55개 항목을 10건씩 표시하고 검색 시 원번호를 보존한다", () => {
  const first = itemPage(items, choices, defaultItems);
  assert.equal(first.pages, 6);
  assert.equal(first.visible.length, 10);
  assert.equal(pageForItem(first.matches,5,"sample-55"),11);
  assert.equal(pageForItem(first.matches,10,"sample-55"),6);
  assert.equal(pageForItem(first.matches,1,"sample-55"),55);
  assert.equal(pageForItem(first.matches,5,"old-id"),1);
  const last = itemPage(items, choices, {...defaultItems,page:99});
  assert.deepEqual(last.visible.map(row => row.number),[51,52,53,54,55]);
  const found = itemPage(items, choices, {...defaultItems,term:"  cs-sample   한밤중  ", page:11});
  assert.equal(found.page,1);
  assert.deepEqual(found.visible.map(row => row.number),[51]);
  const empty = itemPage(items, choices, {...defaultItems,term:"없는 항목"});
  assert.equal(empty.total,0);
  assert.equal(empty.pages,0);
  assert.equal(nextUnanswered(empty.matches, choices, null), null);
});

test("결과 안에서 다음 미선택 항목으로 순환하며 다른 페이지의 확정 전 선택도 유지한다", () => {
  const rows = items.map(item => ({...item}));
  rows[2].status = "done";
  const remaining = itemPage(rows, choices, {...defaultItems,filter:itemFilter.pending});
  assert.equal(remaining.total,54);
  assert.equal(nextUnanswered(remaining.matches, choices, null),"sample-1");
  assert.equal(nextUnanswered(remaining.matches, choices,"sample-1"),"sample-4");
  assert.equal(nextUnanswered(remaining.matches, choices,"sample-55"),"sample-1");
  const selected = itemPage(rows, choices, {...defaultItems,filter:itemFilter.selected});
  assert.deepEqual(selected.matches.map(row => row.number),[2,51]);
  assert.equal(nextUnanswered(selected.matches, choices,null),null);
  assert.deepEqual(selectedAnswers(rows,choices).map(row => row.id),["sample-2","sample-51"]);
});

test("승인에는 처리 중과 완료를 포함하고 저장한 메모와 본문을 함께 검색한다", () => {
  const rows = ["approved","processing","done","rejected","pending","unknown"]
    .map((status,i) => ({...items[i], status, memo:i === 2 ? "오른손" : ""}));
  const filter = (filter,term="") => itemPage(rows,choices,{...defaultItems,filter,term}).matches.map(row => row.number);
  assert.deepEqual(filter(itemFilter.approved),[1,2,3]);
  assert.deepEqual(filter(itemFilter.memo,"질문 오른손"),[3]);
  assert.deepEqual(filter(itemFilter.rejected),[4]);
  assert.deepEqual(filter(itemFilter.pending),[5]);
});

test("상세 위치를 기록하거나 초기화해도 리포트 목록의 검색과 복귀 조건을 보존한다", () => {
  const href="http://localhost/?page=reports&report=sample&reportPage=4&answerState=partial#review";
  const position=itemLocationUrl(href,"항목 #3");
  assert.equal(initialItem(new URL(position).search),"항목 #3");
  assert.equal(itemLocationUrl(position,null),href);
});

test("17건을 기본 10건과 나머지 7건으로 나누고 종전 20건 설정도 제한한다", () => {
  const rows = items.slice(0, 17);
  assert.deepEqual(itemSizes, [1, 5, 10]);
  const first = itemPage(rows, choices, {...defaultItems, size:20});
  const second = itemPage(rows, choices, {...defaultItems, page:2});
  assert.equal(first.visible.length, 10);
  assert.deepEqual(second.visible.map(row => row.number), [11, 12, 13, 14, 15, 16, 17]);
});

test("다른 페이지에서 선택한 답변도 10건에 포함하고 확정 뒤 나머지를 선택한다", () => {
  const rows = items.slice(0, 17);
  const selected = new Map([["sample-17", "rejected"]]);
  const batch = bulkCandidates(rows, selected, "approved");
  assert.equal(batch.length, 9);
  for (const {item, value} of batch) selected.set(item.id, value);
  assert.equal(selectedAnswers(rows, selected).length, 10);
  assert.equal(canChooseItem(selected, "sample-10"), false);
  assert.equal(canChooseItem(selected, "sample-17"), true);
  assert.deepEqual(bulkCandidates(rows, selected, "rejected"), []);
  const saved = rows.map(item => ({...item, status:selected.get(item.id) ?? item.status}));
  assert.equal(bulkCandidates(saved, new Map(), "approved").length, 7);
  selected.delete("sample-17");
  assert.equal(canChooseItem(selected, "sample-10"), true);
});

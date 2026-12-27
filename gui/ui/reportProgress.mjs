export const decision = Object.freeze({pending:"pending", approved:"approved", rejected:"rejected"});
export const answerOptions = [
  {value:decision.pending, label:"미응답"},
  {value:decision.approved, label:"승인"},
  {value:decision.rejected, label:"반려"},
];
const processing = "processing";
const done = "done";
export const statusLabels = new Map([
  ...answerOptions.map(({value, label}) => [value, label]),
  [processing, "승인 · 처리 중"], [done, "승인 · 처리 완료"],
]);

// 상세 응답 및 진행 집계를 지원하지 않는 이전 게이트웨이의 목록에 사용한다.
export function countProgress(items) {
  const counts = {total:items.length, approved:0, rejected:0, processing:0, done:0};
  for (const {status} of items) {
    if (!statusLabels.has(status)) return null;
    if (status === decision.rejected) counts.rejected++;
    if (status === processing) counts.processing++;
    if (status === done) counts.done++;
    if ([decision.approved, processing, done].includes(status)) counts.approved++;
  }
  return counts;
}

export function describeProgress(progress) {
  if (!progress) return "답변 상태 확인 불가";
  const {total, approved, rejected} = progress;
  const answered = approved + rejected;
  const state = answered === total ? "답변 완료" : answered ? "답변 중" : "미응답";
  return state + " · " + answered + "/" + total;
}

export function selectedAnswers(items, choices) {
  return items.filter(item => item.status === decision.pending && choices.has(item.id))
    .map(({id, question}) => ({id, question, decision:choices.get(id)}));
}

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
  const state = filterOptions.find(option => option.value === classifyAnswers(progress)).label;
  return state + " · " + answered + "/" + total;
}

export function selectedAnswers(items, choices) {
  return items.filter(item => item.status === decision.pending && choices.has(item.id))
    .map(({id, question, choices:options}) => {
      const selected = choices.get(id);
      if (!options) return {id, question, decision:selected};
      const option = options.find(entry => entry.id === selected);
      return {id, question, decision:option.decision, choice_id:option.id, label:option.label};
    });
}

export const answerState = Object.freeze({all:"all", none:"unanswered", partial:"partial", complete:"complete"});
export const filterOptions = [
  {value:answerState.all, label:"전체"},
  {value:answerState.none, label:"미응답"},
  {value:answerState.partial, label:"답변 중"},
  {value:answerState.complete, label:"답변 완료"},
];
export const progressTone = {
  [answerState.none]:"pending", [answerState.partial]:"running", [answerState.complete]:"completed",
};
export const itemTone = {
  [decision.pending]:"pending", [decision.approved]:"completed", [decision.rejected]:"cancelled",
  [processing]:"running", [done]:"completed",
};

// 답변 완료는 사용자의 결정만 집계한다. 조회 실패를 미응답으로 분류하지 않는다.
export function classifyAnswers(progress) {
  if (!progress) return null;
  const answered = progress.approved + progress.rejected;
  if (!answered) return answerState.none;
  return answered === progress.total ? answerState.complete : answerState.partial;
}

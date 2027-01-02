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

export const reviewLimit = 10;

export function canChooseItem(choices, id) {
  return choices.size < reviewLimit || choices.has(id);
}

// 기존 개별 선택은 보존하고, 같은 판단에 여러 안이 있으면 사용자가 직접 고른다.
export function bulkCandidates(items, choices, target) {
  const candidates = [];
  const remaining = reviewLimit - choices.size;
  for (const item of items) {
    if (candidates.length >= remaining) break;
    if (item.status !== decision.pending || choices.has(item.id)) continue;
    const options = item.choices?.filter(option => option.decision === target);
    if (options && options.length !== 1) continue;
    candidates.push({item, value:options ? options[0].id : target});
  }
  return candidates;
}

// 긴 리포트도 한 번에 네 문항까지만 읽는다. 이미지 오류가 나면 선택을 적용하지 않는다.
export async function checkBulkComparisons(candidates, loadImage) {
  const queue = candidates.values();
  const failures = [];
  async function checkNext() {
    for (const {item} of queue) {
      if (item.comparison === undefined) continue;
      const {before, after, reference} = item.comparison ?? {};
      try {
        if (!before || !after) throw new Error("비교 이미지 누락");
        if (reference) await loadImage(reference);
        await loadImage(before);
        await loadImage(after);
      } catch {
        failures.push(item.id);
      }
    }
  }
  await Promise.all(Array.from({length:4}, checkNext));
  return failures;
}

import React, {useEffect, useMemo, useRef, useState} from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {managementCommand} from "../managementCommand.js";
import {HERMES_AGENT_SERVICE} from "../hermesQueryCommands.mjs";
import {requestErrorMessage} from "../requestError.mjs";
import StatusTag from "../StatusTag.jsx";
import ReportItemNavigation, {useReportItems} from "./ReportItemNavigation.jsx";
import ReportList, {ReportProgress} from "./ReportList.jsx";
import {listQuery, readListQuery, reportKey} from "./reportList.mjs";

import {extractQuestionNotes} from "./reportSections.mjs";
import {hermesMediaUrl} from "../managementPaths.mjs";
import GalleryPagination from "../GalleryPagination.jsx";
import ActionButton from "../ActionButton.jsx";
import ButtonLink from "../ButtonLink.jsx";
import ConversationLink from "../ConversationLink.jsx";
import GeneratorSectionCard from "../GeneratorSectionCard.jsx";
import {ReviewLayout, ReviewActions} from "../ReviewLayout.jsx";
import SegmentedControl from "../SegmentedControl.jsx";
import {canChooseItem, reviewLimit, bulkCandidates, checkBulkComparisons, answerOptions, countProgress, decision, describeProgress, itemTone, selectedAnswers, statusLabels} from "./reportProgress.mjs";

const commands = {list:"hermes-report-list", get:"hermes-report-get", answer:"hermes-report-answer", memo:"hermes-report-memo"};


const referenceSide = {reference:"참조 원화"};
const comparisonSides = {before:"변경 전", after:"후보"};

const memoLimit = 2000;

// 저장 중 다시 렌더링되면 등록된 콜백이 바뀌므로 검토 시작 시점의 목록을 사용한다.
export async function savePendingMemos(memoSaves, onFailure) {
  for (const [itemId, saveMemo] of Array.from(memoSaves)) {
    if (!await saveMemo()) {
      onFailure?.(itemId);
      return false;
    }
  }
  return true;
}

function ReviewMemo({reportId, item, reviewing, memoSaves, onMemoSaved}) {
  const [draft, setDraft] = useState(item.memo ?? "");
  const [saved, setSaved] = useState(item);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const changed = draft !== (saved.memo ?? "");

  // 검토 시작 시점의 변경분만 저장한다. 수동 저장 중이면 검토 진입을 보류한다.
  React.useLayoutEffect(() => {
    if (!changed || !memoSaves) return;
    memoSaves.set(item.id, save);
    return () => { memoSaves.delete(item.id); };
  });

  async function save() {
    if (!changed || saving || reviewing) return false;
    setSaving(true);
    setError("");
    try {
      const response = await managementCommand(HERMES_AGENT_SERVICE, commands.memo, {
        report_id:reportId, item_id:item.id, memo:draft, memo_revision:saved.memo_revision ?? 0,
      });
      const updated = response.items.find(row => row.id === item.id);
      if (!updated || updated.memo !== draft) throw new Error("메모 저장 결과를 확인할 수 없습니다.");
      setSaved(updated);
      onMemoSaved?.(updated);
      return true;
    } catch (problem) {
      setError(requestErrorMessage(problem));
      return false;
    } finally {
      setSaving(false);
    }
  }

  return <div className="report-memo">
    <label>검수 메모
      <textarea rows={2} maxLength={memoLimit} value={draft} disabled={saving || reviewing}
        aria-label={item.id+" 검수 메모"} placeholder="수정할 부분이나 판단 근거를 적어 주세요."
        onChange={event => {setDraft(event.target.value); setError("");}}/>
    </label>
    {draft.trim() && <details><summary>메모 미리보기</summary><ReportMarkdown>{draft}</ReportMarkdown></details>}
    <div>
      <ActionButton disabled={!changed || saving || reviewing} onClick={save}>
        {saving ? "저장 중…" : "메모 저장"}
      </ActionButton>
      {error ? <span role="alert">{error}</span> : <span role="status">
        {changed ? "저장하지 않은 변경이 있습니다." : saved.memo_saved_at ? "저장됨 · "+new Date(saved.memo_saved_at).toLocaleString() : "답변과 별도로 저장됩니다."}
      </span>}
    </div>
  </div>;
}

const markdownFormat = "markdown";
const markdownPlugins = [[remarkGfm, {singleTilde:false}]];
const blockedMarkdownElements = ["img", "input", "a"];

// 자료 링크와 외부 리소스는 본문에서 활성화하지 않는다. 비교 첨부만 전용 경로로 연다.
export function ReportMarkdown({children}) {
  return <div className="report-body report-markdown">
    <Markdown remarkPlugins={markdownPlugins} skipHtml disallowedElements={blockedMarkdownElements}
      unwrapDisallowed>{children}</Markdown>
  </div>;
}

function ReportStep({item, number, navigation, reviewing}) {
  const hintId = React.useId();
  const {matches, total} = navigation.result;
  const index = matches.findIndex(row => row.item.id === item.id);
  const previous = matches[index-1];
  const next = matches[index+1];
  const hint = reviewing ? "답변 검토를 마치면 이동할 수 있습니다." :
    total === 1 ? "검색 결과가 한 건입니다. 다른 문항을 보려면 검색 조건을 변경하세요." :
    !previous ? "첫 문항입니다. 다음 문항으로 이동할 수 있습니다." :
    !next ? "마지막 문항입니다. 이전 문항으로 이동할 수 있습니다." : "";
  return <div className="report-step">
    <GalleryPagination label={number+"번 문항 이동"} hintId={hintId} hint={hint}
      count={<><strong>문항 {number}</strong> <span className="report-meta">{item.id}</span></>}
      range={index+1+" / "+total}
      previous={{label:"이전 문항", disabled:reviewing || !previous, onClick:() => navigation.go(previous.item.id)}}
      next={{label:"다음 문항", disabled:reviewing || !next, onClick:() => navigation.go(next.item.id)}}/>
  </div>;
}

export function ReportItem({atLimit, reportId, item, note, value, reviewing, onChange, memoSaves, onMemoSaved, hidden, number, navigation}) {
  const [loaded, setLoaded] = useState(new Set());
  const [failed, setFailed] = useState(false);
  const hasComparison = item.comparison !== undefined;
  const unavailable = hasComparison && (!item.comparison || failed);
  const sides = item.comparison?.reference ? {...referenceSide, ...comparisonSides} : comparisonSides;
  const waiting = hasComparison && Object.keys(sides).some(side => !loaded.has(side));
  const selected = item.choices?.find(choice => choice.id === item.choice_id);
  const available = item.choices ? [answerOptions[0], ...item.choices.map(choice => ({
    value:choice.id, decision:choice.decision,
    label:statusLabels.get(choice.decision)+" · "+choice.label,
  }))] : answerOptions;
  const options = available.map(option => ({
    ...option, disabled:reviewing || atLimit || ((option.decision ?? option.value) === decision.approved && (waiting || unavailable)),
  }));

  return <li hidden={hidden} data-item-id={item.id} tabIndex={-1}>
    {navigation && <ReportStep item={item} number={number} navigation={navigation} reviewing={reviewing}/>}
    <div className="report-note">
      <h3>{item.question}</h3>
      {(item.focus || note) && <details className="report-focus" open={!item.comparison}>
        <summary>검수할 지점</summary>
        {item.focus && <ReportMarkdown>{item.focus}</ReportMarkdown>}
        {note && <div className="report-body">{note}</div>}
      </details>}
    </div>
    {item.comparison && <div className="report-comparison">
      {Object.entries(sides).map(([side, label]) => {
        const src = hermesMediaUrl(item.comparison[side]);
        const title = item.id + " · " + label;
        return <figure key={side}>
          <figcaption><strong>{label}</strong><span>새 탭에서 열기</span></figcaption>
          <a href={src} target="_blank" rel="noopener noreferrer" aria-label={title+" 새 탭에서 열기"}>
            <img loading="lazy" decoding="async" src={src} alt={title} onError={() => setFailed(true)}
              onLoad={() => setLoaded(previous => new Set(previous).add(side))}/>
          </a>
        </figure>;
      })}
    </div>}
    {unavailable ? <p role="alert">비교 이미지를 확인할 수 없습니다. 파일을 확인하고 새로고침하세요.</p>
      : waiting && item.status === decision.pending && <p role="status">비교 이미지를 모두 불러오면 승인할 수 있습니다.</p>}
    {item.status === decision.pending ?
      <div className={item.choices ? "report-options report-custom-options" : "report-options"}>
        <strong>판단</strong>
        <SegmentedControl label={"판단 선택지 ("+item.id+")"} value={value} options={options} onChange={onChange}/>
      </div> :
      <StatusTag tone={itemTone[item.status]}>{statusLabels.get(item.status) ?? "상태 확인 필요"}{selected && " · "+selected.label}</StatusTag>}
    {atLimit && item.status === decision.pending &&
      <p>최대 {reviewLimit}건을 선택했습니다. 먼저 답변을 확정하거나 기존 선택을 해제하세요.</p>}
    <ReviewMemo reportId={reportId} item={item} reviewing={reviewing} memoSaves={memoSaves} onMemoSaved={onMemoSaved}/>
    {item.result && <p className="report-result">{item.result}</p>}
  </li>;
}

// 처음부터 모든 문항의 마크다운과 사진을 만들지 않는다. 열어 본 문항은 초안과 로드 상태를 보존한다.
const VisitedItem = React.memo(function VisitedItem({hidden, onSelect, ...props}) {
  const [visited, setVisited] = useState(!hidden);
  React.useLayoutEffect(() => {
    if (!hidden) setVisited(true);
  }, [hidden]);
  if (hidden && !visited) return null;
  return <ReportItem {...props} hidden={hidden} onChange={value => onSelect(props.item.id, value)}/>;
});

const tags = new Set("article section h1 h2 h3 h4 p br hr ul ol li dl dt dd strong em b i pre code blockquote table caption thead tbody tr th td details summary span div".split(" "));

const headingLevels = new Map([["h1","h3"], ["h2","h3"], ["h3","h4"], ["h4","h5"]]);

// 비활성 템플릿에서 허용한 본문 요소와 텍스트만 다시 만든다. 원문 속성은 전달하지 않는다.
function renderBody({html, items, body_format}) {
  if (body_format === markdownFormat) {
    return {body:[<ReportMarkdown key={markdownFormat}>{html}</ReportMarkdown>], notes:new Map()};
  }
  const template = document.createElement("template");
  template.innerHTML = html;
  function renderNode(node, key) {
    if (node.nodeType === Node.TEXT_NODE) return node.textContent;
    if (!tags.has(node.localName)) return null;
    return React.createElement(headingLevels.get(node.localName) ?? node.localName, {key}, ...Array.from(node.childNodes, renderNode));
  }
  const notes = extractQuestionNotes(template.content, items);
  return {
    body:Array.from(template.content.childNodes, renderNode),
    notes:new Map(Array.from(notes, ([id, node]) => [id, Array.from(node.childNodes, renderNode)])),
  };
}

// 이전 게이트웨이에서만 상세를 순차 조회한다. 한 건 실패해도 나머지 목록은 유지한다.
async function loadMissingProgress(reports, signal, setData) {
  for (const row of reports) {
    if (signal.aborted) return;
    if (row.progress !== undefined) continue;
    let progress;
    try {
      const report = await managementCommand(HERMES_AGENT_SERVICE, commands.get, {report_id:row.report_id}, {signal});
      progress = countProgress(report.items);
    } catch {
      progress = null;
    }
    if (!signal.aborted) setData(current => ({
      reports:current.reports.map(entry => entry === row ? {...entry, progress} : entry),
    }));
  }
}

export function ReportOverview({progress, answers}) {
  if (!progress) return <ReportProgress progress={progress}/>;
  const confirmed = progress.approved + progress.rejected;
  const remaining = progress.total - confirmed - answers.length;
  return <section className="report-overview" aria-label="검수 진행률">
    <div className="report-counts">
      <strong>답변 확정 {confirmed} / {progress.total}</strong>
      <span>승인 {progress.approved}</span>
      <span>반려 {progress.rejected}</span>
      <span>확정 전 선택 {answers.length}</span>
      <span>미선택 {remaining}</span>
    </div>
    <progress aria-label="확정한 답변" value={confirmed} max={progress.total || 1}/>
    {progress.approved > 0 && <span className="report-meta">AI 처리 완료 {progress.done} / {progress.approved} · 처리 중 {progress.processing}</span>}
  </section>;
}

function loadComparison(path) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve();
    image.onerror = reject;
    image.src = hermesMediaUrl(path);
  });
}

export default function ReportReview() {
  const id = new URLSearchParams(location.search).get(reportKey);
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState(null);
  const [choices, setChoices] = useState(new Map());
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [memoSaves] = useState(() => new Map());
  const [preparing, setPreparing] = useState(false);
  const [checking, setChecking] = useState(false);
  const [previousChoices, setPreviousChoices] = useState(null);
  const listHref = id && listQuery(readListQuery(location.search), {focus:id});
  const reviewRef = useRef(null);
  const triggerRef = useRef(null);
  const resultRef = useRef(null);
  const submitting = useRef(false);
  const sections = useMemo(() => id && data ? renderBody(data) : null, [id, data]);
  const answers = id && data ? selectedAnswers(data.items, choices) : [];
  const navigation = useReportItems(id && data ? data.items : [], choices);
  const progress = id && data ? countProgress(data.items) : null;
  const bulkActions = id && data ? [decision.approved, decision.rejected].map(target => ({
    target, candidates:bulkCandidates(data.items, choices, target),
  })) : [];
  const hasPending = id && data?.items.some(item => item.status === decision.pending);

  useEffect(() => {
    setError("");
    setLoading(true);
    const controller = new AbortController();
    const {signal} = controller;
    managementCommand(HERMES_AGENT_SERVICE, id ? commands.get : commands.list,
      id ? {report_id:id} : {}, {signal})
      .then(response => {
        if (signal.aborted) return;
        setData(response);
        if (!id) return loadMissingProgress(response.reports, signal, setData);
      }).catch(problem => {
        if (!signal.aborted) setError(requestErrorMessage(problem));
      }).finally(() => {
        if (!signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [id, revision]);

  useEffect(() => {
    if (reviewing) reviewRef.current?.focus();
    else if (message) resultRef.current?.focus();
  }, [reviewing, message]);

  useEffect(() => {
    function warnBeforeLeaving(event) {
      if (!choices.size && !memoSaves.size) return;
      event.preventDefault();
      event.returnValue = true;
    }
    window.addEventListener("beforeunload", warnBeforeLeaving);
    return () => window.removeEventListener("beforeunload", warnBeforeLeaving);
  }, [choices.size, memoSaves]);

  const updateMemo = React.useCallback(updated => {
    setData(current => ({...current, items:current.items.map(item => item.id === updated.id ?
      {...item, memo:updated.memo, memo_revision:updated.memo_revision} : item)}));
  }, []);

  const choose = React.useCallback((itemId, value) => {
    setPreviousChoices(null);
    navigation.remember(itemId);
    setChoices(previous => {
      if (!canChooseItem(previous, itemId)) return previous;
      const next = new Map(previous);
      if (value === decision.pending) next.delete(itemId);
      else next.set(itemId, value);
      return next;
    });
    setMessage("");
  }, [navigation.remember]);

  async function chooseAll(target, candidates) {
    if (submitting.current || !candidates.length) return;
    submitting.current = true;
    setMessage("");
    setError("");
    try {
      if (target === decision.approved) {
        setChecking(true);
        const failures = await checkBulkComparisons(candidates, loadComparison);
        if (failures.length) {
          setError("비교 이미지를 불러오지 못해 일괄 승인을 적용하지 않았습니다. 파일을 확인한 뒤 다시 시도하세요. " + failures.join(", "));
          return;
        }
      }
      const next = new Map(choices);
      for (const {item, value} of candidates) next.set(item.id, value);
      setPreviousChoices(choices);
      setChoices(next);
    } finally {
      setChecking(false);
      submitting.current = false;
    }
  }

  async function reviewAnswers() {
    if (submitting.current || !answers.length) return;
    submitting.current = true;
    setPreparing(true);
    setError("");
    try {
      if (!await savePendingMemos(memoSaves, navigation.reveal)) {
        setError("메모 저장을 완료하지 못했습니다. 항목별 저장 상태를 확인한 뒤 다시 검토하세요.");
        return;
      }
      setReviewing(true);
    } finally {
      submitting.current = false;
      setPreparing(false);
    }
  }

  async function saveAnswers() {
    if (submitting.current || !reviewing || !answers.length) return;
    submitting.current = true;
    setSaving(true);
    setError("");
    try {
      const response = await managementCommand(HERMES_AGENT_SERVICE, commands.answer, {
        report_id:id, answers:answers.map(({id, decision, choice_id}) => choice_id ? {id, decision, choice_id} : {id, decision}),
      });
      setData(response);
      setPreviousChoices(null);
      setChoices(new Map());
      setMessage(answers.length+"건을 확정했습니다. "+describeProgress(countProgress(response.items)));
      setReviewing(false);
    } catch (problem) {
      setError(requestErrorMessage(problem));
    } finally {
      submitting.current = false;
      setSaving(false);
    }
  }

  return <div className="report-page">
    <nav className="ui-action-row" aria-label="리포트 탐색">
      {id && <ButtonLink icon="previous" href={listHref}>리포트 목록</ButtonLink>}
      {(id || !data) && <ButtonLink icon="refresh" href={location.href}>새로고침</ButtonLink>}
      <ConversationLink/>
    </nav>
    {!data && !error && <p role="status">리포트를 불러오는 중…</p>}
    {!data && error && <p role="alert">{error} 새로고침으로 다시 시도하세요.</p>}
    {data && !id && <ReportList reports={data.reports} search={location.search}
      loading={loading} error={error} refresh={() => setRevision(value => value + 1)}/>}
    {data && id && <>
      <GeneratorSectionCard defaultOpen title={data.title} summary={id}>
        <ReportOverview progress={progress} answers={answers}/>
        {sections.body.some(node => typeof node === "string" ? node.trim() : node) && <div className="report-body" tabIndex={0} role="region" aria-label="리포트 본문">{sections.body}</div>}
      </GeneratorSectionCard>
      <GeneratorSectionCard defaultOpen title="검수 항목" summary={answers.length ? "확정 전 "+answers.length+"건" : describeProgress(progress)}>
        {hasPending && !reviewing && !preparing && <section className="report-bulk" aria-label="일괄 판단">
          <div>
            <strong>리포트 전체 · 일괄 선택</strong>
            <p>검색 결과 밖도 포함해 문항 순서대로 기존 선택과 합쳐 최대 {reviewLimit}건까지 선택합니다. 같은 판단에 여러 안이 있으면 직접 선택하세요.</p>
          </div>
          {checking ? <p role="status">승인할 문항의 비교 이미지를 확인하고 있습니다.</p> :
            <div className="ui-action-row">
              {bulkActions.map(({target, candidates}) => {
                return <ActionButton key={target} onClick={() => chooseAll(target, candidates)}
                  disabled={!candidates.length}>
                  일괄 {statusLabels.get(target)} ({candidates.length}건)
                </ActionButton>;
              })}
              {previousChoices && <ActionButton onClick={() => {
                setChoices(previousChoices);
                setPreviousChoices(null);
                setError("");
              }}>일괄 선택 취소</ActionButton>}
            </div>}
          {!checking && choices.size < reviewLimit && bulkActions.some(action => !action.candidates.length) &&
            <small>0건인 판단은 대상이 없습니다. 기존 선택은 문항에서 수정할 수 있습니다.</small>}
          {error && <p role="alert">{error}</p>}
        </section>}
        <ReportItemNavigation navigation={navigation} choices={choices} disabled={reviewing || preparing || checking} review={reviewAnswers}/>
        {/* 페이지 밖의 초안과 저장 콜백은 답변 검토가 끝날 때까지 유지한다. */}
        <ol className="report-rows" ref={navigation.list}>
          {data.items.map((item,index) => <VisitedItem atLimit={!canChooseItem(choices, item.id)} number={index+1} navigation={navigation.visibleIds.has(item.id) ? navigation : undefined} hidden={!navigation.visibleIds.has(item.id)}
            onMemoSaved={updateMemo} key={JSON.stringify([id,item.id])} reportId={id} item={item} note={sections.notes.get(item.id)} reviewing={reviewing || preparing || checking} memoSaves={memoSaves}
            value={choices.get(item.id) ?? decision.pending} onSelect={choose}/>)}
        </ol>

        {hasPending && !reviewing && <ActionButton buttonRef={triggerRef} variant="primary"
          reasons={[checking && "이미지 확인 후 검토할 수 있습니다.", preparing && "메모를 저장하고 있습니다.", !answers.length && "승인 또는 반려를 선택하면 답변을 검토할 수 있습니다."]}
          onClick={reviewAnswers}>선택한 답변 검토 ({answers.length}건)</ActionButton>}
      </GeneratorSectionCard>
      {reviewing && <ReviewLayout label="답변 확정 전 확인" ref={reviewRef} className="ui-focus-target">
        <h2>답변 {answers.length}건 확인</h2>
        <div className="report-counts">
          {[decision.approved, decision.rejected].map(target => <StatusTag key={target} tone={itemTone[target]}>
            {statusLabels.get(target)} {answers.filter(answer => answer.decision === target).length}건
          </StatusTag>)}
        </div>
        <p>확정한 답변은 변경할 수 없습니다. 선택을 바꾸려면 취소하세요.</p>
        <ul className="report-confirm-list">{answers.map(answer => <li key={answer.id}>
          <StatusTag tone={itemTone[answer.decision]}>{statusLabels.get(answer.decision)}{answer.label && " · "+answer.label}</StatusTag> · {answer.question} ({answer.id})
        </li>)}</ul>
        {error && <p role="alert">{error} 선택은 유지됩니다. 저장 여부가 불확실하면 새로고침해 확인하세요.</p>}
        {saving && <p role="status">답변을 저장하고 있습니다. 잠시 기다려 주세요.</p>}
        <ReviewActions>
          <ActionButton variant="primary" disabled={saving} onClick={saveAnswers}>답변 확정</ActionButton>
          <ActionButton disabled={saving} onClick={() => {
            setReviewing(false);
            setError("");
            requestAnimationFrame(() => triggerRef.current?.focus());
          }}>취소</ActionButton>
        </ReviewActions>
      </ReviewLayout>}
      {message && <p ref={resultRef} tabIndex={-1} role="status">{message}</p>}
      {!saving && !preparing && <ButtonLink icon="previous" href={listHref}>리포트 목록 가기</ButtonLink>}
    </>}
  </div>;
}

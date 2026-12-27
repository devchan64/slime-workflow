import React, {useEffect, useMemo, useRef, useState} from "react";
import {managementCommand} from "../managementCommand.js";
import {HERMES_AGENT_SERVICE} from "../hermesQueryCommands.mjs";
import {requestErrorMessage} from "../requestError.mjs";
import {lookupId, lookupQuery} from "../managementLookupPages.mjs";

import {extractQuestionNotes} from "./reportSections.mjs";
import {hermesMediaUrl} from "../managementPaths.mjs";
import ActionButton from "../ActionButton.jsx";
import ButtonLink from "../ButtonLink.jsx";
import ConversationLink from "../ConversationLink.jsx";
import GeneratorSectionCard from "../GeneratorSectionCard.jsx";
import {ReviewLayout, ReviewActions} from "../ReviewLayout.jsx";
import SegmentedControl from "../SegmentedControl.jsx";
import {answerOptions, countProgress, decision, describeProgress, selectedAnswers, statusLabels} from "./reportProgress.mjs";

const commands = {list:"hermes-report-list", get:"hermes-report-get", answer:"hermes-report-answer"};
const reportKey = "report";

const comparisonSides = {before:"변경 전", after:"후보"};

export function ReportItem({item, note, value, reviewing, onChange}) {
  const [loaded, setLoaded] = useState(new Set());
  const [failed, setFailed] = useState(false);
  const hasComparison = item.comparison !== undefined;
  const unavailable = hasComparison && (!item.comparison || failed);
  const waiting = hasComparison && loaded.size < Object.keys(comparisonSides).length;
  const options = answerOptions.map(option => ({
    ...option, disabled:reviewing || (option.value === decision.approved && (waiting || unavailable)),
  }));

  return <li>
    {note && <div className="report-note">
      <h3>{item.question}</h3>
      <div>{note}</div>
    </div>}
    {item.comparison && <div className="report-comparison">
      {Object.entries(comparisonSides).map(([side, label]) => {
        const src = hermesMediaUrl(item.comparison[side]);
        const title = item.id + " · " + label;
        return <figure key={side}>
          <figcaption>{title} · 새 탭에서 열기</figcaption>
          <a href={src} target="_blank" rel="noopener noreferrer" aria-label={title+" 새 탭에서 열기"}>
            <img src={src} alt={title} onError={() => setFailed(true)}
              onLoad={() => setLoaded(previous => new Set(previous).add(side))}/>
          </a>
        </figure>;
      })}
    </div>}
    {unavailable ? <p role="alert">비교 이미지를 확인할 수 없습니다. 파일을 확인하고 새로고침하세요.</p>
      : waiting && <p role="status">두 이미지를 불러오면 승인할 수 있습니다.</p>}
    {item.status === decision.pending ?
      <SegmentedControl label={(note ? "답변" : item.question)+" ("+item.id+")"} value={value} options={options} onChange={onChange}/> :
      <><div>{!note && item.question} <span className="report-meta">({item.id})</span></div>
        <strong>{statusLabels.get(item.status) ?? "상태 확인 필요"}</strong></>}
    {item.result && <p className="report-result">{item.result}</p>}
  </li>;
}

const tags = new Set("article section h1 h2 h3 h4 p br hr ul ol li dl dt dd strong em b i pre code blockquote table caption thead tbody tr th td details summary span div".split(" "));

// 비활성 템플릿에서 허용한 본문 요소와 텍스트만 다시 만든다. 원문 속성은 전달하지 않는다.
function renderBody({html, items}) {
  const template = document.createElement("template");
  template.innerHTML = html;
  function renderNode(node, key) {
    if (node.nodeType === Node.TEXT_NODE) return node.textContent;
    if (!tags.has(node.localName)) return null;
    return React.createElement(node.localName, {key}, ...Array.from(node.childNodes, renderNode));
  }
  const notes = extractQuestionNotes(template.content, items);
  return {
    body:Array.from(template.content.childNodes, renderNode),
    notes:new Map(Array.from(notes, ([id, node]) => [id, Array.from(node.childNodes, renderNode)])),
  };
}

function Progress({progress}) {
  return <div className="report-progress">
    <strong>{describeProgress(progress)}</strong>
    {progress && <>
      <span>승인 {progress.approved} · 반려 {progress.rejected}</span>
      {progress.approved > 0 && <span>AI 처리 완료 {progress.done}/{progress.approved}
        {progress.processing > 0 && " · 처리 중 " + progress.processing}</span>}
    </>}
  </div>;
}

function ReportList({reports}) {
  const [search, setSearch] = useState("");
  const term = search.trim().toLowerCase();
  const visible = reports.filter(row => [row.title, row.report_id].some(text => text.toLowerCase().includes(term)));
  if (!reports.length) return <p>등록된 리포트가 없습니다.</p>;
  return <GeneratorSectionCard defaultOpen title="리포트 목록" summary={visible.length+"건 · 최신 등록순"}>
    <label className="ui-control-panel">제목 또는 리포트 ID 검색
      <input type="search" value={search} onChange={event => setSearch(event.target.value)}/>
    </label>
    {!visible.length && <p role="status">검색 결과가 없습니다. 검색어를 바꿔 보세요.</p>}
    <ul className="report-rows">
      {visible.map(row => <li key={row.report_id}>
        <div>
          <a className="report-title" href={row.path}>{row.title}</a>
          <div className="report-meta">{row.report_id} · <time dateTime={row.created_at}>
            {new Date(row.created_at).toLocaleString("ko-KR")}</time></div>
        </div>
        {row.progress === undefined ? <span>답변 상태 조회 중…</span> : <Progress progress={row.progress}/>}
      </li>)}
    </ul>
  </GeneratorSectionCard>;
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

export default function ReportReview() {
  const id = new URLSearchParams(location.search).get(reportKey);
  const [data, setData] = useState(null);
  const [choices, setChoices] = useState(new Map());
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const reviewRef = useRef(null);
  const triggerRef = useRef(null);
  const resultRef = useRef(null);
  const submitting = useRef(false);
  const sections = useMemo(() => id && data ? renderBody(data) : null, [id, data]);
  const answers = id && data ? selectedAnswers(data.items, choices) : [];
  const hasPending = id && data?.items.some(item => item.status === decision.pending);

  useEffect(() => {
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
      });
    return () => controller.abort();
  }, [id]);

  useEffect(() => {
    if (reviewing) reviewRef.current?.focus();
    else if (message) resultRef.current?.focus();
  }, [reviewing, message]);

  useEffect(() => {
    if (!choices.size) return;
    function warnBeforeLeaving(event) {
      event.preventDefault();
      event.returnValue = true;
    }
    window.addEventListener("beforeunload", warnBeforeLeaving);
    return () => window.removeEventListener("beforeunload", warnBeforeLeaving);
  }, [choices.size]);

  function choose(itemId, value) {
    const next = new Map(choices);
    if (value === decision.pending) next.delete(itemId);
    else next.set(itemId, value);
    setChoices(next);
    setMessage("");
  }

  async function saveAnswers() {
    if (submitting.current || !reviewing || !answers.length) return;
    submitting.current = true;
    setSaving(true);
    setError("");
    try {
      const response = await managementCommand(HERMES_AGENT_SERVICE, commands.answer, {
        report_id:id, answers:answers.map(({id, decision}) => ({id, decision})),
      });
      setData(response);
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
      {id && <ButtonLink icon="previous" href={lookupQuery(lookupId.reports)}>리포트 목록</ButtonLink>}
      <ButtonLink icon="refresh" href={location.href}>새로고침</ButtonLink>
      <ConversationLink/>
    </nav>
    {!data && !error && <p role="status">리포트를 불러오는 중…</p>}
    {!data && error && <p role="alert">{error} 새로고침으로 다시 시도하세요.</p>}
    {data && !id && <ReportList reports={data.reports}/>}
    {data && id && <>
      <GeneratorSectionCard defaultOpen title={data.title} summary={id}>
        <div className="report-body" tabIndex={0} role="region" aria-label="리포트 본문">{sections.body}</div>
      </GeneratorSectionCard>
      <GeneratorSectionCard defaultOpen title="검수 항목" summary={describeProgress(countProgress(data.items))}>
        {hasPending && <p>선택한 항목만 확정됩니다. 미응답은 나중에 답변할 수 있습니다.</p>}
        <ol className="report-rows">
          {data.items.map(item => <ReportItem key={item.id} item={item} note={sections.notes.get(item.id)} reviewing={reviewing}
            value={choices.get(item.id) ?? decision.pending} onChange={value => choose(item.id, value)}/>)}
        </ol>
        {hasPending && !reviewing && <ActionButton buttonRef={triggerRef} variant="primary"
          reasons={[!answers.length && "승인 또는 반려를 선택하면 답변을 검토할 수 있습니다."]}
          onClick={() => setReviewing(true)}>선택한 답변 검토 ({answers.length}건)</ActionButton>}
      </GeneratorSectionCard>
      {reviewing && <ReviewLayout label="답변 확정 전 확인" ref={reviewRef} className="ui-focus-target">
        <h2>답변 {answers.length}건 확인</h2>
        <p>확정한 답변은 변경할 수 없습니다. 선택을 바꾸려면 취소하세요.</p>
        <ul>{answers.map(answer => <li key={answer.id}>
          <strong>{statusLabels.get(answer.decision)}</strong> · {answer.question} ({answer.id})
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
    </>}
  </div>;
}

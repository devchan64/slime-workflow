import React, {useEffect, useId, useRef, useState} from "react";
import ButtonLink from "../ButtonLink.jsx";
import GalleryCard, {GalleryLayout} from "../GalleryCard.jsx";
import GalleryToolbar from "../GalleryToolbar.jsx";
import GalleryPagination from "../GalleryPagination.jsx";
import GalleryIconButton from "../GalleryIconButton.jsx";
import GeneratorSectionCard from "../GeneratorSectionCard.jsx";
import SegmentedControl from "../SegmentedControl.jsx";
import StatusTag from "../StatusTag.jsx";
import {answerState, classifyAnswers, describeProgress, filterOptions, progressTone} from "./reportProgress.mjs";
import {listQuery, pageSizes, readListQuery, reportPage, returnTarget} from "./reportList.mjs";

export function ReportProgress({progress}) {
  if (progress === undefined) return <StatusTag tone="running">답변 상태 조회 중…</StatusTag>;
  if (!progress) return <StatusTag>답변 상태 확인 불가</StatusTag>;
  const confirmed = progress.approved + progress.rejected;
  const remaining = progress.total - confirmed;
  return <div className="report-progress">
    <div className="report-card-state">
      <StatusTag tone={progressTone[classifyAnswers(progress)]}>{describeProgress(progress)}</StatusTag>
      {remaining > 0 && <strong>미응답 {remaining}건</strong>}
    </div>
    <progress aria-label="확정한 답변" value={confirmed} max={progress.total || 1}/>
    <div className="report-card-stats">
      <span>승인 {progress.approved} · 반려 {progress.rejected}</span>
      {progress.approved > 0 && <span>AI 처리 완료 {progress.done}/{progress.approved}
        {progress.processing > 0 && " · 처리 중 " + progress.processing}</span>}
    </div>
  </div>;
}

const registrationTime = new Intl.DateTimeFormat("ko-KR", {
  year:"numeric", month:"2-digit", day:"2-digit", hour:"2-digit", minute:"2-digit", hourCycle:"h23",
});

function formatRegistration(value) {
  const date = new Date(value);
  return value && Number.isFinite(date.getTime()) ? registrationTime.format(date) : "시각 미확인";
}

function ReportPageJump({page, pages, disabled, hintId, move}) {
  function submit(event) {
    event.preventDefault();
    if (disabled) return;
    const input = event.currentTarget.elements.page;
    const target = Math.max(1, Math.min(pages, input.valueAsNumber));
    input.value = String(target);
    move(target);
  }

  return <form className="report-page-jump" onSubmit={submit}>
    <input type="number" name="page" aria-label="이동할 리포트 페이지" required
      defaultValue={page} disabled={disabled} aria-describedby={disabled ? hintId : undefined}/>
    <span>/ {pages}</span>
    <button type="submit" disabled={disabled} aria-describedby={disabled ? hintId : undefined}>이동</button>
  </form>;
}

export default function ReportList({reports, refresh, loading, error, search}) {
  const [query, setQuery] = useState(() => readListQuery(search));
  const [outside, setOutside] = useState(false);
  const [draft, setDraft] = useState(query.term);
  const searchRef = useRef(null);
  const navRef = useRef(null);
  const galleryRef = useRef(null);
  const restore = useRef(returnTarget(search));
  const hintId = useId();
  const result = reportPage(reports, query, restore.current);
  const dirty = draft.trim() !== query.term;
  const waiting = reports.some(row => row.progress === undefined);
  const failed = reports.filter(row => row.progress === null).length;
  const busy = loading || waiting;
  const current = {...query, page:result.page};
  const options = busy ? filterOptions : filterOptions.map(({value, label}) => ({
    value, label:<>{label} <span>{result.counts[value]}</span></>,
  }));
  const otherStates = !result.total && result.counts[answerState.all] > 0;

  useEffect(() => {
    if (busy) return;
    if (query.page !== result.page) {
      const corrected = {...query, page:result.page};
      setQuery(corrected);
      window.history.replaceState(window.history.state, "", listQuery(corrected));
    }
    if (!restore.current) return;
    const target = Array.from(galleryRef.current.querySelectorAll("a")).find(link =>
      link.dataset.reportId === restore.current);
    setOutside(!target);
    (target ?? searchRef.current)?.focus();
    restore.current = null;
  }, [busy, query, result.page]);

  function changeQuery(changes) {
    restore.current = null;
    const next = {...query, page:1, ...changes};
    setOutside(false);
    setQuery(next);
    window.history.replaceState(window.history.state, "", listQuery(next));
  }

  function move(page) {
    changeQuery({page});
    requestAnimationFrame(() => {
      if (document.activeElement === document.body || document.activeElement?.disabled) {
        navRef.current?.querySelector("button:enabled")?.focus();
      }
    });
  }

  function submit(event) {
    event.preventDefault();
    if (busy) return;
    if (dirty) changeQuery({term:draft.trim()});
    else refresh();
  }

  const hint = busy ? "답변 상태를 조회하고 있습니다." :
    dirty ? "검색어를 적용하면 페이지를 이동할 수 있습니다." :
    !reports.length ? "등록된 리포트가 없습니다." :
    otherStates ? "이 상태에 해당하는 리포트가 없습니다. 전체를 선택하면 다른 상태의 결과를 볼 수 있습니다." :
    !result.total ? "조건에 맞는 리포트가 없습니다. 검색어 또는 답변 상태를 변경하세요." :
    result.pages === 1 ? "표시할 다른 페이지가 없습니다." :
    result.page === 1 ? "첫 페이지입니다." : result.page === result.pages ? "마지막 페이지입니다." : "";

  return <GeneratorSectionCard defaultOpen title="리포트 목록" summary={reports.length+"건 · 최신 등록순"}>
    <div className="ui-control-panel report-list-controls">
      <SegmentedControl label="답변 상태" options={options} value={query.state}
        onChange={state => changeQuery({state})}/>
      <form className="report-search" onSubmit={submit}>
        <GalleryToolbar search={<label>제목 또는 리포트 ID 검색
          <input type="search" ref={searchRef} placeholder="작품명, 장 번호 또는 리포트 ID" value={draft} onChange={event => setDraft(event.target.value)}/>
        </label>} actions={<>
          <GalleryIconButton type="submit" icon={dirty ? "search" : "refresh"}
            label={dirty ? "리포트 조회" : "목록 새로고침"} disabled={busy}/>
          <GalleryIconButton icon="clear" label="검색 및 답변 상태 초기화" onClick={() => {
            setDraft("");
            changeQuery({term:"", state:answerState.all});
            searchRef.current.focus();
          }}/>
        </>} pageSize={<label>페이지 크기
          <select value={query.size} onChange={event => {
            const size = Number(event.target.value);
            changeQuery({size, page:result.first ? Math.ceil(result.first / size) : 1});
          }}>
            {pageSizes.map(size => <option value={size} key={size}>{size}개</option>)}
          </select>
        </label>}/>
        {dirty && <p role="status">검색어가 바뀌었습니다. 조회 버튼 또는 Enter로 적용하세요.</p>}
      </form>
      {outside && <p role="status">방금 본 리포트가 현재 결과에 없습니다. 전체를 선택하거나 검색을 초기화하세요.</p>}
      {error && <p role="alert">{error} 기존 목록을 유지했습니다. 새로고침으로 다시 시도하세요.</p>}
      {failed > 0 && <p role="alert">답변 상태를 확인하지 못한 {failed}건은 전체에서만 표시합니다. 목록을 새로고침하세요.</p>}
      {otherStates && !busy && !dirty && <div className="ui-action-row">
        <button type="button" onClick={() => {
          changeQuery({state:answerState.all});
          searchRef.current.focus();
        }}>전체 상태에서 보기 ({result.counts[answerState.all]}건)</button>
      </div>}
      <GalleryPagination navRef={navRef} label="리포트 페이지 이동" hintId={hintId} hint={hint}
        count={result.pages > 1 ? "검색 결과 "+result.first+"–"+result.last+" / "+result.total+"건" : "검색 결과 "+result.total+"건"}
        range={result.pages > 1 ?
          <ReportPageJump key={[result.page, result.pages, query.state, query.term, query.size].join("/")}
            page={result.page} pages={result.pages} disabled={busy || dirty} hintId={hintId} move={move}/> :
          result.total ? "1 / 1" : "0건"}
        previous={{label:"이전 페이지", disabled:busy || dirty || result.page === 1, onClick:() => move(result.page-1)}}
        next={{label:"다음 페이지", disabled:busy || dirty || result.page >= result.pages, onClick:() => move(result.page+1)}}/>
    </div>
    <div ref={galleryRef}>
      <GalleryLayout className="report-cards" role="group" aria-label="리포트 검색 결과">
        {result.rows.map(row => <GalleryCard key={row.report_id} id={row.report_id} identifierLabel="리포트 ID"
          aria-label={row.title} preview={<div className="gallery-card-caption">
            <div className="report-card-heading">
              <h3>{row.title}</h3>
              <time className="report-meta" dateTime={row.created_at}>등록 {formatRegistration(row.created_at)}</time>
            </div>
            <ReportProgress progress={row.progress}/>
          </div>}
          action={<ButtonLink icon="next" data-report-id={row.report_id} aria-label={row.title+" 상세 보기"}
            href={listQuery(current, {report:row.report_id})}>상세 보기</ButtonLink>}/>)}
      </GalleryLayout>
    </div>
  </GeneratorSectionCard>;
}

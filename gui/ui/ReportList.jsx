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
  if (progress === undefined) return <span>답변 상태 조회 중…</span>;
  return <div className="report-progress">
    <StatusTag tone={progressTone[classifyAnswers(progress)]}>{describeProgress(progress)}</StatusTag>
    {progress && <>
      <span>승인 {progress.approved} · 반려 {progress.rejected}</span>
      {progress.approved > 0 && <span>AI 처리 완료 {progress.done}/{progress.approved}
        {progress.processing > 0 && " · 처리 중 " + progress.processing}</span>}
    </>}
  </div>;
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
  const result = reportPage(reports, query);
  const dirty = draft.trim() !== query.term;
  const waiting = reports.some(row => row.progress === undefined);
  const failed = reports.filter(row => row.progress === null).length;
  const busy = loading || waiting;
  const current = {...query, page:result.page};

  useEffect(() => {
    if (busy || !restore.current) return;
    const target = Array.from(galleryRef.current.querySelectorAll("a")).find(link =>
      link.dataset.reportId === restore.current);
    setOutside(!target);
    (target ?? searchRef.current)?.focus();
    restore.current = null;
  }, [busy]);

  function changeQuery(changes) {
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
    !result.total ? "조건에 맞는 리포트가 없습니다. 검색어 또는 답변 상태를 변경하세요." :
    result.pages === 1 ? "표시할 다른 페이지가 없습니다." :
    result.page === 1 ? "첫 페이지입니다." : result.page === result.pages ? "마지막 페이지입니다." : "";

  return <GeneratorSectionCard defaultOpen title="리포트 목록" summary={result.total+"건 · 최신 등록순"}>
    <div className="ui-control-panel">
      <SegmentedControl label="답변 상태" options={filterOptions} value={query.state}
        onChange={state => changeQuery({state})}/>
      <form className="report-search" onSubmit={submit}>
        <GalleryToolbar search={<label>제목 또는 리포트 ID 검색
          <input type="search" ref={searchRef} value={draft} onChange={event => setDraft(event.target.value)}/>
        </label>} actions={<>
          <GalleryIconButton type="submit" icon={dirty ? "search" : "refresh"}
            label={dirty ? "리포트 조회" : "목록 새로고침"} disabled={busy}/>
          <GalleryIconButton icon="clear" label="검색 및 답변 상태 초기화" onClick={() => {
            setDraft("");
            changeQuery({term:"", state:answerState.all});
            searchRef.current.focus();
          }}/>
        </>} pageSize={<label>페이지 크기
          <select value={query.size} onChange={event => changeQuery({size:Number(event.target.value)})}>
            {pageSizes.map(size => <option value={size} key={size}>{size}개</option>)}
          </select>
        </label>}/>
        {dirty && <p role="status">검색어가 바뀌었습니다. 조회 버튼 또는 Enter로 적용하세요.</p>}
      </form>
      {outside && <p role="status">방금 본 리포트가 현재 결과에 없습니다. 전체를 선택하거나 검색을 초기화하세요.</p>}
      {error && <p role="alert">{error} 기존 목록을 유지했습니다. 새로고침으로 다시 시도하세요.</p>}
      {failed > 0 && <p role="alert">답변 상태를 확인하지 못한 {failed}건은 전체에서만 표시합니다. 목록을 새로고침하세요.</p>}
      <GalleryPagination navRef={navRef} label="리포트 페이지 이동" hintId={hintId} hint={hint}
        count={"검색 결과 "+result.total+"건"} range={result.first+"–"+result.last+" / "+result.total}
        previous={{label:"이전 페이지", disabled:busy || dirty || result.page === 1, onClick:() => move(result.page-1)}}
        next={{label:"다음 페이지", disabled:busy || dirty || result.page >= result.pages, onClick:() => move(result.page+1)}}/>
    </div>
    <div ref={galleryRef}>
      <GalleryLayout role="group" aria-label="리포트 검색 결과">
        {result.rows.map(row => <GalleryCard key={row.report_id} id={row.report_id} identifierLabel="리포트 ID"
          aria-label={row.title} preview={<div className="gallery-card-caption">
            <strong>{row.title}</strong>
            <time className="report-meta" dateTime={row.created_at}>등록 {new Date(row.created_at).toLocaleString("ko-KR")}</time>
            <ReportProgress progress={row.progress}/>
          </div>}
          action={<ButtonLink icon="next" data-report-id={row.report_id} aria-label={row.title+" 상세 보기"}
            href={listQuery(current, {report:row.report_id})}>상세 보기</ButtonLink>}/>)}
      </GalleryLayout>
    </div>
  </GeneratorSectionCard>;
}

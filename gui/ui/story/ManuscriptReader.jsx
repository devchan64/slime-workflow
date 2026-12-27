import React, {useEffect, useMemo, useRef, useState} from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {managementRequestPaths} from "../../managementPaths.mjs";
import {indexDocument, manuscriptUrl, searchManuscripts, storyLabels} from "./manuscript.mjs";

const resultPageSize = 30;
const headingId = line => "manuscript-heading-" + line;
const headings = Object.fromEntries(["h1","h2","h3","h4","h5","h6"].map(Tag =>
  [Tag, ({node, children}) => <Tag id={headingId(node.position.start.line)} tabIndex={-1}>{children}</Tag>]
));

export default function ManuscriptReader({story, name, open, picker}) {
  const [documents, setDocuments] = useState([]);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(resultPageSize);
  const [target, setTarget] = useState(null);
  const content = useRef(null);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      setError("");
      const response = await fetch(managementRequestPaths.storyManuscript + story, {signal: controller.signal});
      const result = await response.json().catch(() => null);
      if (!response.ok || !Array.isArray(result) || !result.length) {
        throw Error(result?.error || "채택 원고를 읽지 못했습니다. 워크플로 GUI 연결을 확인하세요.");
      }
      if (!controller.signal.aborted) setDocuments(result);
    }
    load().catch(problem => { if (!controller.signal.aborted) setError(problem.message); });
    return () => controller.abort();
  }, [story, attempt]);

  const current = documents.find(doc => doc.name === name) || documents[0];
  const index = documents.indexOf(current);
  const results = useMemo(() => searchManuscripts(documents, query), [documents, query]);
  function navigate(doc, line = 1) {
    open(story, doc.name);
    setTarget({line});
  }
  useEffect(() => {
    if (!target) return;
    const heading = content.current?.querySelector("#" + headingId(target.line));
    heading?.focus({preventScroll: true});
    if (heading) content.current.scrollTop = heading.offsetTop;
  }, [target]);

  // 원고 안에서는 같은 편의 채택 문서만 연다. 검수본과 상대 파일 경로는 텍스트로 남긴다.
  const body = useMemo(() => current && <Markdown remarkPlugins={[remarkGfm]} skipHtml components={{
    ...headings,
    a: ({href, children}) => {
      const linked = documents.find(doc => doc.name === href);
      if (!linked) return <>{children}</>;
      return <a href={manuscriptUrl(location.href, story, href)} onClick={event => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        navigate(linked);
      }}>{children}</a>;
    },
  }}>{current.body}</Markdown>, [current, documents, story, open]);

  return <article className="generator-page-common story-workbench">
    <header><h1>캐릭터 스토리 편집기</h1>{picker}
      <p>{storyLabels[story]} 채택 원고 · 읽기 전용</p>
    </header>
    {error ? <p role="alert">{error} <button onClick={() => setAttempt(n => n + 1)}>다시 시도</button></p> :
      !current ? <p role="status">원고를 불러오는 중입니다…</p> : <>
      <section className="story-workbench-panel" aria-label="채택 원고 탐색">
        <div className="story-toolbar manuscript-tools">
          <label>원고 선택<select value={current.name} onChange={event => navigate(documents[event.target.selectedIndex])}>
            {documents.map(doc => <option key={doc.name} value={doc.name}>{doc.title}</option>)}
          </select></label>
          {current.name !== indexDocument && <button onClick={() => navigate(documents[0])}>진행 색인</button>}
          {index > 0 && <button onClick={() => navigate(documents[index - 1])}>이전 문서</button>}
          {index + 1 < documents.length && <button onClick={() => navigate(documents[index + 1])}>다음 문서</button>}
          <label>이 편 전체 검색<input type="search" placeholder="장면 번호, 인물, 대사" value={query}
            onChange={event => {setQuery(event.target.value); setLimit(resultPageSize);}}/></label>
        </div>
        {query.trim() && <>
          <p role="status">검색 결과 {results.length}줄 · 선택하면 해당 구간으로 이동합니다.</p>
          <div className="manuscript-results">{results.slice(0, limit).map(hit =>
            <button key={hit.doc.name + hit.line} onClick={() => navigate(hit.doc, hit.heading)}>
              <strong>{hit.doc.title}</strong> {hit.snippet}
            </button>)}
            {results.length > limit && <button onClick={() => setLimit(n => n + resultPageSize)}>더 보기</button>}
          </div>
        </>}
      </section>
      <section className="story-workbench-panel assistant-markdown manuscript-content" ref={content}>{body}</section>
    </>}
  </article>;
}

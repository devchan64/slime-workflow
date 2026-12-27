import { ReviewLayout, ReviewActions } from "../../../ReviewLayout.jsx";
import GalleryMarkerFilter, {markerLabel} from "../../../GalleryMarkerFilter.jsx";
import HistoryMarkerButton from "../../../HistoryMarkerButton.jsx";
import PaletteSheetPreview from "./PaletteSheetPreview.jsx";
import React, { useState, useRef, useEffect, useId } from "react";
import GalleryCard, { GalleryLayout, GalleryDetailButton } from "../../../GalleryCard.jsx";
import GalleryToolbar from "../../../GalleryToolbar.jsx";
import GalleryPagination from "../../../GalleryPagination.jsx";
import GalleryIconButton from "../../../GalleryIconButton.jsx";
import { focusGeneratorRegion } from "../../../GeneratorSectionNavigation.jsx";
import SpriteColorPalette from "./SpriteColorPalette.jsx";

function HistorySheetImage({ id, load, settings, thumbnail = false }) {
  const element = useRef(null);
  const [src, setSrc] = useState("");
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function fetchResult() {
      try {
        const png = await load(id, "result", controller.signal);
        if (!controller.signal.aborted) setSrc("data:image/png;base64," + png);
      } catch {
        if (!controller.signal.aborted) setError(true);
      }
    }
    let observer;
    if (thumbnail && typeof IntersectionObserver !== "undefined") {
      observer = new IntersectionObserver((entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          observer.disconnect();
          fetchResult();
        }
      });
      observer.observe(element.current);
    } else fetchResult();
    return () => {
      controller.abort();
      observer?.disconnect();
    };
  }, [id, load, retry, thumbnail]);
  if (error && !thumbnail)
    return (
      <button
        onClick={() => {
          setSrc("");
          setError(false);
          setRetry(retry + 1);
        }}
      >
        축소 결과 불러오기 실패 · 다시 시도
      </button>
    );
  if (src && !error && !thumbnail)
    return (
      <PaletteSheetPreview
        settings={settings}
        src={src}
        alt={"축소 후 시트 " + id}
        onError={() => setError(true)}
      />
    );
  return src && !error ? (
    <img className="history-card-image" alt="" src={src} onError={() => setError(true)} />
  ) : (
    <span ref={element} className={thumbnail ? "history-card-image-placeholder" : undefined}>
      {error ? "미리보기 없음" : "불러오는 중"}
    </span>
  );
}

function PaletteDeleteAction({ record, busy, onDelete }) {
  const [confirming, setConfirming] = useState(false);
  const [failure, setFailure] = useState("");
  const [pending, setPending] = useState(false);
  const buttonRef = useRef(null);
  if (!confirming)
    return (
      <button ref={buttonRef} disabled={busy} onClick={() => setConfirming(true)}>
        이력 삭제
      </button>
    );
  return (
    <ReviewLayout className="history-confirmation" label="생성 이력 삭제 확인">
      <p>
        {record.settings.name} · {record.id}
      </p>
      <p>
        이 이력에 저장된 원본 사본, 축소 전후 PNG, 팔레트와 설정을 영구 삭제합니다. 복구할 수 없습니다. 입력
        파일과 다운로드한 파일은 유지됩니다.
      </p>
      <ReviewActions>
        <button
          autoFocus
          disabled={pending}
          onClick={() => {
            setConfirming(false);
            setFailure("");
            requestAnimationFrame(() => buttonRef.current?.focus());
          }}
        >
          취소
        </button>
        <button
          disabled={busy || pending}
          onClick={async () => {
            setPending(true);
            setFailure("");
            try {
              await onDelete(record.id);
            } catch (error) {
              setFailure(error.message);
              setPending(false);
            }
          }}
        >
          {pending ? "삭제 중…" : "영구 삭제"}
        </button>
      </ReviewActions>
      {failure && <p role="alert">{failure}</p>}
    </ReviewLayout>
  );
}
export default function PaletteHistoryGallery({
  onDelete,
  onEditMask,
  editingId,
  onMarker,
  records,
  load,
  loading,
  error,
  busy,
  refresh,
  children,
}) {
  const [marker, setMarker] = useState(null);
  const [markerError, setMarkerError] = useState("");
  const markerFilterRef = useRef(null);
  async function toggleMarker(id, marked) {
    setMarkerError("");
    try {
      await onMarker(id, !marked);
      if (marker !== null) {
        if (selected === id) setSelected("");
        markerFilterRef.current?.focus();
      }
    } catch (error) {
      setMarkerError(error.message || "마커 저장에 실패했습니다.");
    }
  }
  const [deletionNotice, setDeletionNotice] = useState("");
  const [draft, setDraft] = useState("");
  const [query, setQuery] = useState(""),
    [size, setSize] = useState(5),
    [page, setPage] = useState(0),
    [selected, setSelected] = useState("");
  const detailRef = useRef(null),
    returnRef = useRef(null),
    searchRef = useRef(null);
  const detailId = useId(),
    hintId = useId();
  const pendingQuery = draft.trim() !== query;
  const matches = records.filter(
    ({ id, settings, marked }) =>
      (marker === null || Boolean(marked) === marker) &&
      (id + " " + settings.name).toLowerCase().includes(query.toLowerCase().trim()),
  );
  const pages = Math.ceil(matches.length / size),
    current = Math.max(0, Math.min(page, pages - 1));
  const visible = matches.slice(current * size, (current + 1) * size);
  const record = visible.find((item) => item.id === selected);
  function move(next) {
    setSelected("");
    setPage(next);
  }
  function search(text) {
    setDraft(text.trim());
    setQuery(text.trim());
    move(0);
  }
  function open(event, id) {
    returnRef.current = event.currentTarget.closest("article").querySelector(".history-item-toggle");
    setSelected(id);
    requestAnimationFrame(() => {
      if (detailRef.current) focusGeneratorRegion(detailRef.current);
    });
  }
  function close() {
    setSelected("");
    focusGeneratorRegion(returnRef.current?.isConnected ? returnRef.current : searchRef.current);
  }
  return (
    <>
      {deletionNotice && <p role="status">{deletionNotice}</p>}
      {markerError && <p role="alert">{markerError}</p>}
      <GalleryToolbar
        filter={
          <GalleryMarkerFilter
            ref={markerFilterRef}
            value={marker}
            count={records.filter((item) => item.marked).length}
            onChange={(next) => {
              setMarker(next);
              move(0);
            }}
          />
        }
        search={
          <label>
            파일명 또는 ID 검색{" "}
            <input
              ref={searchRef}
              type="search"
              placeholder="예: walk.png 또는 생성 ID"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  search(draft);
                }
              }}
            />
          </label>
        }
        actions={
          <>
            <GalleryIconButton icon="search" label="이력 조회" onClick={() => search(draft)} />
            <GalleryIconButton
              icon="clear"
              label="검색 초기화"
              onClick={() => {
                setMarker(null);
                search("");
                searchRef.current.focus();
              }}
            />
            <GalleryIconButton
              icon="refresh"
              label="이력 새로고침"
              disabled={busy || loading}
              onClick={refresh}
            />
          </>
        }
        pageSize={
          <label>
            페이지당 이력{" "}
            <select
              value={size}
              onChange={(e) => {
                setSize(Number(e.target.value));
                move(0);
              }}
            >
              {[5, 10, 20, 30].map((n) => (
                <option key={n} value={n}>
                  {n}건
                </option>
              ))}
            </select>
          </label>
        }
      />
      <small role="status">
        조회 조건 · {markerLabel(marker)} · {query || "모든 파일"}
        {pendingQuery && " · 변경한 검색어를 적용하려면 조회를 누르거나 Enter를 입력하세요."}
      </small>
      {loading ? (
        <p role="status">이력을 불러오는 중입니다.</p>
      ) : (
        busy && <p role="status">처리가 끝나면 이력을 새로고침하거나 수정할 수 있습니다.</p>
      )}
      {error && <p role="alert">{error}</p>}
      <GalleryPagination
        label="생성 이력 페이지 이동"
        className="building-guides-pages"
        hintId={hintId}
        count={`검색 결과 ${matches.length}건 · 전체 ${records.length}건`}
        range={`${pages ? current + 1 : 0} / ${pages} 페이지`}
        previous={{
          label: "이전 페이지",
          disabled: pendingQuery || current === 0,
          onClick: () => move(current - 1),
        }}
        next={{
          label: "다음 페이지",
          disabled: pendingQuery || current + 1 >= pages,
          onClick: () => move(current + 1),
        }}
        hint={
          pendingQuery
            ? "변경한 검색어를 조회하거나 초기화하면 페이지를 이동할 수 있습니다."
            : pages <= 1
              ? "표시할 다른 페이지가 없습니다."
              : !current
                ? "첫 페이지입니다."
                : current + 1 === pages
                  ? "마지막 페이지입니다."
                  : ""
        }
      />
      {!loading && !error && !visible.length && (
        <p>
          {marker !== null
            ? `${markerLabel(marker)} 조건에 맞는 이력이 없습니다. 필터나 검색어를 변경하세요.`
            : records.length
              ? "검색 결과가 없습니다. 파일명이나 ID를 확인하세요."
              : "축소한 시트가 여기에 저장됩니다."}
        </p>
      )}
      <GalleryLayout className="generator-history-list">
        {visible.map((item) => {
          const { id, settings, marked } = item;
          const active = selected === id;
          return (
            <GalleryCard
              key={id}
              id={id}
              className="generator-history-item"
              data-selected={active || undefined}
              preview={
                <button
                  type="button"
                  className="gallery-preview-button"
                  tabIndex={-1}
                  onClick={(e) => open(e, id)}
                >
                  <HistorySheetImage key={id} id={id} load={load} thumbnail />
                  <span className="history-card-content">
                    <span className="history-card-heading">
                      <strong>{settings.name}</strong>
                      {active && <span className="history-card-selected">상세 열림</span>}
                      <span>
                        {id.slice(0, 10)} {id.slice(11, 19).replaceAll("-", ":")}
                      </span>
                    </span>
                    <span className="history-card-summary">
                      {settings.columns * settings.rows}프레임 · {settings.width} × {settings.height}px ·{" "}
                      {settings.palette.length}색
                    </span>
                  </span>
                </button>
              }
              action={
                <div className="ui-action-row">
                  <GalleryDetailButton
                    className="history-item-toggle"
                    itemName={settings.name + " " + id}
                    aria-expanded={active}
                    aria-controls={active ? detailId : undefined}
                    onClick={(e) => (active ? close() : open(e, id))}
                  />
                  <HistoryMarkerButton
                    id={id}
                    marked={marked}
                    disabled={busy || loading}
                    onClick={() => toggleMarker(id, marked)}
                  />
                </div>
              }
            />
          );
        })}
      </GalleryLayout>
      {record && (
        <section key={selected} id={detailId} aria-label="생성 이력 상세" ref={detailRef} tabIndex={-1}>
          <div className="palette-actions">
            <button onClick={close}>이력 목록으로</button>
            <button data-variant="primary" disabled={busy || loading} onClick={() => onEditMask(record)}>
              {editingId === record.id ? "편집기로 이동" : "마스크 수정"}
            </button>
            <strong>
              {record.settings.name} · {record.id}
            </strong>
          </div>
          <p>
            축소 후 프레임 {record.settings.width} × {record.settings.height}px ·{" "}
            {record.settings.palette.length}색
          </p>
          <HistorySheetImage settings={record.settings} id={selected} load={load} />
          {children(record)}
          {[
            [record.settings.sourcePalette, "축소 전"],
            [record.settings.palette, "축소 후"],
          ].map(([colors, label]) => (
            <details key={label} className="palette-options">
              <summary>
                {label} 팔레트 · {colors.length}색
              </summary>
              <SpriteColorPalette colors={colors} label={label + " 팔레트"} />
            </details>
          ))}
          <div className="palette-actions">
            {" "}
            <PaletteDeleteAction
              record={record}
              busy={busy || loading}
              onDelete={async (id) => {
                await onDelete(id);
                setSelected("");
                setDeletionNotice(record.settings.name + " · " + id + " 이력을 삭제했습니다.");
                requestAnimationFrame(() => searchRef.current?.focus());
              }}
            />
          </div>
        </section>
      )}
    </>
  );
}

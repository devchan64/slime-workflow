import BillboardWallReview from './BillboardWallReview.jsx';
import React, { useMemo, useState } from 'react';
import { contactAlphaThreshold, contactProfile, contactReasons, inspectContacts, proposeContactFit, surfaceKinds } from './billboardContact.mjs';
import { placementTerrain, reviewPlacements, gapTolerance } from './billboardTerrain.mjs';
import { managementCommand } from './managementCommand.js';
import { managementCommandIds, managementServiceIds } from './managementIds.mjs';
import { requestErrorMessage } from './requestError.mjs';

const reasons = {
  [contactReasons.empty]: '불투명 영역 없음', [contactReasons.split]: '분리된 받침',
  [contactReasons.invisible]: '그림자 미표시', [contactReasons.clipped]: '지형에서 미표시',
};
const recordPrefix = 'billboard.contact.review.';
const flatRecordPrefix = 'billboard.contact.flat.';
const batchSize = 20;
const terrainPresets = {
  flat: { label: '평지' },
  town: { label: '마을 경계 예시', terrain: { kind: surfaceKinds.town, position: { column: 0, row: 0 }, elevations: [[0,0],[0,0]] } },
  field: { label: '필드 단차 예시', terrain: { kind: surfaceKinds.field, position: { column: 1, row: 1 }, elevations: [[0,0,0],[0,0,1],[0,0,1]] } },
};
const defaultPreset = 'flat';
const maxPoints = 8;

function readProfile(image) {
  const canvas = document.createElement('canvas');
  canvas.width = image.naturalWidth;
  canvas.height = image.naturalHeight;
  const context = canvas.getContext('2d');
  context.drawImage(image, 0, 0);
  const { data } = context.getImageData(0, 0, canvas.width, canvas.height);
  const alpha = Uint8Array.from({ length: data.length / 4 }, (_, index) => data[index * 4 + 3]);
  return { ...contactProfile(alpha, canvas.width, canvas.height), alpha };
}

function comparisonBounds(reviews) {
  const models = reviews.map(review => review.model);
  const left = Math.min(...models.map(m => Math.min(m.left, m.shadow?.left ?? Infinity)));
  const top = Math.min(...models.map(m => Math.min(m.top, m.shadow?.top ?? Infinity)));
  const right = Math.max(...models.map(m => Math.max(m.left + m.width, m.shadow?.right ?? -Infinity)));
  const bottom = Math.max(...models.map(m => Math.max(m.top + m.height, m.shadow?.bottom ?? -Infinity)));
  return [left - 5, top - 5, right - left + 10, bottom - top + 10];
}

function ContactView({ title, image, review, bounds, onPick, shadowOnly }) {
  const { model, contacts, leftOverflow, rightOverflow } = review;
  function pick(event) {
    const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(event.currentTarget.getScreenCTM().inverse());
    const u = (point.x - model.left) / model.width;
    onPick(model.flipX ? 1 - u : u, (point.y - model.top) / model.height);
  }
  return <figure style={{ margin: 0, flex: '1 1 180px' }}>
    <figcaption>{title}</figcaption>
    <svg viewBox={bounds.join(' ')} width="100%" style={{ background: '#eeeade', cursor: onPick ? 'crosshair' : 'default' }}
      onClick={onPick ? pick : undefined} aria-label={title}>
      {model.layers.map((layer, index) => <polygon key={index} fill={'#' + layer.color.toString(16).padStart(6,'0')}
        fillOpacity={layer.alpha} points={layer.points.map(p => [p.x,p.y].join(',')).join(' ')} />)}
      {!shadowOnly && <image href={image.src}
        transform={model.flipX ? `translate(${2*model.left + model.width} 0) scale(-1 1)` : undefined}
        x={model.left} y={model.top} width={model.width} height={model.height} />}
      {contacts.map((p, index) => p.x == null ? null : <g key={index}>
        {p.nearest && <line x1={p.x} y1={p.y} x2={p.nearest.x} y2={p.nearest.y} stroke="#c41330" strokeWidth={bounds[2]/130} />}
        <circle cx={p.x} cy={p.y} r={bounds[2]/80} stroke="white" strokeWidth={bounds[2]/250}
          fill={p.distance === 0 ? '#006967' : '#c41330'} />
      </g>)}
    </svg>
    {contacts.map((p, i) => <div key={i}>{i + 1} · {p.reason ? reasons[p.reason] :
      `이격 ${p.distance.toFixed(2)}px · 농도 ${(p.opacity * 100).toFixed(1)}%`}</div>)}
    <div>돌출 좌 {leftOverflow.toFixed(2)} / 우 {rightOverflow.toFixed(2)}px</div>
  </figure>;
}

// 확인 기록은 현재 등록본과 조회 조건에만 연결한다. 초안에 확인 표시를 승계하지 않는다.
function ReviewRecord({ source, settings }) {
  const [message, setMessage] = useState('검수 기록 미조회');
  const [busy, setBusy] = useState(false);
  async function check(save) {
    setBusy(true);
    try {
      const key = source.texture;
      const result = await managementCommand(managementServiceIds.mapAssets, managementCommandIds.assetList,
        { shadowTextures: [key], shadowOptions: { [key]: settings } });
      const row = result.assets?.[0];
      const fingerprint = row?.shadowReview?.fingerprint;
      if (row?.texture !== key || !fingerprint || result.revision !== source.revision)
        throw new Error('목록이 변경되었거나 검수 응답이 없습니다. 등록본을 다시 불러오세요.');
      const storageKey = recordPrefix + fingerprint;
      if (save) {
        const record = JSON.stringify({ texture: key, settings, fingerprint, time: new Date().toISOString() });
        localStorage.setItem(storageKey, record);
        if (!settings.terrain && !settings.rotation) localStorage.setItem(flatRecordPrefix + key, record);
      }
      const recorded = localStorage.getItem(storageKey);
      setMessage((recorded ? '이 브라우저에서 확인함 · ' : '미검증 · ') + fingerprint);
    } catch (error) {
      setMessage(requestErrorMessage(error));
    } finally {
      setBusy(false);
    }
  }
  return <div style={{ overflowWrap: 'anywhere' }}>
    <button type="button" disabled={busy} onClick={() => check(false)}>검수 기록 대조</button>
    <button type="button" disabled={busy} onClick={() => check(true)}>등록본 육안 확인 기록</button>
    <p role="status">{message}</p>
  </div>;
}

// 등록본 전체 결과를 조회하고, 선택한 배치에서는 편집 중인 속성도 같은 지면에 그린다.
function PlacementReview({ source, assets, values, dirty, profile, points }) {
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState(0);
  const [rotation, setRotation] = useState(0);
  async function scan() {
    setBusy(true);
    setError('');
    setResult(null);
    try {
      const key = source.texture;
      const response = await managementCommand(managementServiceIds.mapAssets, managementCommandIds.assetList,
        { shadowTextures: [key], shadowOptions: { [key]: { points, mapPlacements: true, previewSurfaces: true } } });
      const row = response.assets?.[0];
      const review = row?.shadowReview;
      if (row?.texture !== key || response.revision !== source.revision || !review?.previewSurfaces || !review.placementReview)
        throw new Error('등록본과 배치 검수 결과를 확인하세요. 목록을 새로 불러오세요.');
      const report = dirty ? reviewPlacements(assets.renderer, values, profile, points, review.previewSurfaces)
        : review.placementReview;
      const priority = direction => direction.lostPoints.length ? 3 :
        direction.distances.includes(null) ? 2 : direction.distances.some(v => v > gapTolerance) ? 1 : 0;
      const rank = placement => Math.max(...placement.directions.map(priority));
      const placements = [...report.placements].sort((a,b) => rank(b) - rank(a));
      setSelected(0);
      setRotation(placements.length ? placements[0].directions.findIndex(d => priority(d) === rank(placements[0])) : 0);
      setResult({ ...report, placements, surfaces: review.previewSurfaces, fingerprint: review.fingerprint });
    } catch (failure) {
      setError(requestErrorMessage(failure));
    } finally {
      setBusy(false);
    }
  }
  const item = result?.placements[selected];
  const direction = item?.directions[rotation];
  const terrain = item && placementTerrain(result.surfaces[item.map], item);
  const inspect = properties => inspectContacts(assets.renderer, properties, profile, { points, rotation, terrain });
  const current = item && inspect(values);
  const original = item && dirty && inspect(source.properties);
  const bounds = item && comparisonBounds([original, current].filter(Boolean));
  return <section>
    <button type="button" disabled={busy} onClick={scan}>{busy ? '배치 확인 중…' : '실제 맵 배치 네 방향 검수'}</button>
    {error && <p role="alert">{error}</p>}
    {result && <p role="status">{dirty ? '초안' : '등록본'} · {result.placements.length ?
      `배치 ${result.placements.length}건 · 지형 접지 손실 ${result.lostCount}건 · 전체 이격 ${result.gapCount}건 · 측정 불가 ${result.unmeasuredCount}건` :
      '등록된 배치 없음 · 지형 미검증'}</p>}
    {result?.wallReview && <BillboardWallReview result={result} assets={assets} values={values} profile={profile} />}
    {item && <>
      <label>배치 <select value={selected} onChange={e => setSelected(Number(e.target.value))}>
        {result.placements.map((p,i) => <option key={i} value={i}>
          {p.map} · {p.id} ({p.column}, {p.row}) · 접지 손실 {p.directions.filter(d => d.lostPoints.length).map(d => d.rotation*90+'°').join(', ') || '없음'}
        </option>)}
      </select></label>
      <div>{item.directions.map(d => <button key={d.rotation} type="button" aria-pressed={rotation===d.rotation}
        onClick={() => setRotation(d.rotation)}>{90*d.rotation}° · 면적 {d.retainedPercent == null ? '미측정' : d.retainedPercent+'%'}
        {d.boundaryPoints.length ? ' · 경계 '+d.boundaryPoints.join(', ') : ''}
        {d.elevationPoints.length ? ' · 고도 '+d.elevationPoints.join(', ') : ''}</button>)}</div>
      <p>평지 대비 알파 가중 면적 · 선택 방향 {direction.rotation*90}° · 기준 고도 {terrain.elevations[item.row][item.column]}</p>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
        {original && <ContactView title="배치 등록본" review={original} bounds={bounds} image={assets.image} />}
        <ContactView title="배치 현재" review={current} bounds={bounds} image={assets.image} />
        <ContactView title="배치 그림자 단독" review={current} bounds={bounds} image={assets.image} shadowOnly />
      </div>
      {!dirty && <p style={{overflowWrap:'anywhere'}}>배치 검수 지문 · {result.fingerprint}</p>}
    </>}
  </section>;
}

export default function BillboardContactReview({ assets, source, values, dirty, onFit }) {
  const [rotation, setRotation] = useState(0);
  const [preset, setPreset] = useState(defaultPreset);
  const [points, setPoints] = useState(null);
  const [selected, setSelected] = useState(0);
  const [confirmed, setConfirmed] = useState(false);
  const [notice, setNotice] = useState('');
  const profile = useMemo(() => {
    try { return { ...readProfile(assets.image), textureKey: source.texture }; } catch { return null; }
  }, [assets.image, source.texture]);
  if (!profile || profile.left >= profile.right) return <p>접지점을 측정할 수 없습니다. PNG를 확인하세요.</p>;
  const candidates = points ?? profile.points;
  const settings = { rotation, terrain: terrainPresets[preset].terrain, points: candidates };
  const inspect = properties => inspectContacts(assets.renderer, properties, profile, settings);
  let current, original, proposal, adjusted;
  try {
    current = inspect(values);
    original = dirty && !source.initial ? inspect(source.properties) : null;
    proposal = confirmed ? proposeContactFit(assets.renderer, values, profile, settings) : null;
    adjusted = proposal ? inspect({ ...values, ...proposal }) : null;
  } catch (error) {
    return <p role="alert">{requestErrorMessage(error)}</p>;
  }
  function replace(next, index) {
    setConfirmed(false);
    setPoints(next);
    setSelected(index);
    setNotice('');
  }
  function pick(u, v) {
    const x = Math.floor(u * profile.width), y = Math.floor(v * profile.height);
    if (u < 0 || v < 0 || u >= 1 || v >= 1 || profile.alpha[y * profile.width + x] <= contactAlphaThreshold) {
      setNotice('본체의 불투명한 받침을 선택하세요.');
      return;
    }
    const next = [...candidates];
    next[selected] = { x: x + .5, y: y + .5 };
    replace(next, selected);
  }
  const bounds = comparisonBounds([original,current,adjusted].filter(Boolean));
  const common = { image: assets.image, bounds };
  const complete = candidates.every(p => !p.reason) && current.contacts.every(p => p.distance != null);
  return <details>
    <summary>받침별 그림자 검수 · {confirmed ? '지점 확인' : '후보 확인 필요'}</summary>
    <p>점 번호를 고르고 현재 그림의 받침을 클릭하세요. 가로판과 실제 기둥 끝을 구별하세요.</p>
    <label>회전 <select value={rotation} onChange={e => { setRotation(Number(e.target.value)); setConfirmed(false); }}>
      {[0,1,2,3].map(r => <option key={r} value={r}>{90*r}°</option>)}
    </select></label>
    <label>지면 <select value={preset} onChange={e => { setPreset(e.target.value); setConfirmed(false); }}>
      {Object.entries(terrainPresets).map(([id,item]) => <option key={id} value={id}>{item.label}</option>)}
    </select></label>
    <div>{candidates.map((p,i) => <button type="button" key={i} aria-pressed={i===selected} onClick={() => setSelected(i)}>
      점 {i+1} {p.reason ? reasons[p.reason] : `(${p.x.toFixed(1)}, ${p.y.toFixed(1)})`}
    </button>)}
    <button type="button" disabled={candidates.length >= maxPoints}
      onClick={() => replace([...candidates,{reason:contactReasons.empty}],candidates.length)}>점 추가</button>
    <button type="button" disabled={candidates.length === 1}
      onClick={() => replace(candidates.filter((_,i) => i !== selected),0)}>선택점 제거</button>
    <button type="button" onClick={() => replace(null,0)}>자동 후보 복원</button></div>
    <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
      {original && <ContactView {...common} title="등록본" review={original} />}
      <ContactView {...common} title="현재" review={current} onPick={pick} />
      <ContactView {...common} title="그림자 단독" review={current} shadowOnly />
      {adjusted && <ContactView {...common} title="보정 제안" review={adjusted} />}
    </div>
    {notice && <p role="alert">{notice}</p>}
    <label><input type="checkbox" checked={confirmed} disabled={!complete}
      onChange={e => setConfirmed(e.target.checked)} /> 실제 접지점을 확인했습니다</label>
    {confirmed && (proposal ? <button type="button" onClick={() => { onFit(proposal); setConfirmed(false); }}>
      보정안 초안 적용 · 열/행 {proposal.shadowOffsetColumn}, {proposal.shadowOffsetRow} · 배율 {proposal.shadowScaleX}, {proposal.shadowScaleY}
    </button> : <p>제안 없음 · 평지 기본 방향과 크기 규격 2에서만 개선 후보를 찾습니다.</p>)}
    {confirmed && !source.initial && <PlacementReview key={JSON.stringify([source.revision,values,candidates,dirty])}
      source={source} assets={assets} values={values} dirty={dirty} profile={profile} points={candidates} />}
    {confirmed && !dirty && !source.initial && <ReviewRecord key={JSON.stringify(settings)} source={source} settings={settings} />}
  </details>;
}

// 평지 기본 방향의 마지막 수동 기록만 비교한다. 일부가 실패해도 나머지 ID를 확인한다.
export function ShadowReviewCoverage({ items, disabled }) {
  const [busy, setBusy] = useState(false);
  const [summary, setSummary] = useState('');
  async function compare() {
    setBusy(true);
    const pending = new Set(items.map(item => item.id));
    const records = [];
    let failed = 0;
    try {
      for (const id of pending) {
        const record = JSON.parse(localStorage.getItem(flatRecordPrefix + id));
        if (record?.texture === id) records.push(record);
      }
      for (let start = 0; start < records.length; start += batchSize) {
        const group = records.slice(start, start + batchSize);
        const shadowTextures = group.map(record => record.texture);
        const shadowOptions = Object.fromEntries(group.map(record => [
          record.texture, { ...record.settings, reviewedFingerprint: record.fingerprint },
        ]));
        try {
          const result = await managementCommand(managementServiceIds.mapAssets, managementCommandIds.assetList,
            { shadowTextures, shadowOptions });
          for (const row of result.assets) {
            if (row.shadowReview?.visualReviewRequired === false &&
                row.shadowReview.fingerprint === shadowOptions[row.texture]?.reviewedFingerprint) pending.delete(row.texture);
          }
        } catch {
          failed += group.length;
        }
      }
      setSummary(`조회 시점 평지 검수 · ${items.length - pending.size}/${items.length}종 확인 · 조회 실패 ${failed}종 · 미검증 ${[...pending].join(', ') || '없음'}`);
    } catch (error) {
      setSummary(requestErrorMessage(error));
    } finally {
      setBusy(false);
    }
  }
  return <div>
    <button type="button" disabled={busy || disabled} onClick={compare}>현재 페이지 평지 검수 누락 확인</button>
    <p role="status">{busy ? '등록본과 검수 기록 대조 중…' : summary}</p>
  </div>;
}

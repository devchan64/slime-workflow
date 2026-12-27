import { managementCommandIds, managementServiceIds } from './managementIds.mjs';
import React, { useState } from 'react';
import { managementCommand } from './managementCommand.js';

const requestPaletteCommand = (payload) =>
  managementCommand(managementServiceIds.mapAssets, managementCommandIds.paletteEditor, payload);
const paletteVersionLabel = (record) => record.id + ' · v' + record.version;
const TILE_KIND = 'tile';
const TERRAIN_LAYER = 'terrain';
const layerLabels = {
  billboard: '빌보드',
  [TERRAIN_LAYER]: '지형',
  ground: '지면',
  cliff: '절벽',
  decal: '지면 장식',
};

export default function MapPaletteEditor({ disabled }) {
  const [catalog, setCatalog] = useState(null),
    [selected, setSelected] = useState('');
  const [usage, setUsage] = useState({}),
    [path, setPath] = useState(''),
    [target, setTarget] = useState('');
  const [changes, setChanges] = useState({}),
    [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [notice, setNotice] = useState('');
  const [newId, setNewId] = useState(''),
    [addition, setAddition] = useState({ name: '', key: '', layer: 'ground' });
  const [positions, setPositions] = useState({}),
    [slot, setSlot] = useState(''),
    [entry, setEntry] = useState('');
  const records = catalog?.palettes ?? [];
  const source = records.find((item) => paletteVersionLabel(item) === selected);
  const versions = records.filter((item) => item.id === source?.id);
  const latest = Math.max(0, ...versions.map((item) => item.version));
  const nextVersion = newId ? 1 : latest + 1;
  const destination = records.find((item) => paletteVersionLabel(item) === target);
  const [reference, index] = slot.split(':');
  const activeLayer = positions[reference]?.[Number(index)]?.layer;
  const canAdd =
    /^[a-z][a-z0-9_-]*$/.test(addition.name) &&
    addition.key.trim() &&
    !Object.hasOwn(source?.entries ?? {}, addition.name);
  const canRegister =
    (!newId || (/^[a-z][a-z0-9_-]*$/.test(newId) && !records.some((item) => item.id === newId))) &&
    (!(addition.name || addition.key) || canAdd) &&
    (newId || canAdd || Object.keys(changes).length) &&
    !Object.values(changes).some((value) => !value.trim());
  const payload = {
    id: source?.id,
    version: source?.version,
    generation: catalog?.generation,
    path,
    targetId: destination?.id ?? source?.id,
    targetVersion: destination?.version ?? source?.version,
    replacement: slot ? { reference, index: Number(index), entry } : undefined,
  };
  async function runCommand(callback) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await callback();
    } catch (problem) {
      setError(problem.message);
      setPreview(null);
    } finally {
      setBusy(false);
    }
  }
  function clearSelection() {
    setNewId('');
    setAddition({ name: '', key: '', layer: 'ground' });
    setPositions({});
    setSlot('');
    setEntry('');
    setSelected('');
    setUsage({});
    setPath('');
    setTarget('');
    setPreview(null);
    setChanges({});
  }
  async function loadCatalog() {
    clearSelection();
    setCatalog(await requestPaletteCommand({ action: 'list' }));
  }
  async function selectVersion(label) {
    clearSelection();
    const item = records.find((record) => paletteVersionLabel(record) === label);
    if (!item) return;
    const result = await requestPaletteCommand({
      action: 'usage',
      id: item.id,
      version: item.version,
      generation: catalog.generation,
    });
    setUsage(result.usage);
    setSelected(label);
  }
  async function registerVersion() {
    const entries = { ...source.entries };
    for (const [key, value] of Object.entries(changes))
      entries[key] = { ...entries[key], textureKey: value.trim() };
    if (canAdd)
      entries[addition.name] = {
        textureKey: addition.key.trim(),
        ...(source.kind === TILE_KIND ? { layer: addition.layer } : {}),
      };
    await requestPaletteCommand({
      action: 'register',
      generation: catalog.generation,
      palette: { ...source, id: newId || source.id, version: nextVersion, entries },
    });
    setNotice('v' + nextVersion + ' 등록 완료. 기존 맵은 이전 버전을 유지합니다.');
    await loadCatalog();
  }
  async function applyVersion() {
    await requestPaletteCommand({ ...payload, action: 'apply', token: preview.token });
    setNotice(path + '에 ' + (target || entry) + ' 적용 완료. 열려 있는 지도는 다시 불러오세요.');
    await loadCatalog();
  }
  return (
    <details>
      <summary>타일·빌보드 팔레트 관리</summary>
      {disabled && <p>지도 편집을 마친 뒤 팔레트를 변경할 수 있습니다.</p>}
      <fieldset disabled={busy || disabled}>
        <legend>공유 팔레트</legend>
        <button type="button" onClick={() => runCommand(loadCatalog)}>
          목록 불러오기
        </button>
        {catalog && (
          <label>
            기준 버전
            <select
              value={selected}
              onChange={(event) => runCommand(() => selectVersion(event.target.value))}
            >
              <option value="">팔레트 선택</option>
              {records.map((item) => (
                <option key={paletteVersionLabel(item)} value={paletteVersionLabel(item)}>
                  {item.kind === TILE_KIND ? '타일' : '빌보드'} · {paletteVersionLabel(item)}
                </option>
              ))}
            </select>
          </label>
        )}
        {source && (
          <>
            <p>
              항목 {Object.keys(source.entries).length}개 · 참조 맵 {Object.keys(usage).length}개
            </p>
            <details>
              <summary>항목 확인 및 새 버전 등록</summary>
              <p>최신 버전에서 등록된 외형 키를 교체할 수 있습니다. 지형 판정은 유지됩니다.</p>
              <div style={{ maxHeight: '22rem', overflow: 'auto' }}>
                {Object.entries(source.entries).map(([name, item]) => (
                  <label key={name}>
                    {layerLabels[item.layer ?? 'billboard']} · {name}
                    <input
                      value={changes[name] ?? item.textureKey ?? item.terrainId}
                      readOnly={!item.textureKey || source.version !== latest}
                      onChange={(event) => {
                        const next = { ...changes };
                        if (event.target.value === item.textureKey) delete next[name];
                        else next[name] = event.target.value;
                        setChanges(next);
                        setPreview(null);
                      }}
                    />
                  </label>
                ))}
              </div>
              <label>
                새 팔레트 ID (비우면 다음 버전)
                <input value={newId} onChange={(event) => setNewId(event.target.value.trim())} />
              </label>
              <fieldset>
                <legend>외형 항목 추가 (선택)</legend>
                {source.kind === TILE_KIND && (
                  <select
                    aria-label="추가 레이어"
                    value={addition.layer}
                    onChange={(event) => setAddition({ ...addition, layer: event.target.value })}
                  >
                    {['ground', 'cliff', 'decal'].map((layer) => (
                      <option key={layer} value={layer}>
                        {layerLabels[layer]}
                      </option>
                    ))}
                  </select>
                )}
                <label>
                  항목 이름
                  <input
                    value={addition.name}
                    onChange={(event) => setAddition({ ...addition, name: event.target.value.trim() })}
                  />
                </label>
                <label>
                  등록된 텍스처 키
                  <input
                    value={addition.key}
                    onChange={(event) => setAddition({ ...addition, key: event.target.value })}
                  />
                </label>
                <small>ID와 이름은 영문 소문자로 시작하고 소문자, 숫자, 밑줄, 하이픈만 사용합니다.</small>
              </fieldset>
              <button
                type="button"
                disabled={!canRegister || (!newId && source.version !== latest)}
                onClick={() => runCommand(registerVersion)}
              >
                {newId || source.id} v{nextVersion}으로 등록
              </button>
            </details>
            <label>
              적용할 맵
              <select
                value={path}
                onChange={(event) => {
                  const name = event.target.value;
                  setPath(name);
                  setPreview(null);
                  setSlot('');
                  setEntry('');
                  setPositions({});
                  if (name)
                    runCommand(async () =>
                      setPositions(
                        (await requestPaletteCommand({ ...payload, path: name, action: 'positions' }))
                          .positions,
                      ),
                    );
                }}
              >
                <option value="">맵 선택</option>
                {Object.keys(usage)
                  .sort()
                  .map((name) => (
                    <option key={name}>{name}</option>
                  ))}
              </select>
            </label>
            {path && (
              <details>
                <summary>선택한 맵의 항목별 사용량</summary>
                <ul>
                  {Object.entries(usage[path]).map(([key, count]) => (
                    <li key={key}>
                      {key} · {count}곳
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {path && (
              <label>
                배치 한 곳 교체
                <select
                  value={slot}
                  onChange={(event) => {
                    setSlot(event.target.value);
                    setEntry('');
                    setTarget('');
                    setPreview(null);
                  }}
                >
                  <option value="">맵 단위 전환</option>
                  {Object.entries(positions).flatMap(([ref, items]) =>
                    items.map((item, i) =>
                      item.layer === TERRAIN_LAYER ? null : (
                        <option key={ref + ':' + i} value={ref + ':' + i}>
                          {ref} · {item.id}{' '}
                          {item.position
                            ? '(' + item.position.column + ', ' + item.position.row + ')'
                            : '맵 전체'}
                        </option>
                      ),
                    ),
                  )}
                </select>
              </label>
            )}
            {slot ? (
              <label>
                교체 항목
                <select
                  value={entry}
                  onChange={(event) => {
                    setEntry(event.target.value);
                    setPreview(null);
                  }}
                >
                  <option value="">같은 레이어 항목 선택</option>
                  {Object.entries(source.entries)
                    .filter(
                      ([name, item]) =>
                        (item.layer ?? 'billboard') === activeLayer && !reference.endsWith('.' + name),
                    )
                    .map(([name, item]) => (
                      <option key={name} value={name}>
                        {name} · {item.textureKey}
                      </option>
                    ))}
                </select>
              </label>
            ) : (
              <label>
                적용 팔레트
                <select
                  value={target}
                  onChange={(event) => {
                    setTarget(event.target.value);
                    setPreview(null);
                  }}
                >
                  <option value="">다른 팔레트 또는 버전 선택</option>
                  {records
                    .filter((item) => item.kind === source.kind && item !== source)
                    .map((item) => (
                      <option key={paletteVersionLabel(item)}>{paletteVersionLabel(item)}</option>
                    ))}
                </select>
              </label>
            )}
            <button
              type="button"
              disabled={!(slot ? entry : target) || !path}
              onClick={() =>
                runCommand(async () =>
                  setPreview(await requestPaletteCommand({ ...payload, action: 'preview' })),
                )
              }
            >
              변경 내용 확인
            </button>
            {preview && (
              <>
                <p>
                  외형 변경 {preview.changes.length}건 · 선택한 맵에 {target || entry} 적용 예정
                </p>
                <ol style={{ maxHeight: '16rem', overflow: 'auto' }}>
                  {preview.changes.map((item, index) => (
                    <li key={index}>
                      {item.id}{' '}
                      {item.position
                        ? '(' + item.position.column + ', ' + item.position.row + ')'
                        : '맵 전체'}{' '}
                      {item.before} → {item.after}
                    </li>
                  ))}
                </ol>
                <button type="button" onClick={() => runCommand(applyVersion)}>
                  선택한 맵에 적용
                </button>
              </>
            )}
          </>
        )}
      </fieldset>
      <p role="status">{busy ? '처리 중…' : notice}</p>
      {error && <p role="alert">{error}</p>}
    </details>
  );
}

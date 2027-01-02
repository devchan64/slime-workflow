import { guideViews } from './SideProfile.mjs';
import React, { useEffect, useRef, useState } from 'react';
import ReferenceGuides from './ReferenceGuides.jsx';
import GeneratorPageIdentity from '../../GeneratorPageIdentity.jsx';
import GeneratorUsage from '../../GeneratorUsage.jsx';
import GeneratorSectionCard from '../../GeneratorSectionCard.jsx';
import { managementCommand } from '../../managementCommand.js';
import { managementServiceIds, managementCommandIds } from '../../managementIds.mjs';
import { generationStatus } from '../../generationIds.mjs';
import {
  studioWorkspaceStages as workspace,
  studioWorkspaceLabels,
  studioServiceName,
  studioCommandNames as commands,
  studioFileKinds as kinds,
  studioProjectQuery,
  executeStudioCommand,
  readStudioFile,
  decodeStudioBytes,
  encodeStudioFile,
  downloadStudioBlob,
} from './studioClient.mjs';
import LidComparison from './LidComparison.jsx';
import StudioViewport from './Viewport.jsx';
import './studio.css';
const animationGeneratorPath = '/management/frame/animationgpt-generator/';
const studioFileExtensions = {
  model: 'glb',
  baked: 'glb',
  report: 'json',
  tracks: 'json',
  heatmap: 'png',
  comparison: 'png',
  cameraSheet: "png",
  poseSheet: "png",
  mask: 'png',
};
const studioDownloadLabels = {
  model: '모델 GLB',
  baked: '베이크 GLB',
  report: '검수 JSON',
  tracks: '궤적 JSON',
  heatmap: '오차 히트맵 PNG',
  comparison: '원화 비교 PNG',
  cameraSheet: "카메라 정합 PNG",
  poseSheet: "자세 정합 PNG",
  mask: '윤곽 비교 PNG',
};
const referencePngPrefix = 'data:image/png;base64,';
const formatPercentageValue = (selectedInputValue) => (selectedInputValue * 100).toFixed(2) + '%';
const appearanceComponentLabels = {
  silhouette: '실루엣',
  face: '얼굴·이목구비',
  hair: '머리카락',
  clothing: '의상 구조·디테일',
  color: '색상·재질',
  proportion: '신체 비율',
};
const formatStudioPoints = (scoreFractionValue) => (scoreFractionValue * 100).toFixed(3);
const featureDisplayLabels = {
  leftEye: '화면 왼쪽 눈',
  rightEye: '화면 오른쪽 눈',
  nose: '코',
  mouth: '입',
  chin: '턱선',
};
const edgeDisplayLabels = {
  hairOutline: '머리 외곽',
  hairLayers: '머리 내부',
  clothingEdges: '의상 경계',
  folds: '주름 후보',
};
const improvementStageLabels = { mesh: '메시', material: '재질' };
const contourKinds = Object.freeze({ ridge: 'ridge', protected: 'protected' });
const contourLocations = [
  { label: '전신' },
  { label: '어깨', center: [0.167, 1.18, 0.029], radius: 0.1 },
  { label: '하완', center: [0.347, 0.947, 0.018], radius: 0.085 },
  { label: '손목', center: [0.425, 0.861, 0], radius: 0.065 },
];

function DepthContourPanel({ project, revision }) {
  const [view, setView] = useState(0);
  const [region, setRegion] = useState(0);
  const [stepMm, setStep] = useState(10);
  const [local, setLocal] = useState(true);
  const [result, setResult] = useState(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');

  async function compareDepth() {
    setPending(true);
    setError('');
    setResult(null);
    try {
      const { center, radius } = contourLocations[region];
      const contourFlow = center ? { center, radius, protected: [[...center, 0.022]] } : undefined;
      const data = await executeStudioCommand(commands.inspectSurface, {
        project, revision, depthContours: { view, stepMm, local, contourFlow },
      });
      if (!data.depthContours) throw new Error('게이트웨이의 깊이 검수 지원 여부를 확인하세요.');
      setResult(data.depthContours);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setPending(false);
    }
  }

  return (
    <GeneratorSectionCard title="원화 깊이와 메시 등고선" summary="고정 카메라 · 상대 깊이 추정">
      <div className="studio-row">
        <label>방향 <select value={view} disabled={pending} onChange={(event) => setView(Number(event.target.value))}>
          {Array.from({ length: 8 }, (_, index) => <option key={index} value={index}>{index + 1}</option>)}
        </select></label>
        <label>표준 마네킨 +X 부위
          <select value={region} disabled={pending} onChange={(event) => {
            setRegion(Number(event.target.value));
            setResult(null);
          }}>
            {contourLocations.map(({ label }, index) => <option key={label} value={index}>{label}</option>)}
          </select>
        </label>
        <label>등고선 간격 <select value={stepMm} disabled={pending} onChange={(event) => setStep(Number(event.target.value))}>
          {[2, 5, 10, 20].map((step) => <option key={step} value={step}>{step} mm</option>)}
        </select></label>
        <label><input type="checkbox" checked={local} disabled={pending}
          onChange={(event) => setLocal(event.target.checked)} /> 주변 편향 제거</label>
        <button type="button" disabled={pending} onClick={compareDepth}>{pending ? '비교 중…' : '깊이 비교'}</button>
      </div>
      <p>원화는 주황, 메시는 청록, 겹친 선은 흰색입니다. 빨강은 메시 돌출, 파랑은 함몰 후보입니다.
        조명과 가림에 민감하므로 다른 방향과 단면을 함께 확인하세요.</p>
      {error && <p role="alert">{error}</p>}
      {result && result.view === view && result.stepMm === stepMm && result.local === local && (
        <>
          <p>수평각 {result.yaw.toFixed(1)}° · 검증 영역 평균 절대 차이 {result.meanAbsMm.toFixed(1)} mm
            · 색상 범위 ±{result.heatLimit} mm · 추정치</p>
          {result.contourFlow && (
            <details open>
              <summary>반복 폐곡선 {result.contourAnomaly.length}곳 · 보호 영역 포함</summary>
              <p>표준 마네킨 기준 좌표입니다. 다른 체형에서는 MCP로 중심과 반경을 지정하세요.</p>
              <p>등고선 회전각 95백분위 {result.contourFlow.turnP95?.toFixed(1) ?? '—'}° ·
                능선과 골은 깊이의 국소 변화입니다. 반복 폐곡선은 정상 근육에도 나타납니다.</p>
              {result.contourAnomaly.map((item, index) => (
                <p key={index}>{item.kind === contourKinds.ridge ? '돌출' : '함몰'} 중심
                  {' '}({item.center.map(Math.round).join(', ')}) px · {item.steps.join(' / ')} mm ·
                  {item.status === contourKinds.protected ? '보호' : '수동 확인'}</p>
              ))}
              {result.contourFlow.intervals.map((item) => (
                <p key={item.stepMm}>{item.stepMm} mm · 폐곡선 {item.loops}개 · 중앙 간격 {item.spacingPx[1]?.toFixed(1) ?? '—'} px</p>
              ))}
              {result.contourCompare.map((item) => (
                <p key={item.level}>상대 깊이 {Math.round(item.level * 100)}% · 중첩 {Math.round(item.iou * 100)}%
                  · 경계 차이 {item.curveGapPx.toFixed(2)} px</p>
              ))}
            </details>
          )}
          <div className="studio-depth-images">
            <img src={referencePngPrefix + result.overlay} alt="원화와 메시 등고선 중첩" />
            <img src={referencePngPrefix + result.heatmap} alt="돌출과 함몰 추정 지도" />
          </div>
        </>
      )}
    </GeneratorSectionCard>
  );
}

function formatFeatureBox(featureBoxValues) {
  if (!featureBoxValues) return '미검출';
  const [horizontalPixelValue, verticalPixelValue, boxPixelWidth, boxPixelHeight] = featureBoxValues;
  return (
    '(' +
    horizontalPixelValue.toFixed(1) +
    ', ' +
    verticalPixelValue.toFixed(1) +
    ') · ' +
    boxPixelWidth +
    '×' +
    boxPixelHeight
  );
}
function FaceContourReview({ contourReportData, selectedDirectionIndex }) {
  if (!contourReportData) return null;
  const selectedContourView = contourReportData.views.find(
    (currentViewRecord) => currentViewRecord.angle === selectedDirectionIndex * 45,
  );
  const frontAxisRecord = contourReportData.axis;
  const jawBoundaryRecord = selectedContourView?.jaw;
  const noseBoundaryRecord = selectedContourView?.nose;
  const formatPixelDistance = (pixelDistanceValue) =>
    pixelDistanceValue == null ? '미측정' : pixelDistanceValue.toFixed(2) + ' px';
  return (
    <section>
      <h3>코 중심과 턱선</h3>
      {frontAxisRecord && (
        <p>
          정면 코끝 · 중심축 대비 {formatPixelDistance(frontAxisRecord.noseFromAxisPx)} · 볼 중심 대비{' '}
          {formatPixelDistance(frontAxisRecord.noseFromCheeksPx)} · 좌우 깊이 차이{' '}
          {frontAxisRecord.mirrorMeanMm == null ? '미측정' : frontAxisRecord.mirrorMeanMm.toFixed(2) + ' mm'}
          {' '}({frontAxisRecord.mirrorPairs}쌍)
        </p>
      )}
      {selectedContourView ? (
        <>
          <p>
            턱선 평균 {formatPixelDistance(jawBoundaryRecord?.meanPx)} · 95백분위{' '}
            {formatPixelDistance(jawBoundaryRecord?.p95Px)} · 턱끝 {formatPixelDistance(jawBoundaryRecord?.chin.offset)}
            {noseBoundaryRecord && <> · 코끝 {formatPixelDistance(noseBoundaryRecord.tip.offset)}</>}
          </p>
          <svg viewBox="142 75 130 65" width="100%" role="img" aria-label="원화 점선과 모델 실선 윤곽">
            {selectedDirectionIndex === 0 && frontAxisRecord && (
              <line x1={frontAxisRecord.axisX} x2={frontAxisRecord.axisX} y1="77" y2="135" stroke="currentColor" strokeWidth=".4" />
            )}
            {[jawBoundaryRecord, noseBoundaryRecord].map((boundaryLineData, contourLineIndex) =>
              boundaryLineData && (
                <g key={contourLineIndex} fill="none" strokeWidth=".8">
                  <polyline points={boundaryLineData.model.join(' ')} stroke="currentColor" />
                  <polyline points={boundaryLineData.reference.join(' ')} stroke="var(--accent, currentColor)" strokeDasharray="2 1" />
                </g>
              ),
            )}
          </svg>
          <p>점선은 원화, 실선은 모델입니다. 정면 중심축에서 오른쪽이 양수입니다.</p>
        </>
      ) : <p>정면·사선·측면에서 윤곽을 확인할 수 있습니다.</p>}
    </section>
  );
}
function PoseAlignmentReport({ studioRevisionData }) {
  const poseFitReport = studioRevisionData.poseFit;
  if (!poseFitReport) return null;
  const stageScoreRecords = [
    studioRevisionData.appearance,
    studioRevisionData.cameraFit.appearance,
    poseFitReport.appearance,
  ];
  const formatOffsetSequence = (stageLandmarkRecords, readOffsetValue) =>
    stageLandmarkRecords.map((stageLandmarkData) => readOffsetValue(stageLandmarkData)?.toFixed(2) ?? '—').join(' → ');
  const frontStageLandmarks = poseFitReport.views[0].landmarks;
  return (
    <section className="studio-diagnostics">
      <h3>원화별 자세 정합</h3>
      <p>고정 → 카메라 → 자세 순서입니다. 본 회전은 검수 렌더에만 적용합니다.</p>
      <p>
        실루엣 {stageScoreRecords.map((stageScoreData) => formatPercentageValue(stageScoreData.components.silhouette)).join(' → ')}
        {' · '}얼굴 {stageScoreRecords.map((stageScoreData) => formatStudioPoints(stageScoreData.components.face)).join(' → ')}
        {' · '}종합 {stageScoreRecords.map((stageScoreData) => formatStudioPoints(stageScoreData.total)).join(' → ')}
      </p>
      <p>원래 본 기준 수평 / 상하 추가 회전(°)입니다. 각도는 원화에서 추정한 값입니다.</p>
      <div className="studio-table-wrap">
        <table>
          <thead><tr><th>원화</th><th>골반</th><th>가슴</th><th>목</th><th>머리</th><th>실루엣</th></tr></thead>
          <tbody>
            {poseFitReport.views.map((poseViewRecord) => (
              <tr key={poseViewRecord.slot}>
                <td>{poseViewRecord.slot + 1}</td>
                {poseViewRecord.angles.map((jointAnglePair, jointTableIndex) => (
                  <td key={poseFitReport.joints[jointTableIndex]}>{jointAnglePair.join(' / ')}</td>
                ))}
                <td>{stageScoreRecords.map((stageScoreData) =>
                  formatPercentageValue(stageScoreData.views[poseViewRecord.slot].silhouette)).join(' → ')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        정면 명암 위치 오차(px) · 화면 왼쪽 눈 {formatOffsetSequence(frontStageLandmarks, (stageFeatureData) => stageFeatureData.leftEye)}
        {' · '}오른쪽 눈 {formatOffsetSequence(frontStageLandmarks, (stageFeatureData) => stageFeatureData.rightEye)}
        {' · '}코 {formatOffsetSequence(frontStageLandmarks, (stageFeatureData) => stageFeatureData.nose)}
      </p>
      <div className="studio-table-wrap">
        <table>
          <thead><tr><th>원화</th><th>코끝 (px)</th><th>턱선 평균 (px)</th><th>턱끝 (px)</th></tr></thead>
          <tbody>
            {poseFitReport.views.filter((poseViewRecord) => poseViewRecord.landmarks[0].jaw !== undefined)
              .map(({ slot: viewSlotIndex, landmarks: stageLandmarkRecords }) => (
                <tr key={viewSlotIndex}>
                  <td>{viewSlotIndex + 1}</td>
                  <td>{formatOffsetSequence(stageLandmarkRecords, (stageFeatureData) => stageFeatureData.profile?.tip.offset)}</td>
                  <td>{formatOffsetSequence(stageLandmarkRecords, (stageFeatureData) => stageFeatureData.jaw?.meanPx)}</td>
                  <td>{formatOffsetSequence(stageLandmarkRecords, (stageFeatureData) => stageFeatureData.jaw?.chin.offset)}</td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
      <details>
        <summary>자세 정합 8방향 렌더</summary>
        <p>위부터 원화, 자세 정합 렌더, 색상 차이입니다.</p>
        <img src={referencePngPrefix + studioRevisionData.poseSheet} alt="가람의 원화별 자세 정합 결과" />
      </details>
    </section>
  );
}
function CameraAlignmentReport({ studioRevisionData }) {
  const cameraFitReport = studioRevisionData.cameraFit;
  if (!cameraFitReport) return null;
  const fixedScoreReport = studioRevisionData.appearance;
  const fittedScoreReport = cameraFitReport.appearance;
  const fixedContourViews = studioRevisionData.features?.contours?.views;
  const formatCameraPixels = (cameraPixelValue) => cameraPixelValue == null ? '—' : cameraPixelValue.toFixed(2);
  return (
    <section className="studio-diagnostics">
      <h3>원화별 카메라 정합</h3>
      <p>고정 시점 → 정합 시점 · 전신 윤곽으로 추정한 직교 카메라입니다. 96% 판정은 고정 시점을 사용합니다.</p>
      <p>
        실루엣 {formatPercentageValue(fixedScoreReport.components.silhouette)} → {formatPercentageValue(fittedScoreReport.components.silhouette)}
        {' · '}얼굴 {formatStudioPoints(fixedScoreReport.components.face)} → {formatStudioPoints(fittedScoreReport.components.face)}
        {' · '}종합 {formatStudioPoints(fixedScoreReport.total)} → {formatStudioPoints(fittedScoreReport.total)}
      </p>
      <p>원화 순서 기준입니다. 이동은 오른쪽과 아래가 양수이며, 고도가 양수이면 위에서 내려다봅니다.</p>
      <div className="studio-table-wrap">
        <table>
          <thead><tr>
            <th>원화</th><th>수평각</th><th>고도</th><th>배율</th><th>X / Y (px)</th><th>실루엣</th>
          </tr></thead>
          <tbody>
            {cameraFitReport.views.map((cameraViewRecord) => (
              <tr key={cameraViewRecord.slot}>
                <td>{cameraViewRecord.slot + 1}</td>
                <td>{cameraViewRecord.yaw.toFixed(2)}°</td>
                <td>{cameraViewRecord.elevation.toFixed(2)}°</td>
                <td>{cameraViewRecord.scale.toFixed(4)}×</td>
                <td>{formatCameraPixels(cameraViewRecord.offsetX)} / {formatCameraPixels(cameraViewRecord.offsetY)}</td>
                <td>{formatPercentageValue(cameraViewRecord.fixedIoU)} → {formatPercentageValue(cameraViewRecord.fittedIoU)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {fixedContourViews && (
        <div className="studio-table-wrap">
          <table>
            <thead><tr><th>원화</th><th>턱선 평균 오차 (px)</th><th>턱끝 오차 (px)</th></tr></thead>
            <tbody>
              {fixedContourViews.map((fixedContourRecord) => {
                const fittedCameraView = cameraFitReport.views[fixedContourRecord.angle / 45];
                return (
                  <tr key={fixedContourRecord.angle}>
                    <td>{fittedCameraView.slot + 1}</td>
                    <td>{formatCameraPixels(fixedContourRecord.jaw?.meanPx)} → {formatCameraPixels(fittedCameraView.jaw?.meanPx)}</td>
                    <td>{formatCameraPixels(fixedContourRecord.jaw?.chin.offset)} → {formatCameraPixels(fittedCameraView.jaw?.chin.offset)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <details>
        <summary>정합 시점 8방향 렌더</summary>
        <p>위부터 원화, 정합 렌더, 색상 차이입니다.</p>
        <img src={referencePngPrefix + studioRevisionData.cameraSheet} alt="원화별 카메라 정합 결과" />
      </details>
    </section>
  );
}
function ReviewFeatureDetails({ studioRevisionData }) {
  const measuredFeatureData = studioRevisionData.features;
  const [selectedDirectionIndex, setSelectedDirectionIndex] = useState(0);
  if (!measuredFeatureData) return <p>원화 종합 평가를 실행하면 세부 비교와 히트맵이 생성됩니다.</p>;
  const selectedEdgeScores = measuredFeatureData.edges[selectedDirectionIndex];
  return (
    <section className="studio-diagnostics">
      <h3>부위별 오차 히트맵</h3>
      <p>검정에서 노랑으로 갈수록 색 차이가 큽니다. 흰색은 배경입니다. 방향을 선택해 비교하세요.</p>
      <div className="studio-row">
        {measuredFeatureData.edges.map((edgeScoreRecord, directionIndexValue) => (
          <button
            key={directionIndexValue}
            aria-pressed={directionIndexValue === selectedDirectionIndex}
            onClick={() => setSelectedDirectionIndex(directionIndexValue)}
          >
            {directionIndexValue * 45}°
          </button>
        ))}
      </div>
      <FaceContourReview contourReportData={measuredFeatureData.contours} selectedDirectionIndex={selectedDirectionIndex} />
      <div className="studio-triptych">
        {[0, 1, 2].map((panelIndexValue) => (
          <figure key={panelIndexValue}>
            <figcaption>{['원화', '모델', '오차'][panelIndexValue]}</figcaption>
            <div
              style={{
                backgroundImage:
                  'url(' +
                  referencePngPrefix +
                  (panelIndexValue === 2 ? studioRevisionData.heatmap : studioRevisionData.comparison) +
                  ')',
                backgroundSize: panelIndexValue === 2 ? '400% 200%' : '800% 300%',
                backgroundPosition:
                  panelIndexValue === 2
                    ? ((selectedDirectionIndex % 4) * 100) / 3 +
                      '% ' +
                      Math.floor(selectedDirectionIndex / 4) * 100 +
                      '%'
                    : (selectedDirectionIndex * 100) / 7 + '% ' + panelIndexValue * 50 + '%',
              }}
            />
          </figure>
        ))}
      </div>
      <div className="studio-metrics">
        {Object.entries(edgeDisplayLabels).map(([edgeFieldName, edgeDisplayLabel]) => (
          <span key={edgeFieldName}>
            {edgeDisplayLabel}
            <strong>
              {selectedEdgeScores[edgeFieldName] == null
                ? '미검출'
                : formatPercentageValue(selectedEdgeScores[edgeFieldName])}
            </strong>
          </span>
        ))}
      </div>
      <h3>정면 위치와 크기 · px</h3>
      <p>명암으로 추정한 중심과 범위입니다. 세부 진단은 종합 점수와 별도로 표시합니다.</p>
      <div className="studio-table-wrap">
        <table>
          <thead>
            <tr>
              <th>부위</th>
              <th>원화</th>
              <th>모델</th>
              <th>중심 차이</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(featureDisplayLabels).map(([featureFieldName, featureDisplayLabel]) => {
              const featureScoreData = measuredFeatureData.face[featureFieldName];
              return (
                <tr key={featureFieldName}>
                  <th>{featureDisplayLabel}</th>
                  <td>{formatFeatureBox(featureScoreData.reference)}</td>
                  <td>{formatFeatureBox(featureScoreData.model)}</td>
                  <td>{featureScoreData.offset?.toFixed(2) ?? '미검출'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
function AppearanceReviewPanel({ studioRevisionData, saveStudioRevision, disableStudioChanges }) {
  const [improvementRoundCount, setImprovementRoundCount] = useState(2);
  const [selectedPartIndex, setSelectedPartIndex] = useState(0);
  const { appearance: currentAppearanceData, beforeAppearance: previousAppearanceData } = studioRevisionData;
  return (
    <GeneratorSectionCard
      title="원화 재현도"
      summary={
        currentAppearanceData
          ? formatStudioPoints(currentAppearanceData.total) + '점'
          : studioRevisionData.silhouette
            ? '평가 대기'
            : '원화 대조 필요'
      }
      defaultOpen
    >
      <p>
        가람 대기 원화용 추정치입니다. 얼굴은 정면과 양 사선에서, 머리와 의상은 8방향에서 영역별 명암 구조와
        색을 비교합니다. 실루엣 96% 판정은 별도로 유지합니다.
      </p>
      {!studioRevisionData.silhouette ? (
        <p>8방향 원화를 먼저 대조하세요.</p>
      ) : (
        disableStudioChanges && <p>처리가 끝나고 최신 리비전을 선택하면 평가·수정할 수 있습니다.</p>
      )}
      <button
        disabled={disableStudioChanges}
        onClick={() => saveStudioRevision(commands.evaluate, () => ({}))}
      >
        원화 종합 평가
      </button>
      <button
        disabled={disableStudioChanges}
        onClick={() => saveStudioRevision(commands.evaluate, () => ({ fitCamera: true }))}
      >
        8방향 카메라 자동 정합 · 재평가
      </button>
      <button
        disabled={disableStudioChanges}
        onClick={() => saveStudioRevision(commands.evaluate, () => ({ fitPose: true }))}
      >
        카메라 · 골반 · 가슴 · 목 · 머리 자동 정합
      </button>
      <PoseAlignmentReport studioRevisionData={studioRevisionData} />
      <CameraAlignmentReport studioRevisionData={studioRevisionData} />
      {currentAppearanceData && (
        <>
          <table>
            <thead>
              <tr>
                <th>측정 영역</th>
                <th>가중치</th>
                <th>수정 전</th>
                <th>현재</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(appearanceComponentLabels).map(
                ([componentFieldName, componentDisplayLabel]) => (
                  <tr key={componentFieldName}>
                    <th>{componentDisplayLabel}</th>
                    <td>{Math.round(100 * currentAppearanceData.weights[componentFieldName])}%</td>
                    <td>
                      {previousAppearanceData
                        ? formatStudioPoints(previousAppearanceData.components[componentFieldName])
                        : '—'}
                    </td>
                    <td>{formatStudioPoints(currentAppearanceData.components[componentFieldName])}</td>
                  </tr>
                ),
              )}
            </tbody>
            <tfoot>
              <tr>
                <th>종합</th>
                <td>100%</td>
                <td>{previousAppearanceData ? formatStudioPoints(previousAppearanceData.total) : '—'}</td>
                <td>{formatStudioPoints(currentAppearanceData.total)}</td>
              </tr>
            </tfoot>
          </table>
          <ReviewFeatureDetails studioRevisionData={studioRevisionData} />
          <details>
            <summary>8방향 원화와 모델 전체 비교</summary>{' '}
            <p>위에서부터 원화, 모델 기본색, 절대 색 차이 2배입니다. 열은 정면부터 45° 간격입니다.</p>
            <img
              src={referencePngPrefix + studioRevisionData.comparison}
              alt="가람 원화와 모델의 여덟 방향 색상·구조 비교"
            />
          </details>
          <div className="studio-row">
            <label>
              수정 부위
              <select
                value={selectedPartIndex}
                onChange={(selectionChangeEvent) =>
                  setSelectedPartIndex(Number(selectionChangeEvent.target.value))
                }
              >
                {studioRevisionData.appearanceParts.map((materialDisplayName, meshPartIndex) => (
                  <option key={meshPartIndex} value={meshPartIndex}>
                    {meshPartIndex} · {materialDisplayName}
                  </option>
                ))}
              </select>
            </label>
            <button
              disabled={disableStudioChanges}
              onClick={() => saveStudioRevision(commands.refine, () => ({ part: selectedPartIndex }))}
            >
              부위 색상 자동 수정 · 재평가
            </button>
          </div>
          <div className="studio-row">
            <label>
              개선 횟수
              <select
                value={improvementRoundCount}
                onChange={(inputChangeEvent) => setImprovementRoundCount(+inputChangeEvent.target.value)}
              >
                {[1, 2, 3].map((roundCountValue) => (
                  <option key={roundCountValue} value={roundCountValue}>
                    {roundCountValue}회
                  </option>
                ))}
              </select>
            </label>
            <button
              disabled={disableStudioChanges}
              onClick={() =>
                saveStudioRevision(commands.improve, () => ({
                  part: selectedPartIndex,
                  rounds: improvementRoundCount,
                }))
              }
            >
              메시 · 재질 반복 개선
            </button>
          </div>
          <p>반복 개선은 전신 윤곽과 선택한 재질을 차례로 평가합니다. 한 회 동안 개선이 없으면 멈춥니다.</p>
          {studioRevisionData.improvements && (
            <ol>
              {studioRevisionData.improvements.map((editStepRecord, stepTableIndex) => (
                <li key={stepTableIndex}>
                  {editStepRecord.round}회 · {improvementStageLabels[editStepRecord.stage]} ·{' '}
                  {editStepRecord.accepted ? '반영' : '유지'} ·{' '}
                  {editStepRecord.reason ??
                    formatStudioPoints(editStepRecord.before) +
                      ' → ' +
                      formatStudioPoints(editStepRecord.after)}
                </li>
              ))}
            </ol>
          )}
          <p>
            선택한 부위의 기본색 계수를 조절합니다. 실루엣이 유지되거나 개선되고 종합 점수가 오를 때만 새
            리비전을 저장합니다.
          </p>
        </>
      )}
    </GeneratorSectionCard>
  );
}
const workReviewQuery = 'review';
async function loadStudioRevision(projectNameValue, projectRevisionNumber, reviewId) {
  const revisionManifestData = await executeStudioCommand(commands.read, {
    project: projectNameValue,
    revision: projectRevisionNumber,
  });
  if (reviewId && revisionManifestData.workReviews?.some((item) => item.id === reviewId)) {
    const { project, revision, revisions, workReviews } = revisionManifestData;
    const review = await executeStudioCommand(commands.file, { project, revision, reviewId, kind: kinds.model });
    return {
      project, revision, revisions, workReviews, reviewId, reviewLabel: review.label,
      symmetry: review.symmetry, guideAngles: review.guideAngles, registeredSheets: review.registeredSheets, sheetRegistration: review.sheetRegistration, napeReview: review.napeReview, headSilhouette: review.headSilhouette, jawRig: review.jawRig,
      sideBodySheet: review.sideBodySheet, sideHeadSheet: review.sideHeadSheet,
      model: review.data, sourceModel: review.data, structure: review.structure,
      comparison: review.comparison, shapeEvidence: review.shapeEvidence, lidSections: review.lidSections, irisOptics: review.irisOptics, irisFit: review.irisFit,
      silhouetteViews: review.silhouetteViews, combinedPoses: review.combinedPoses,
      oralPoses: review.oralPoses, expressionPoses: review.expressionPoses,
      dentalViews: review.dentalViews,
      earOutlines: review.earOutlines,
      visibleEarOutlines: review.visibleEarOutlines,
      earSections: review.earSections,
      earStructures: review.earStructures,
      eyeOpening: review.eyeOpening,
      yawComparison: review.yawComparison,
      earPlacement: review.earPlacement,
      overlayLevels: review.overlayLevels,
      overlayBefore: review.overlayBefore,
      overlayGaps: review.overlayGaps,
      overlayContacts: review.overlayContacts,
      earCorrespondence: review.earCorrespondence,
      primaryContours: review.primaryContours,
      faceOutlineScores: review.faceOutlineScores, faceContours: review.faceContours,
      guideScores: review.guideScores, faceGuides: review.faceGuides, bodyGuides: review.bodyGuides,
      earVolume: review.earVolume,
      shadedComparison: review.shadedComparison, curves: [], files: {}, silhouette: { mean: review.meanIoU },
    };
  }
  const [
    originalModelBytes,
    bakedModelBytes,
    motionTrackData,
    silhouetteMaskBytes,
    comparisonImageBytes,
    heatmapImageBytes,
    cameraSheetBytes,
    poseSheetBytes,
  ] = await Promise.all(
    [kinds.model, kinds.baked, kinds.tracks, kinds.mask, kinds.comparison, kinds.heatmap, kinds.cameraSheet, kinds.poseSheet].map(
      (studioFileKind) =>
        revisionManifestData.files[studioFileKind]
          ? readStudioFile(revisionManifestData, studioFileKind, studioFileKind === kinds.model)
          : null,
    ),
  );
  return {
    ...revisionManifestData,
    sourceModel: originalModelBytes,
    model: bakedModelBytes ?? originalModelBytes,
    mask: silhouetteMaskBytes,
    comparison: comparisonImageBytes,
    heatmap: heatmapImageBytes,
    cameraSheet: cameraSheetBytes,
    poseSheet: poseSheetBytes,
    tracks: motionTrackData ? JSON.parse(new TextDecoder().decode(decodeStudioBytes(motionTrackData))) : null,
  };
}
export default function ModelingStudioPage() {
  const [availableStudioProjects, setAvailableStudioProjects] = useState([]),
    [availableMotionJobs, setAvailableMotionJobs] = useState([]);
  const [studioRevisionData, setStudioRevisionData] = useState(null),
    [studioErrorMessage, setStudioErrorMessage] = useState('');
  const [isCommandRunning, setIsCommandRunning] = useState(false),
    [projectNameInput, setProjectNameInput] = useState(''),
    [selectedMotionJob, setSelectedMotionJob] = useState('');
  const [showCreationForm, setShowCreationForm] = useState(false);
  const modelFileInput = useRef(),
    referenceFileInput = useRef(),
    studioOperationLock = useRef(false);
  const [isExportRunning, setIsExportRunning] = useState(false);
  const isStudioBusy = isCommandRunning || isExportRunning;
  const viewportPreferences = useRef({});
  const [activeWorkspaceStage, setActiveWorkspaceStage] = useState(workspace.model);
  const [focusReviews, setFocusReviews] = useState(true);
  const [reviewPanel, setReviewPanel] = useState('');
  const [compactReview, setCompactReview] = useState(false);
  const reviewing = Boolean(studioRevisionData?.reviewId);
  const focusedReview = Boolean(studioRevisionData?.reviewId && focusReviews);
  const [useWideWorkspace, setUseWideWorkspace] = useState(false);
  const reviewIndex = studioRevisionData?.workReviews?.findIndex(item => item.id === studioRevisionData.reviewId) ?? -1;
  const latestRevisionNumber = studioRevisionData?.revisions.at(-1);
  async function performStudioOperation(studioOperationTask) {
    if (studioOperationLock.current) return;
    studioOperationLock.current = true;
    setIsCommandRunning(true);
    setStudioErrorMessage('');
    try {
      await studioOperationTask();
    } catch (failureReasonValue) {
      setStudioErrorMessage(failureReasonValue.message || String(failureReasonValue));
    } finally {
      setIsCommandRunning(false);
      studioOperationLock.current = false;
    }
  }
  async function openStudioProject(projectNameValue, projectRevisionNumber, reviewId) {
    if (!projectNameValue) return;
    const loadedRevisionData = await loadStudioRevision(projectNameValue, projectRevisionNumber, reviewId);
    if (loadedRevisionData.reviewId) setActiveWorkspaceStage(workspace.review);
    setStudioRevisionData(loadedRevisionData);
    setSelectedMotionJob(loadedRevisionData.job ?? '');
    const projectPageUrl = new URL(location.href);
    projectPageUrl.searchParams.set(studioProjectQuery, projectNameValue);
    if (loadedRevisionData.reviewId) projectPageUrl.searchParams.set(workReviewQuery, loadedRevisionData.reviewId);
    else projectPageUrl.searchParams.delete(workReviewQuery);
    history.replaceState(null, '', projectPageUrl);
  }
  async function refreshStudioProjects(projectNameValue, reviewId) {
    const availableProjectList = (await executeStudioCommand(commands.list)).projects;
    setAvailableStudioProjects(availableProjectList);
    if (availableProjectList.length)
      await openStudioProject(projectNameValue || availableProjectList[0].project, undefined, reviewId);
    else setShowCreationForm(true);
  }
  async function refreshMotionHistory() {
    const historyResponseData = await managementCommand(
      managementServiceIds.animationGpt,
      managementCommandIds.history,
    );
    setAvailableMotionJobs(
      historyResponseData.jobs.filter(
        (motionJobRecord) => motionJobRecord.status === generationStatus.completed,
      ),
    );
  }
  useEffect(() => {
    performStudioOperation(async () => {
      const query = new URLSearchParams(location.search);
      await refreshStudioProjects(query.get(studioProjectQuery), query.get(workReviewQuery));
      await refreshMotionHistory();
    });
  }, []);
  const createStudioProject = () =>
    performStudioOperation(async () => {
      const selectedModelFile = modelFileInput.current.files[0];
      const createdProjectData = await executeStudioCommand(commands.create, {
        project: projectNameInput.trim(),
        ...(selectedModelFile
          ? {
              model: await encodeStudioFile(selectedModelFile),
            }
          : {}),
      });
      setShowCreationForm(false);
      setProjectNameInput('');
      await refreshStudioProjects(createdProjectData.project);
    });
  const saveStudioRevision = (studioCommandName, buildCommandPayload) =>
    performStudioOperation(async () => {
      if (studioRevisionData.reviewId) throw new Error('작업 검수본은 읽기 전용입니다.');
      const commandPayloadData = await buildCommandPayload();
      const commandResultData = await executeStudioCommand(studioCommandName, {
        project: studioRevisionData.project,
        base: studioCommandName === commands.restore ? latestRevisionNumber : studioRevisionData.revision,
        ...commandPayloadData,
      });
      await refreshStudioProjects(commandResultData.project);
    });
  const downloadRevisionFile = (studioFileKind) =>
    performStudioOperation(async () => {
      const encodedFileData = await readStudioFile(studioRevisionData, studioFileKind);
      downloadStudioBlob(
        studioRevisionData.project +
          '-r' +
          studioRevisionData.revision +
          '-' +
          studioFileKind +
          '.' +
          studioFileExtensions[studioFileKind],
        new Blob([decodeStudioBytes(encodedFileData)]),
      );
    });
  return (
    <main className="single-generator-shell generator-page-standalone-shell">
      <article
        className="single-generator-page generator-page-common studio-page"
        data-wide={reviewing ? focusedReview || !compactReview : useWideWorkspace}
        data-reviewing={reviewing}
        data-review-panel={focusedReview ? '' : reviewPanel}
        data-review-focus={focusedReview}
      >
        {studioRevisionData?.reviewId && (
          <div className="studio-row studio-review-mode" role="group" aria-label="검수 화면 배치">
            <strong>{studioRevisionData.project} · 검수</strong>
            <button aria-pressed={focusReviews} onClick={() => setFocusReviews(true)}>집중 보기</button>
            <button aria-pressed={!focusReviews} onClick={() => setFocusReviews(false)}>전체 기능</button>
          </div>
        )}
        {reviewing && !focusedReview && (
          <div className="studio-row studio-management" role="group" aria-label="스튜디오 관리">
            <button aria-expanded={reviewPanel === 'project'}
              onClick={() => setReviewPanel(reviewPanel === 'project' ? '' : 'project')}>프로젝트 관리</button>
            <button aria-expanded={reviewPanel === 'help'}
              onClick={() => setReviewPanel(reviewPanel === 'help' ? '' : 'help')}>사용설명 · 변경 기록</button>
            <button disabled={isStudioBusy} onClick={() => performStudioOperation(() =>
              openStudioProject(studioRevisionData.project, studioRevisionData.revision))}>등록본 복귀</button>
            <small>등록본 r{studioRevisionData.revision} · 메시 {studioRevisionData.structure.parts.length}개 · 삼각형 {studioRevisionData.structure.triangles.toLocaleString()}개</small>
          </div>
        )}
        <GeneratorPageIdentity
          service={studioServiceName}
          changelogCard
          description="한 모델에서 조형과 리깅을 편집하고 원본 손목선, 자동 궤적, 양팔 IK를 비교합니다."
        />
        <GeneratorUsage generator={studioServiceName} />
        {studioRevisionData && (
          <nav aria-label="제작 단계" className="studio-row studio-navigation">
            {Object.entries(studioWorkspaceLabels).map(
              ([stageIdentifierValue, stageDisplayLabel], stageTableIndex) => (
                <button
                  key={stageIdentifierValue}
                  disabled={isStudioBusy || (!!studioRevisionData.reviewId && stageIdentifierValue !== workspace.review)}
                  aria-pressed={activeWorkspaceStage === stageIdentifierValue}
                  onClick={() => setActiveWorkspaceStage(stageIdentifierValue)}
                >
                  <small>0{stageTableIndex + 1}</small> {stageDisplayLabel}
                </button>
              ),
            )}
            <button disabled={isStudioBusy} onClick={() => reviewing ? setCompactReview(!compactReview) : setUseWideWorkspace(!useWideWorkspace)}>
              {(reviewing ? !compactReview : useWideWorkspace) ? '기본 폭' : '넓게 보기'}
            </button>
          </nav>
        )}
        <fieldset disabled={isStudioBusy} className="studio-row studio-project-picker">
          <label>
            프로젝트
            <select
              value={studioRevisionData?.project ?? ''}
              onChange={(inputChangeEvent) =>
                performStudioOperation(() => openStudioProject(inputChangeEvent.target.value))
              }
            >
              <option value="" disabled>
                선택
              </option>
              {availableStudioProjects.map((projectListEntry) => (
                <option key={projectListEntry.project} value={projectListEntry.project}>
                  {projectListEntry.project}
                </option>
              ))}
            </select>
          </label>
          {studioRevisionData && (
            <label>
              리비전
              <select
                value={studioRevisionData.revision}
                onChange={(inputChangeEvent) =>
                  performStudioOperation(() =>
                    openStudioProject(studioRevisionData.project, +inputChangeEvent.target.value),
                  )
                }
              >
                {[...studioRevisionData.revisions].reverse().map((revisionNumberValue) => (
                  <option key={revisionNumberValue} value={revisionNumberValue}>
                    r{revisionNumberValue}
                    {revisionNumberValue === latestRevisionNumber ? ' · 최신' : ''}
                  </option>
                ))}
              </select>
            </label>
          )}
          {!!studioRevisionData?.workReviews?.length && (
            <label className="studio-review-picker">
              작업 검수본
              <select
                value={studioRevisionData.reviewId ?? ''}
                onChange={({target}) => performStudioOperation(() =>
                  openStudioProject(studioRevisionData.project, studioRevisionData.revision, target.value))}
              >
                <option value="">등록본 r{studioRevisionData.revision}</option>
                {studioRevisionData.workReviews.map(({id, label}) =>
                  <option key={id} value={id}>{label}</option>)}
              </select>
            </label>
          )}
          {reviewing && [-1, 1].map(step => {
            const adjacent = studioRevisionData.workReviews[reviewIndex + step];
            const label = step < 0 ? '이전' : '다음';
            return <button key={step} className="studio-review-step" disabled={!adjacent}
              title={adjacent?.label ?? label + ' 검수본 없음'} aria-label={label + ' 검수본'}
              onClick={() => performStudioOperation(() => openStudioProject(
                studioRevisionData.project, studioRevisionData.revision, adjacent.id))}>{label}</button>;
          })}
          <button
            onClick={() => performStudioOperation(() => refreshStudioProjects(studioRevisionData?.project))}
          >
            최신 불러오기
          </button>
          <button onClick={() => setShowCreationForm(!showCreationForm)}>
            {showCreationForm ? '닫기' : '새 프로젝트'}
          </button>
          {studioRevisionData && !studioRevisionData.reviewId && latestRevisionNumber !== studioRevisionData.revision && (
            <button
              onClick={() =>
                saveStudioRevision(commands.restore, () => ({
                  target: studioRevisionData.revision,
                }))
              }
            >
              이 버전으로 새 리비전 만들기
            </button>
          )}
        </fieldset>
        {showCreationForm && (
          <fieldset className="studio-row" disabled={isStudioBusy}>
            <label>
              프로젝트 이름
              <input
                maxLength={64}
                value={projectNameInput}
                onChange={(inputChangeEvent) => setProjectNameInput(inputChangeEvent.target.value)}
                placeholder="가람-기본복장"
              />
            </label>
            <label>
              GLB · 생략하면 기본 인체
              <input ref={modelFileInput} type="file" accept=".glb" />
            </label>
            <button disabled={!projectNameInput.trim()} onClick={createStudioProject}>
              프로젝트 만들기
            </button>
          </fieldset>
        )}
        {studioErrorMessage && <p role="alert">{studioErrorMessage}</p>}
        {isCommandRunning && <p className="studio-progress" role="status">프로젝트 처리 중…</p>}
        {studioRevisionData && (
          <>
            <div className="studio-row studio-project-summary">
              <h2 title={studioRevisionData.project}>
                {studioRevisionData.project} · {studioRevisionData.reviewLabel ?? `r${studioRevisionData.revision}`}
              </h2>
              <span>
                {studioRevisionData.structure.parts.length}개 메시 · 삼각형{' '}
                {studioRevisionData.structure.triangles.toLocaleString()}개 · 스킨{' '}
                {studioRevisionData.structure.skins}개
              </span>
              {studioRevisionData.metrics ? (
                <span>
                  {studioRevisionData.metrics.frames}F · {studioRevisionData.metrics.fps}fps · 수정{' '}
                  {studioRevisionData.curves.length}회
                </span>
              ) : (
                <span>궤적 미연결</span>
              )}
            </div>
            {studioRevisionData.reviewId && (
              <div className="studio-row" role="group" aria-label="작업 검수 전환">
                <strong>읽기 전용 · 등록 실루엣 {(studioRevisionData.silhouette.mean * 100).toFixed(3)}%</strong>
                {studioRevisionData.headSilhouette && (
                  <strong>두상 측면 IoU {(studioRevisionData.headSilhouette.iou * 100).toFixed(2)}%</strong>
                )}
                {reviewPanel === 'project' && !focusedReview && studioRevisionData.workReviews.slice(-2).reverse().map(({id, label}) =>
                  <button key={id} disabled={isStudioBusy} aria-pressed={id === studioRevisionData.reviewId}
                    onClick={() => performStudioOperation(() =>
                      openStudioProject(studioRevisionData.project, studioRevisionData.revision, id))}>
                    {label}
                  </button>)}
              </div>
            )}
            {!studioRevisionData.reviewId && latestRevisionNumber !== studioRevisionData.revision && (
              <p role="status">이전 리비전은 읽기 전용입니다. 편집하려면 위에서 새 리비전을 만드세요.</p>
            )}
            <StudioViewport
              focusedReview={reviewing}
              preferences={viewportPreferences}
              activeWorkspaceStage={activeWorkspaceStage}
              openRevisionNumber={(revisionNumberValue) =>
                performStudioOperation(() =>
                  openStudioProject(studioRevisionData.project, revisionNumberValue),
                )
              }
              onExport={setIsExportRunning}
              key={JSON.stringify([
                studioRevisionData.project,
                studioRevisionData.job,
                Boolean(studioRevisionData.reviewId),
                studioRevisionData.metrics?.frames,
              ])}
              asset={studioRevisionData}
              save={saveStudioRevision}
              reportError={setStudioErrorMessage}
              disabled={isStudioBusy || !!studioRevisionData.reviewId || latestRevisionNumber !== studioRevisionData.revision}
            />
            {activeWorkspaceStage === workspace.motion && (
              <GeneratorSectionCard
                title="AnimationGPT 모션 연결"
                summary={studioRevisionData.job || '20fps · 22관절'}
                defaultOpen
              >
                <p>
                  기존 생성기에서 새 동작을 만들거나 완료한 이력을 선택합니다. 새 모션은 기존 수정 키를 제외한
                  새 리비전으로 시작합니다.
                </p>
                <div className="studio-row">
                  <a href={animationGeneratorPath} target="_blank" rel="noreferrer">
                    모션 생성기 열기
                  </a>
                  <button
                    disabled={isStudioBusy}
                    onClick={() => performStudioOperation(refreshMotionHistory)}
                  >
                    완료 이력 갱신
                  </button>
                </div>
                <label>
                  완료 모션
                  <select
                    value={selectedMotionJob}
                    onChange={(inputChangeEvent) => setSelectedMotionJob(inputChangeEvent.target.value)}
                  >
                    <option value="">작업 선택</option>
                    {availableMotionJobs.map((currentListItem) => (
                      <option value={currentListItem.id} key={currentListItem.id}>
                        {currentListItem.history_tag} · {currentListItem.id}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  disabled={
                    isStudioBusy || !selectedMotionJob || latestRevisionNumber !== studioRevisionData.revision
                  }
                  onClick={() =>
                    saveStudioRevision(commands.motion, () => ({
                      job: selectedMotionJob,
                    }))
                  }
                >
                  리타기팅 · 궤적 생성
                </button>
              </GeneratorSectionCard>
            )}
            {activeWorkspaceStage === workspace.review && (
              <LidComparison key={studioRevisionData.project} project={studioRevisionData.project}
                reviews={studioRevisionData.workReviews} busy={isStudioBusy} perform={performStudioOperation} />
            )}
            {studioRevisionData.headSilhouette && (
              <>
                <SheetAudit review={studioRevisionData} />
                {studioRevisionData.symmetry && <SymmetryAudit report={studioRevisionData.symmetry} registration={studioRevisionData.sheetRegistration} />}
                {studioRevisionData.guideAngles && <GuideAngles report={studioRevisionData.guideAngles} />}
                {studioRevisionData.napeReview && <NapeReview report={studioRevisionData.napeReview} />}
                <HeadSilhouette report={studioRevisionData.headSilhouette} />
                {studioRevisionData.headSilhouette.jawBoundary && (
                  <JawBoundary report={studioRevisionData.headSilhouette.jawBoundary}
                    rig={studioRevisionData.jawRig} sheet={studioRevisionData.sideHeadSheet} />
                )}
              </>
            )}
            {(studioRevisionData.faceGuides || studioRevisionData.bodyGuides) && (
              <ReferenceGuides key={studioRevisionData.reviewId} review={studioRevisionData} prefix={referencePngPrefix} />
            )}
            {studioRevisionData.silhouetteViews && (
              <details open>
                <summary>실루엣 비교</summary>
                {!studioRevisionData.faceGuides && !studioRevisionData.bodyGuides && <p>빨강은 원화 밖으로 나온 부분, 파랑은 원화보다 부족한 부분입니다.</p>}
                <img src={referencePngPrefix + studioRevisionData.silhouetteViews} alt="원화 대비 실루엣 오차" />
              </details>
            )}
            {studioRevisionData.combinedPoses && (
              <details>
                <summary>복합 표정 · 정면과 사선</summary>
                <img src={referencePngPrefix + studioRevisionData.combinedPoses} alt="시선과 눈꺼풀, 입의 동시 변형" />
              </details>
            )}
            {studioRevisionData.shadedComparison && (
              <details open>
                <summary>단색 음영 비교 · 원화 / 이전 후보 / 현재 후보</summary>
                <p>두 후보에 같은 조명을 적용했습니다. 정점색을 제외하고 주변 면이 빛을 가리는 정도를 반영했습니다.</p>
                <img src={referencePngPrefix + studioRevisionData.shadedComparison}
                  alt={studioRevisionData.reviewLabel + ' 원화와 전후 후보의 단색 음영 비교'} />
              </details>
            )}
            {(studioRevisionData.visibleEarOutlines || studioRevisionData.earOutlines) && (
              <details open>
                <summary>귀 사선 윤곽 · 원화 / 이전 / 후보 / 중첩</summary>
                <p>앞 사선 두 방향과 뒤 사선 두 방향입니다. 마지막 행에서 청록은 원화 추정선, 노랑은 귀 영역의 투영선, 빨강은 최대 편차입니다. {studioRevisionData.visibleEarOutlines ? "두상에 가린 면은 제외했습니다." : "두상에 가린 면도 투영됩니다."}</p>
                <img src={referencePngPrefix + (studioRevisionData.visibleEarOutlines || studioRevisionData.earOutlines)}
                  alt="원화와 두 후보의 단색 귀 비교 및 윤곽선 오차" />
              </details>
            )}
            {studioRevisionData.earVolume && (
              <details open>
                <summary>귀 볼륨 · 고정 위치와 중심 정합 비교</summary>
                <p>렌더는 고정 시점입니다. 오른쪽 열만 귀 중심을 맞춰 상대 깊이 편차를 계산했습니다. 각 열에서 전후 변화만 비교하세요. 대시는 표본 부족입니다.</p>
                <a href={referencePngPrefix + studioRevisionData.earVolume} download="ear-volume.png">비교표 원본 저장</a>
                <img src={referencePngPrefix + studioRevisionData.earVolume} alt="여덟 시점에서 위치 보정 전후의 구조별 귀 볼륨 비교" />
              </details>
            )}
            {studioRevisionData.yawComparison && (
              <details>
                <summary>측면 카메라 비교 · 좌우</summary>
                <p>왼쪽부터 원화, 고정 시점, 눈·코·입과 실루엣을 함께 고려한 시점, 귀만 맞춘 시점입니다. 정점 색을 사용해 홍채 셰이더는 제외했습니다. 평가 카메라는 그대로 유지됩니다.</p>
                <img src={referencePngPrefix + studioRevisionData.yawComparison} alt="좌우 측면 회전 각도에 따른 귀와 코의 윤곽 오차" />
              </details>
            )}
            {studioRevisionData.earPlacement && (
              <details open>
                <summary>귀 위치와 형상 오차 분리 · 8방향</summary>
                <p>청록은 원화 추정선, 보라는 이전 후보, 주황은 현재 후보입니다. 고정은 실제 투영 오차입니다. 중심 정합은 윤곽 중심만 옮겨 계산한 형상 오차입니다.</p>
                <img src={referencePngPrefix + studioRevisionData.earPlacement} alt="시점별 귀 윤곽의 위치와 형상 비교" />
              </details>
            )}
            {studioRevisionData.earStructures && (
              <details open>
                <summary>귀 구조별 볼륨 · 8방향 비교</summary>
                <p>원화에 표시한 7개 영역과 같은 위치의 메시를 비교합니다. 상대 깊이 편차는 AI 추정값을 사용합니다. 초록은 감소, 주황은 증가, 대시는 가림 또는 표본 부족입니다.</p>
                <a href={referencePngPrefix + studioRevisionData.earStructures} download="ear-structures.png">비교표 원본 저장</a>
                <img src={referencePngPrefix + studioRevisionData.earStructures} alt="시점별 원화 구조선과 전후 단색 렌더, 구조별 상대 깊이 편차" />
              </details>
            )}
            {studioRevisionData.earSections && (
              <details open>
                <summary>귓바퀴 단면 · 귓불에서 이륜 상단까지</summary>
                <p>파랑은 이전 후보, 초록은 현재 후보입니다. 가로선은 각 단면의 중심을 지나는 메시 두께입니다.</p>
                <img src={referencePngPrefix + studioRevisionData.earSections} alt="귀 네 구간의 단면과 두께 비교" />
              </details>
            )}
            {studioRevisionData.dentalViews && (
              <details>
                <summary>치열 분리 검수 · 정면 / 측면 / 상하 교합면</summary>
                <p>각 시점을 따로 확대했습니다. 위아래 앞니의 겹침은 측면에서 확인하세요.</p>
                <img src={referencePngPrefix + studioRevisionData.dentalViews}
                  alt="잇몸과 치아만 표시한 중립 자세의 네 시점" />
              </details>
            )}
            {studioRevisionData.expressionPoses && (
              <details>
                <summary>입 모양 비교 · 정점색과 단색 음영</summary>
                <p>위에서부터 다물기, 미소, 아, 이, 우, 오, 입을 벌린 미소입니다.</p>
                <img src={referencePngPrefix + studioRevisionData.expressionPoses}
                  alt="표정과 모음별 입술 및 치아 노출 비교" />
              </details>
            )}
            {studioRevisionData.oralPoses && (
              <details>
                <summary>입 벌리기 · 0° / 7° / 14°</summary>
                <p>왼쪽은 정점색, 오른쪽은 단색 음영입니다. 입꼬리와 치아 노출을 비교하세요.</p>
                <img src={referencePngPrefix + studioRevisionData.oralPoses}
                  alt="하악 회전 단계별 입술과 구강 검수" />
              </details>
            )}
            {studioRevisionData.eyeOpening && (
              <details open>
                <summary>안구 노출 윤곽 · 정면과 양쪽 사선</summary>
                <p>왼쪽부터 원화, 이전 후보, 현재 후보입니다. 청록은 원화에서 손으로 표시한 경계이고 주황은 눈꺼풀과 속눈썹에 가리지 않은 안구의 윤곽입니다. 각 시점에서 화면 왼쪽 눈과 오른쪽 눈을 순서대로 표시합니다.</p>
                <img src={referencePngPrefix + studioRevisionData.eyeOpening} alt="원화와 실제 안구 노출 영역의 폭 및 겹침 비교" />
              </details>
            )}
            {(studioRevisionData.irisFit || studioRevisionData.irisOptics) && (
              <details open>
                <summary>홍채 굴절 비교 · 정면 / 양 사선 / 양 측면</summary>
                <p>왼쪽부터 원화, 기본색, 굴절 미리보기입니다. 검수 셰이더에서 홍채 굴절 비교를 선택하면 회전하며 확인할 수 있습니다. 효과는 GLB에 저장되지 않습니다.</p>
                <img src={referencePngPrefix + (studioRevisionData.irisFit ?? studioRevisionData.irisOptics)}
                  alt="원화와 기존 안구 및 굴절을 적용한 안구의 다섯 방향 비교" />
                {studioRevisionData.irisFit && studioRevisionData.irisOptics && (
                  <details>
                    <summary>보정 전 굴절 비교표</summary>
                    <img src={referencePngPrefix + studioRevisionData.irisOptics}
                      alt="홍채 폭 보정 전의 다섯 방향 비교" />
                  </details>
                )}
              </details>
            )}
            {studioRevisionData.lidSections && (
              <details>
                <summary>눈꺼풀과 안와 검수</summary>
                <p>안와 노출 비교표의 마지막 두 열에서 빨강은 안구 중심 뒤쪽 내벽, 청록은 앞쪽 내벽입니다. 개폐 단면표에서 노랑은 후보 눈꺼풀, 파랑은 안구, 회색은 기존 두상입니다.</p>
                <img src={referencePngPrefix + studioRevisionData.lidSections}
                  alt="눈꺼풀과 안구 주변의 조형 비교" />
              </details>
            )}
            {studioRevisionData.shapeEvidence && studioRevisionData.faceGuides && (
              <details><summary>부위별 형상 비교</summary>
                <img src={referencePngPrefix + studioRevisionData.shapeEvidence} alt="부위별 형상 비교" />
              </details>
            )}
            {studioRevisionData.shapeEvidence && !studioRevisionData.faceGuides && (
              <details open>
                <summary>귀 뒤쪽 · 채색과 실제 굴곡 구분</summary>
                <p>원화 / 조명 없는 정점색 / 색 경계 후보 / 좌광 / 우광 / 메시 깊이 / 가시 단면</p>
                <p>청록은 깊이와 법선 변화가 작지만 색이 급변한 곳입니다. 금색 등고선은 5mm 간격이며 단면의 세 색은 왼쪽 깊이 그림의 표본 높이와 같습니다.</p>
                <img src={referencePngPrefix + studioRevisionData.shapeEvidence}
                  alt={studioRevisionData.reviewLabel + ' 귀 후방 사선과 정후면의 조명 및 실제 깊이 비교'} />
              </details>
            )}
            {studioRevisionData.overlayBefore && (
              <details open>
                <summary>정면 파랑 · 측면 빨강 · 9방향 중첩</summary>
                <p>정면 중심에서 좌우와 상하로 45°씩 회전합니다. 사선 원화는 사용하지 않습니다.</p>
                <p>깊이 보정 전</p>
                <img src={referencePngPrefix + studioRevisionData.overlayBefore} alt="보정 전 9방향" />
                <p>깊이 보정 후</p>
                <img src={referencePngPrefix + studioRevisionData.comparison} alt="보정 후 9방향" />
                <p>왼쪽은 보정 전, 오른쪽은 보정 후입니다. 더 앞선 면의 색으로 표시하며 0.6mm 이내는 흰색입니다.</p>
                <img src={referencePngPrefix + studioRevisionData.overlayGaps} alt="표면 간 깊이 차이" />
                <p>노란 점은 측면 메시와 교차한 정면 삼각형의 중심입니다.</p>
                <img src={referencePngPrefix + studioRevisionData.overlayContacts} alt="교차 삼각형 위치" />
                <p>부위별 가변 등고선 · 각 쌍의 왼쪽은 보정 전, 오른쪽은 보정 후입니다. 두 표면의 기준 높이는 같습니다.</p>
                <img src={referencePngPrefix + studioRevisionData.overlayLevels} alt="이마, 눈, 코, 볼, 귀, 턱의 가변 등고선" />
              </details>
            )}
            {studioRevisionData.reviewId && !studioRevisionData.overlayBefore && (
              <details open>
                <summary>{studioRevisionData.primaryContours ? "원화 / 무채색 / 실루엣 차이" : "원화 비교"}</summary>
                <img src={referencePngPrefix + studioRevisionData.comparison}
                  alt={studioRevisionData.reviewLabel + ' 원화 비교'} />
                {studioRevisionData.primaryContours && <img src={referencePngPrefix + studioRevisionData.primaryContours} alt="등고선 원화 / 메시 / 중첩" />}
                {studioRevisionData.earCorrespondence && (
                  <>
                    <p>위는 기준본, 아래는 수정본입니다. 초록은 귀 영역, 빨강은 영역 밖, 파랑은 메시 부족, 노랑은 가림입니다.</p>
                    <img src={referencePngPrefix + studioRevisionData.earCorrespondence} alt="정면 원화와 메시, 귀 대응 판정, 측면 재투영과 메시" />
                  </>
                )}
              </details>
            )}
            {!studioRevisionData.reviewId && activeWorkspaceStage === workspace.review && (
              <>
                {' '}
                <DepthContourPanel key={JSON.stringify([studioRevisionData.project, studioRevisionData.revision])}
                  project={studioRevisionData.project} revision={studioRevisionData.revision} />
                <GeneratorSectionCard
                  title="8방향 실루엣"
                  summary={
                    studioRevisionData.silhouette
                      ? '평균 ' + formatPercentageValue(studioRevisionData.silhouette.mean) + ' / 목표 96%'
                      : '정면부터 45° 간격 · 목표 96%'
                  }
                  defaultOpen
                >
                  <p>
                    장비 없는 대기 모델을 4열 2행 원화와 비교합니다. 주황은 부족, 청록은 초과, 남색은 일치한
                    영역입니다.
                  </p>
                  <div className="studio-row">
                    <input
                      key={JSON.stringify([studioRevisionData.project, studioRevisionData.revision])}
                      aria-label="8방향 원화"
                      type="file"
                      accept="image/png"
                      ref={referenceFileInput}
                    />
                    <button
                      disabled={isStudioBusy || !!studioRevisionData.reviewId || latestRevisionNumber !== studioRevisionData.revision}
                      onClick={() =>
                        saveStudioRevision(commands.silhouette, async () => ({
                          reference: await encodeStudioFile(referenceFileInput.current.files[0]),
                        }))
                      }
                    >
                      원화 대조
                    </button>
                  </div>
                  <button
                    disabled={
                      !studioRevisionData.silhouette ||
                      isStudioBusy ||
                      latestRevisionNumber !== studioRevisionData.revision
                    }
                    onClick={() => saveStudioRevision(commands.optimize, () => ({}))}
                  >
                    단일 모델 윤곽 최적화
                  </button>
                  {studioRevisionData.silhouette && (
                    <>
                      <strong>
                        {studioRevisionData.silhouette.passed ? '목표 달성' : '목표 미달'} · 현재 정렬의 반대
                        방향 비교 상한 {formatPercentageValue(studioRevisionData.silhouette.alignedBound)}
                      </strong>
                      <p>
                        {studioRevisionData.silhouette.views
                          .map(
                            (selectedInputValue, currentItemIndex) =>
                              currentItemIndex * 45 + '° ' + formatPercentageValue(selectedInputValue),
                          )
                          .join('　')}
                      </p>
                      <img
                        src={referencePngPrefix + studioRevisionData.mask}
                        alt="여덟 방향의 원화와 모델 윤곽 차이"
                      />
                    </>
                  )}
                </GeneratorSectionCard>
                <AppearanceReviewPanel
                  key={JSON.stringify([studioRevisionData.project, studioRevisionData.revision])}
                  studioRevisionData={studioRevisionData}
                  saveStudioRevision={saveStudioRevision}
                  disableStudioChanges={
                    !studioRevisionData.silhouette ||
                    isStudioBusy ||
                    latestRevisionNumber !== studioRevisionData.revision
                  }
                />
              </>
            )}
            {activeWorkspaceStage === workspace.output && (
              <GeneratorSectionCard title="검수 · 내보내기" summary="로컬 후보 · 자동 등록 없음" defaultOpen>
                {studioRevisionData.quality_warnings?.length > 0 && (
                  <p role="status">{studioRevisionData.quality_warnings.join(' · ')}</p>
                )}
                {studioRevisionData.metrics ? (
                  <p>
                    최대 회전 변화　원본 {studioRevisionData.metrics.sourceMaxTurn.toFixed(1)}° → 자동{' '}
                    {studioRevisionData.metrics.auto.maxTurn.toFixed(1)}° → 수정{' '}
                    {studioRevisionData.metrics.final.maxTurn.toFixed(1)}° · 최대 도달 보정{' '}
                    {studioRevisionData.metrics.reachMaxCm.toFixed(1)}cm · 발 이동 차이{' '}
                    {studioRevisionData.metrics.footDriftMm.toFixed(2)}mm
                  </p>
                ) : (
                  <p>모션을 연결하면 회전과 발 이동을 검수할 수 있습니다.</p>
                )}
                <div className="studio-row">
                  {Object.entries(studioDownloadLabels).map(([studioFileKind, displayLabelText]) => (
                    <button
                      disabled={isStudioBusy || !studioRevisionData.files[studioFileKind]}
                      title={
                        studioRevisionData.files[studioFileKind]
                          ? undefined
                          : '이 리비전에 생성된 파일이 없습니다'
                      }
                      key={studioFileKind}
                      onClick={() => downloadRevisionFile(studioFileKind)}
                    >
                      {displayLabelText}
                    </button>
                  ))}
                </div>
                <p>
                  현재 리비전에 생성된 파일만 다운로드할 수 있습니다. 베이크 GLB에는 기존 클립과 Studio.Body,
                  Studio.Auto, Studio.Final이 함께 들어갑니다. 최종 재생에는 Studio.Final을 선택하세요.
                </p>
                <details>
                  <summary>입력 해시 · 변경 이력</summary>
                  <pre>
                    {JSON.stringify(
                      {
                        job: studioRevisionData.job,
                        files: studioRevisionData.files,
                        request: studioRevisionData.request,
                        curves: studioRevisionData.curves,
                      },
                      null,
                      2,
                    )}
                  </pre>
                </details>
              </GeneratorSectionCard>
            )}
          </>
        )}
        <details>
          <summary>오픈소스 및 참고 프로젝트</summary>
          <p>
            공동 편집 설계 참고 ·{' '}
            <a href="https://github.com/SensaraIO/codex-modeling-studio">SensaraIO Codex Modeling Studio</a>
          </p>
          <p>
            시간 보간 · <a href="https://github.com/peer2p/mesheditor">Mesh Editor</a> Apache-2.0　 /　 3D
            화면 · Three.js MIT
          </p>
        </details>
      </article>
    </main>
  );
}


const headRegions = { crown: '정수리', rear: '뒤통수', face: '얼굴 앞선', jaw: '턱선' };

function HeadSilhouette({ report }) {
  const review = report.crownReview;
  const retention = report.retention;
  const limits = retention?.baseline;
  return (
    <details open>
      <summary>두상 측면 실루엣 일치도 · {(report.iou * 100).toFixed(2)}%</summary>
      <p>전신 기준으로 고정한 두상 면적의 교집합 ÷ 합집합입니다. 목과 몸통은 제외합니다.</p>
      {limits && (
        <div>
          <strong>두상 유지 검수 {retention.passed ? '통과' : '보류'} · 기준 {limits.reviewId}</strong>
          <p>일치도 {(limits.minimumIoU * 100).toFixed(3)}% 이상 · 네 구간 최대 거리 유지 또는 감소
            {!retention.checks.iou && ' · 일치도 미달'}</p>
          <div className="studio-row">
            {Object.entries(headRegions).map(([key, label]) => (
              <span key={key}>{label} ≤ {limits.maxDistanceMm[key].toFixed(3)} mm
                {!retention.checks[key] && ' · 재검토'}</span>
            ))}
          </div>
          <small>표시값은 반올림하며 판정에는 원래 측정값을 사용합니다.</small>
        </div>
      )}
      {review && (
        <div>
          <strong>정수리·뒤통수 검수 {review.passed ? '통과' : '보류'} · 기준 {review.baseline}</strong>
          <p>두상 IoU 상승 · 정수리와 뒤통수는 각각 원화 1px 이내 · 네 구간 최대 오차 유지 또는 감소</p>
          <p>기준 일치도 {(review.previousIoU * 100).toFixed(2)}% · {review.checks.iou ? '상승' : '상승 없음'}</p>
        </div>
      )}
      <p>외곽선 최대 거리{review && ' (기준 → 현재)'}</p>
      <div className="studio-row">
        {Object.entries(headRegions).map(([key, label]) => {
          const distance = report.maxDistanceMm[key];
          const prior = review?.previousMaxDistanceMm[key];
          return <span key={key}>
            {label} {prior != null && prior.toFixed(2) + ' → '}
            {distance == null ? '미측정' : distance.toFixed(2) + ' mm'}
            {review && !review.checks[key] && ' · 재검토'}
          </span>;
        })}
      </div>
      <img src={referencePngPrefix + report.differencePng} alt="측면에서 본 원화와 두상 메시의 실루엣 차이" />
      <p>회색은 겹침, 빨강은 모델 돌출({report.excessPixels}px), 파랑은 부족({report.missingPixels}px)입니다.</p>
      <small>측면 가이드의 위치·배율을 바꿔도 이 점수는 유지됩니다.</small>
    </details>
  );
}


function JawBoundary({ report, sheet, rig }) {
  const { samples, measured, paired, limits } = report;
  const distance = value => value == null ? '미측정' : value.toFixed(2) + ' mm';
  return (
    <details open>
      <summary>턱각에서 턱밑까지 · 내부 경계 추정 {report.passed ? '잠정 통과' : '검토 필요'}</summary>
      {rig && (
        <div>
          <strong>하악 리그 {rig.passed ? '통과' : '보류'} · 표면 기준점 {rig.anchorCount}개</strong>
          <p>중립 바인딩 오차 {rig.restErrorMm.toFixed(5)} mm · 각 본의 영향 정점 수</p>
          <div className="studio-row">
            {Object.entries(rig.weightedVertices).map(([name, count]) => <span key={name}>{name} {count}</span>)}
          </div>
          <p>회전별 최대 이동 거리와 뒤집힌 면 수</p>
          <div className="studio-row">
            {rig.steps.map(step => <span key={step.degrees}>
              {step.degrees}° · {step.maxMotionMm.toFixed(2)} mm · {step.reversedFaces}개
            </span>)}
          </div>
        </div>
      )}
      <p>청록은 원화 음영선, 자홍은 모델 깊이에서 추정한 선입니다. 노란 원은 경계를 찾지 못한 곳입니다.</p>
      <svg viewBox="0 0 160 156" width="100%" style={{ maxWidth: 480 }} role="img" aria-label="측면 원화와 턱선 추정 결과">
        <image href={referencePngPrefix + sheet} width="2172" height="724" x="-1020" y="-390" />
        <g transform="translate(-150 -330)">
          <polyline fill="none" stroke="#006d68" strokeWidth="1.2"
            points={samples.map(point => [point.u, point.referenceV].join(',')).join(' ')} />
          {samples.map(({ u, referenceV, modelV }, index) => {
            const prior = samples[index - 1];
            if (modelV == null) return <circle key={u} cx={u} cy={referenceV} r="2" fill="#ffda35" stroke="#522d10" strokeWidth=".5" />;
            return <g key={u} fill="#b50053" stroke="#b50053">
              {prior?.modelV != null && <line x1={prior.u} y1={prior.modelV} x2={u} y2={modelV} />}
              <circle cx={u} cy={modelV} r=".7" />
            </g>;
          })}
        </g>
      </svg>
      <p>측정 {measured}/{samples.length} · 평균 높이 차이 {distance(report.maeMm)} · 최대 {distance(report.maxMm)}</p>
      <p>좌우 쌍 {paired}/{samples.length} · 최대 높이 차이 {distance(report.asymmetryMm)}</p>
      <small>잠정 기준은 전 구간 연속 측정, 평균 {limits.maeMm} mm · 최대 {limits.maxMm} mm · 좌우 {limits.asymmetryMm} mm 이내입니다. 뼈 위치는 측정하지 않습니다.</small>
    </details>
  );
}

function NapeReview({ report }) {
  if (report.unavailable) return <p>후두부·목 측정 불가 · {report.unavailable}</p>;
  const rows = [
    ['후두부 하단 외곽 폭', report.rearOutline],
    ['후면 내부 경계 간격', report.innerBoundary],
    ['측면 뒷목 돌출량', report.nape],
    ['목 앞뒤 두께', report.thickness],
  ];
  const { reference, model } = report.minimum;
  return <details open>
    <summary>후두부·목 접합부 검수</summary>
    <p>전신 배율 기준 mm · 원화 가이드에서 ‘후면 두상’을 선택하세요.</p>
    <table>
      <thead><tr><th>항목 / 원화 행</th><th>원화</th><th>모델</th><th>평균 절대차</th><th>최대차 / 행</th></tr></thead>
      <tbody>
        {rows.map(([label, data]) => <tr key={label}>
          <th>{label} {data?.rows.join('–')}</th>
          {data ? <>
            <td>{data.referenceMm.toFixed(2)}</td><td>{data.modelMm.toFixed(2)}</td>
            <td>{data.maeMm.toFixed(2)}</td><td>{data.maxMm.toFixed(2)} / {data.peakRow}</td>
          </> : <td colSpan={4}>깊이 경계 확인 불가</td>}
        </tr>)}
        <tr><th>목 최소 폭 / 높이</th>{[reference, model].map((point, index) =>
          <td key={index}>{point.widthMm.toFixed(2)} / {point.heightMm.toFixed(2)}</td>)}
          <td colSpan={2}>445–514행 중 첫 최소점</td></tr>
      </tbody>
    </table>
    <details><summary>높이별 후면 폭 수축률 · 음수는 확장</summary>
      <table><thead><tr><th>원화 행</th><th>원화</th><th>모델</th><th>차이</th></tr></thead>
        <tbody>{report.contraction.map(band => <tr key={band.rows[0]}>
          <td>{band.rows.join('–')}</td><td>{band.referencePct.toFixed(2)}%</td>
          <td>{band.modelPct.toFixed(2)}%</td><td>{(band.modelPct - band.referencePct).toFixed(2)}%p</td>
        </tr>)}</tbody></table>
    </details>
    <small>내부 선은 깊이 변화와 비교한 추정치입니다. 목 두께는 턱 아래 노출 구간만 측정합니다. 가이드 조절은 수치에 영향을 주지 않습니다.</small>
  </details>;
}

function SheetAudit({ review }) {
  const status = review.sheetRegistration;
  const marks = status?.landmarks;
  if (!status?.verified) return <p role="alert">보정 시트 검수 보류 · {status?.reason ?? '검증 기록 없음'}</p>;
  return <details>
    <summary>보정 캐시 {Object.keys(status.hashes).length}장 확인 · 정후면 두상 IoU {(status.headIoU * 100).toFixed(2)}% · 전신 {(status.bodyIoU * 100).toFixed(2)}%</summary>
    {marks && <section>
      <strong>{status.cache} · 귀와 턱 옆선 {marks.passed ? '기준 충족' : '재검토'}</strong>
      <p>정면과 반전한 후면의 차이 · 왼쪽 보정 전 / 오른쪽 보정 후 · 주황은 정면에만, 파랑은 후면에만 있는 영역</p>
      {status.differencePreview && <img style={{width:'100%', maxWidth:880}} src={referencePngPrefix + status.differencePreview} alt="두상 정후면 국소 보정 전후 차이" />}
      {status.bodyPreview && <details><summary>전신 보정 전후 차이 · 최대 이동 {status.localBody.maxShiftPx.toFixed(2)}px</summary>
        <img style={{width:"100%", maxWidth:896}} src={referencePngPrefix + status.bodyPreview} alt="전신 정후면 국소 보정 전후 차이" />
      </details>}
      <p>귀 8개 기준점 평균 절대차 {marks.beforeMaePx.toFixed(2)} → {marks.afterMaePx.toFixed(2)}px · 각 {marks.limitPx}px 이내</p>
      <p>턱 옆선 독립 검증 {marks.jawSamples}점 · 평균 절대차 {marks.jawBeforeMaePx.toFixed(2)} → {marks.jawMaePx.toFixed(2)}px · 최대 {marks.jawMaxPx}px / 허용 {marks.jawLimitPx}px</p>
      <table>
        <thead><tr><th>기준점 (px)</th><th>정면</th><th>후면 보정 전</th><th>보정 후</th><th>절대차</th></tr></thead>
        <tbody>{marks.rows.map(row => <tr key={row.label}>
          <th>{row.label}{!row.control && ' · 참고'}</th>
          <td>{row.target}</td><td>{row.before}</td><td>{row.after}</td><td>{row.errorPx}</td>
        </tr>)}</tbody>
      </table>
      <small>X는 각 바깥 모서리에서 안쪽으로 잰 거리입니다. 턱끝은 후면에서 가려져 제외합니다.</small>
    </section>}
    <p>원본·변환·이미지 해시 일치. 후면을 반전해 정면과 비교한 수치입니다. 사선은 높이만 정렬했습니다.</p>
    <div style={{display:'grid',gridTemplateColumns:'repeat(2,minmax(0,1fr))'}}>
      {Object.entries(guideViews).map(([key, view]) => <figure key={key} style={{margin:4}}>
        <img alt={view.label} style={{width:'100%',height:180,objectFit:'contain'}}
          src={referencePngPrefix + review.registeredSheets[key]} />
        <figcaption>{view.label} · {status.hashes[key].slice(0, 10)}</figcaption>
      </figure>)}
    </div>
  </details>;
}

function GuideAngles({ report }) {
  if (report.unavailable) return <p>사선 탐색 보류 · {report.unavailable}</p>;
  const percent = value => (100 * value).toFixed(2) + '%';
  return <details open>
    <summary>전·후·측면 실루엣과 사선 자동 탐색</summary>
    <table>
      <thead><tr><th>기준 방향</th><th>실루엣 IoU</th><th>방향별 기준 {percent(report.threshold)}</th></tr></thead>
      <tbody>{Object.entries(report.fixed).map(([key, score]) =>
        <tr key={key}><th>{guideViews[key].label}</th><td>{percent(score)}</td>
          <td>{score >= report.threshold ? '충족' : '미달'}</td></tr>)}</tbody>
    </table>
    <table>
      <thead><tr><th>사선</th><th>최고점</th><th>IoU</th><th>근접 범위</th><th>상태</th></tr></thead>
      <tbody>{Object.entries(report.estimates).map(([key, fit]) =>
        <tr key={key}><th>{guideViews[key].label}</th><td>{fit.angle}°</td><td>{percent(fit.iou)}</td>
          <td>{fit.nearDegrees.join('–')}°</td><td>{fit.provisional ? '기준 미달 · 잠정' : '추정'}{fit.uncertain && ' · 불확실'}</td></tr>)}</tbody>
    </table>
    <small>얼굴은 두상 상단 440행을 비교합니다. 근접 범위는 최고점과 {(report.nearIoU * 100).toFixed(1)}%p 이내인 탐색값입니다.
      원화 가이드에서 사선을 선택하면 해당 각도와 좌우 위치를 적용합니다.</small>
  </details>;
}

const symmetryRegions = {head:'두상', nape:'뒷목', torso:'몸통', arms:'팔·손', legs:'다리·발'};

function SymmetryAudit({ report, registration }) {
  if (report.unavailable) return <p>대칭 검수 보류 · {report.unavailable}</p>;
  return <details open>
    <summary>좌우 대칭 · {report.passed ? '모델 기준 충족' : '모델 재검토'}</summary>
    {registration?.centers ? <table>
      <thead><tr><th>원화</th><th>중심축 X</th><th>최대 편차</th><th>불일치 픽셀</th></tr></thead>
      <tbody>{Object.entries(registration.centers).map(([key, value]) =>
        <tr key={key}><th>{guideViews[key].label}</th><td>{value.axisPx}px</td>
          <td>{value.maxPx}px</td><td>{value.mismatchPixels}</td></tr>)}</tbody>
    </table> : <p>원화 중심축 검증 기록 없음</p>}
    <table>
      <thead><tr><th>반사 표면 거리</th><th>표본 수</th><th>평균 mm</th><th>최대 mm</th></tr></thead>
      <tbody>{Object.entries(report.regions).map(([key, value]) =>
        <tr key={key}><th>{symmetryRegions[key]}</th><td>{value.samples}</td>
          <td>{value.meanMm.toFixed(3)}</td><td>{value.maxMm.toFixed(3)}</td></tr>)}</tbody>
    </table>
    <p>본 {report.bones}개 · 최대 편차 {report.maxBoneMm.toFixed(4)}mm · 대응 정점 누락 {report.unmatched}개</p>
    <p>중심선 모서리 {report.seamEdges}개 · 연결 오류 {report.seamErrors}개 · 가중치 최대 차이 {report.weightError == null ? '대응 불가' : report.weightError.toFixed(6)}</p>
    {report.normalDegrees != null && <p>반사 삼각형 {report.facesMirrored ? "일치" : "불일치"} · 최대 법선 편차 {report.normalDegrees.toFixed(5)}°</p>}
    <small>중립 자세에서 X=0으로 반사한 정점과 가장 가까운 메시 표면을 비교합니다. 무기와 소켓은 제외합니다.</small>
  </details>;
}

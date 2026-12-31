import React, { useState } from 'react';
import { Euler, Quaternion } from 'three';
import { evaluateEasing } from '../../../vendor/mesheditor/EasingFunctions.ts';
import {
  studioEditOperations as edits,
  studioShapeNames as shapes,
  studioCommandNames as commands,
} from './studioClient.mjs';
const editOperationLabels = {
  sculpt: '국소 조형',
  mirror: '반쪽 대칭 복사',
  weight: '웨이트 칠하기',
  reduce: '삼각형 줄이기',
  material: '재질 색상',
  primitive: '메시 추가',
  pose: '본 · 파지점 이동',
  bone: '본 추가',
  bind: '자동 리깅',
  equip: '롱소드 장착',
};
const curveTimingNames = {
  linear: '선형',
  easeIn: '가속',
  easeOut: '감속',
  easeInOut: '가속 후 감속',
};
const inputAxisLabels = ['X', 'Y', 'Z'];
const zeroPositionValues = [0, 0, 0];
export function CoordinateInput({
  title: inputTitleText,
  values: inputCoordinateValues,
  onChange: updateCoordinateValues,
  step: inputStepSize = 0.01,
}) {
  return (
    <div className="studio-coordinates">
      <span>{inputTitleText}</span>
      {inputCoordinateValues.map((selectedInputValue, currentItemIndex) => (
        <label key={currentItemIndex}>
          {inputAxisLabels[currentItemIndex]}
          <input
            type="number"
            aria-label={inputTitleText + ' ' + inputAxisLabels[currentItemIndex]}
            step={inputStepSize}
            value={selectedInputValue}
            onChange={(pointerInputEvent) =>
              updateCoordinateValues(
                inputCoordinateValues.map((currentListItem, currentItemIndex) =>
                  currentItemIndex === currentItemIndex ? pointerInputEvent.target.value : currentListItem,
                ),
              )
            }
          />
        </label>
      ))}
    </div>
  );
}
function numericCoordinateValues(inputCoordinateValues) {
  if (
    inputCoordinateValues.some(
      (currentNumericValue) => currentNumericValue === '' || !Number.isFinite(Number(currentNumericValue)),
    )
  )
    throw new Error('모든 좌표를 입력하세요.');
  return inputCoordinateValues.map(Number);
}
export function ModelEditPanel({
  structure: modelStructureData,
  rigMode,
  selectedRigNode,
  setSelectedRigNode,
  inspectPoint = false,
  selection: meshSelectionData,
  onSelection: updateMeshSelection,
  save: saveStudioRevision,
}) {
  const [selectedEditOperation, setSelectedEditOperation] = useState(rigMode ? edits.pose : edits.sculpt);
  const [mirrorSourceSign, setMirrorSourceSign] = useState(1);
  const selectedMeshPart = modelStructureData.parts[meshSelectionData.part];
  const isMirrorProtected = selectedMeshPart?.hairProtected ?? /hair|머리카락|앞머리|뒷머리/i.test(selectedMeshPart?.name);
  const selectedNodeIndex = selectedRigNode ?? 0;
  const [primitiveShapeName, selectPrimitiveShape] = useState(shapes.sphere);
  const [newNodeName, setNewNodeName] = useState('Part-' + modelStructureData.nodes.length);
  const [brushRadiusMetres, setBrushRadiusMetres] = useState(0.08);
  const [brushStrengthValue, setBrushStrengthValue] = useState(0.35);
  const [brushOffsetValues, setBrushOffsetValues] = useState([0.005, 0, 0]);
  const [primitiveSizeValues, setPrimitiveSizeValues] = useState([0.1, 0.1, 0.1]);
  const [surfaceColorValues, setSurfaceColorValues] = useState([0.35, 0.5, 0.7]);
  const [reductionCellSize, setReductionCellSize] = useState(0.004);
  const [localPositionInput, setLocalPositionInput] = useState(null);
  const [nodeEulerValues, setNodeEulerValues] = useState(null);
  React.useEffect(() => {
    setLocalPositionInput(null);
    setNodeEulerValues(null);
  }, [selectedNodeIndex]);
  const selectedNodeRecord = modelStructureData.nodes[selectedNodeIndex];
  const nodeEulerAngles = new Euler()
    .setFromQuaternion(new Quaternion(...selectedNodeRecord.rotation))
    .toArray()
    .slice(0, 3)
    .map((currentNumericValue) => +((currentNumericValue * 180) / Math.PI).toFixed(4));
  const isSurfaceEdit = [edits.mirror, edits.sculpt, edits.weight, edits.reduce, edits.material].includes(
    selectedEditOperation,
  );
  const isBrushEdit = [edits.sculpt, edits.weight].includes(selectedEditOperation);
  function buildModelEdit() {
    const modelEditRequest = {
      operation: selectedEditOperation,
    };
    if (isSurfaceEdit) modelEditRequest.part = meshSelectionData.part;
    if (selectedEditOperation === edits.mirror) modelEditRequest.sourceSign = mirrorSourceSign;
    if (isBrushEdit)
      Object.assign(modelEditRequest, {
        center: numericCoordinateValues(meshSelectionData.center),
        radius: +brushRadiusMetres,
      });
    if (selectedEditOperation === edits.weight)
      Object.assign(modelEditRequest, {
        bone: selectedNodeRecord.name,
        strength: +brushStrengthValue,
      });
    if (selectedEditOperation === edits.sculpt)
      modelEditRequest.delta = numericCoordinateValues(brushOffsetValues);
    if (selectedEditOperation === edits.reduce) modelEditRequest.cell = +reductionCellSize;
    if ([edits.material, edits.primitive].includes(selectedEditOperation))
      modelEditRequest.color = [...numericCoordinateValues(surfaceColorValues), 1];
    if (selectedEditOperation === edits.primitive)
      Object.assign(modelEditRequest, {
        name: newNodeName,
        shape: primitiveShapeName,
        size: numericCoordinateValues(primitiveSizeValues),
        position: numericCoordinateValues(localPositionInput ?? zeroPositionValues),
      });
    if (selectedEditOperation === edits.bone)
      Object.assign(modelEditRequest, {
        name: newNodeName,
        parent: selectedNodeRecord.name,
        position: numericCoordinateValues(localPositionInput ?? zeroPositionValues),
      });
    if (selectedEditOperation === edits.pose)
      Object.assign(modelEditRequest, {
        node: selectedNodeRecord.name,
        position: numericCoordinateValues(localPositionInput ?? selectedNodeRecord.position),
        degrees: numericCoordinateValues(nodeEulerValues ?? nodeEulerAngles),
      });
    return {
      edit: modelEditRequest,
    };
  }
  return (
    <section className="studio-edit">
      <h3>메시 · 골격 · 장비</h3>
      <label>
        도구
        <select
          value={selectedEditOperation}
          onChange={(inputChangeEvent) => {
            setSelectedEditOperation(inputChangeEvent.target.value);
            setLocalPositionInput(null);
            setNodeEulerValues(null);
          }}
        >
          {Object.entries(editOperationLabels).map(([currentEntryKey, displayLabelText]) => (
            <option key={currentEntryKey} value={currentEntryKey}>
              {displayLabelText}
            </option>
          ))}
        </select>
      </label>
      {isSurfaceEdit && (
        <label>
          메시
          <select
            value={meshSelectionData.part}
            onChange={(inputChangeEvent) =>
              updateMeshSelection({
                part: +inputChangeEvent.target.value,
                center: modelStructureData.parts[+inputChangeEvent.target.value].center,
              })
            }
          >
            {modelStructureData.parts.map((meshPartIndex, currentItemIndex) => (
              <option key={currentItemIndex} value={currentItemIndex}>
                {meshPartIndex.name} · {meshPartIndex.triangles}면
              </option>
            ))}
          </select>
        </label>
      )}
      {[edits.bone, edits.weight, edits.pose].includes(selectedEditOperation) && (
        <label>
          {selectedEditOperation === edits.bone ? '부모 노드' : '노드'}
          <select
            value={selectedNodeIndex}
            onChange={(inputChangeEvent) => {
              setSelectedRigNode(+inputChangeEvent.target.value);
              setLocalPositionInput(null);
              setNodeEulerValues(null);
            }}
          >
            {modelStructureData.nodes.map((rigNodeRecord, currentItemIndex) => (
              <option key={currentItemIndex} value={currentItemIndex}>
                {rigNodeRecord.name || currentItemIndex}
              </option>
            ))}
          </select>
        </label>
      )}
      {selectedEditOperation === edits.mirror && (
        <>
          <label>
            남길 쪽
            <select value={mirrorSourceSign} onChange={(inputChangeEvent) => setMirrorSourceSign(+inputChangeEvent.target.value)}>
              <option value={1}>+X → −X</option>
              <option value={-1}>−X → +X</option>
            </select>
          </label>
          <p>{isMirrorProtected ? '머리카락은 대칭 복사에서 제외합니다.' : '정자세 메시의 로컬 X=0에서 잘라 반대쪽 면과 웨이트를 교체합니다. 본 위치는 유지합니다.'}</p>
        </>
      )}
      {isBrushEdit && (
        <>
          <p>{inspectPoint
            ? '확대 검수 중입니다. 정점을 선택하려면 더블클릭 확대를 끄세요.'
            : '모델에서 더블클릭해 원본 정점을 선택합니다.'}</p>
          <CoordinateInput
            title="중심 m"
            values={meshSelectionData.center}
            onChange={(brushCenterPoint) =>
              updateMeshSelection({
                ...meshSelectionData,
                center: brushCenterPoint,
              })
            }
          />
          <label>
            반경 m
            <input
              type="number"
              value={brushRadiusMetres}
              step=".005"
              onChange={(inputChangeEvent) => setBrushRadiusMetres(inputChangeEvent.target.value)}
            />
          </label>
          {selectedEditOperation === edits.sculpt ? (
            <CoordinateInput
              title="이동 m"
              step={0.001}
              values={brushOffsetValues}
              onChange={setBrushOffsetValues}
            />
          ) : (
            <label>
              강도
              <input
                type="number"
                step=".05"
                value={brushStrengthValue}
                onChange={(inputChangeEvent) => setBrushStrengthValue(inputChangeEvent.target.value)}
              />
            </label>
          )}
        </>
      )}
      {[edits.primitive, edits.bone].includes(selectedEditOperation) && (
        <label>
          이름
          <input
            value={newNodeName}
            onChange={(inputChangeEvent) => setNewNodeName(inputChangeEvent.target.value)}
          />
        </label>
      )}
      {selectedEditOperation === edits.primitive && (
        <>
          <label>
            모양
            <select
              value={primitiveShapeName}
              onChange={(inputChangeEvent) => selectPrimitiveShape(inputChangeEvent.target.value)}
            >
              <option value={shapes.sphere}>구체</option>
              <option value={shapes.box}>상자</option>
            </select>
          </label>
          <CoordinateInput title="크기 m" values={primitiveSizeValues} onChange={setPrimitiveSizeValues} />
        </>
      )}
      {[edits.primitive, edits.material].includes(selectedEditOperation) && (
        <CoordinateInput title="RGB" values={surfaceColorValues} onChange={setSurfaceColorValues} />
      )}
      {[edits.primitive, edits.bone, edits.pose].includes(selectedEditOperation) && (
        <CoordinateInput
          title="위치 m"
          values={
            localPositionInput ??
            (selectedEditOperation === edits.pose ? selectedNodeRecord.position : zeroPositionValues)
          }
          onChange={setLocalPositionInput}
        />
      )}
      {selectedEditOperation === edits.pose && (
        <CoordinateInput
          title="회전 °"
          step={1}
          values={nodeEulerValues ?? nodeEulerAngles}
          onChange={setNodeEulerValues}
        />
      )}
      {selectedEditOperation === edits.reduce && (
        <label>
          병합 간격 m
          <input
            step=".001"
            type="number"
            value={reductionCellSize}
            onChange={(inputChangeEvent) => setReductionCellSize(inputChangeEvent.target.value)}
          />
        </label>
      )}
      {selectedEditOperation === edits.bind && (
        <p>기본 신장 1.6m의 22관절과 정점당 최대 네 개의 본을 사용합니다.</p>
      )}
      {selectedEditOperation === edits.equip && (
        <p>양손 파지 중심과 검끝, 가드가 포함된 롱소드를 추가합니다.</p>
      )}
      <button disabled={selectedEditOperation === edits.mirror && isMirrorProtected} onClick={() => saveStudioRevision(commands.model, buildModelEdit)}>편집본 저장</button>
    </section>
  );
}
export function WeaponCurvePanel({
  asset: studioRevisionData,
  frame: currentFrameNumber,
  save: saveStudioRevision,
}) {
  const [manualFrameInterval, setManualFrameInterval] = useState(null);
  const intervalStartFrame = manualFrameInterval?.start ?? Math.max(1, currentFrameNumber - 8);
  const intervalEndFrame =
    manualFrameInterval?.end ?? Math.min(studioRevisionData.metrics.frames, currentFrameNumber + 8);
  const [smoothingWidthFrames, setSmoothingWidthFrames] = useState(2);
  const [weaponRollDegrees, setWeaponRollDegrees] = useState(0);
  const [keyPositionOffset, setKeyPositionOffset] = useState(zeroPositionValues);
  const [keyRotationDelta, setKeyRotationDelta] = useState(zeroPositionValues);
  const [curveTimingMode, setCurveTimingMode] = useState(Object.keys(curveTimingNames)[0]);
  const [enableReachFit, setEnableReachFit] = useState(studioRevisionData.fit);
  const [contactOptionsData, setContactOptionsData] = useState({
    feet: false,
    fingers: false,
    radius: 0.018,
    ...studioRevisionData.contacts,
  });
  const [shouldLockKey, setShouldLockKey] = useState(false);
  function buildCurveEdit() {
    const weaponCurveEdit = {
      start: +intervalStartFrame,
      end: +intervalEndFrame,
      smooth: +smoothingWidthFrames,
      keys: [],
    };
    if (shouldLockKey) {
      if (!(weaponCurveEdit.start < currentFrameNumber && currentFrameNumber < weaponCurveEdit.end))
        throw new Error('현재 프레임을 구간 안에 두세요.');
      const keyPositionDelta = numericCoordinateValues(keyPositionOffset),
        nodeEulerValues = numericCoordinateValues(keyRotationDelta);
      const rotationKeyChange = new Quaternion().setFromEuler(
        new Euler(...nodeEulerValues.map((angleDegreesValue) => (angleDegreesValue * Math.PI) / 180)),
      );
      const selectedWeaponTrack = studioRevisionData.tracks.final;
      // 두 끝과 현재 키를 보존하면서 시간 보간을 전체 프레임에 적용한다.
      for (const [segmentStartFrame, segmentEndFrame] of [
        [weaponCurveEdit.start, currentFrameNumber],
        [currentFrameNumber, weaponCurveEdit.end],
      ]) {
        const readKeyPose = (currentItemIndex) => ({
          center: selectedWeaponTrack.center[currentItemIndex - 1].map(
            (axisCoordinateValue, coordinateAxisIndex) =>
              axisCoordinateValue +
              (currentItemIndex === currentFrameNumber ? keyPositionDelta[coordinateAxisIndex] : 0),
          ),
          rotation: new Quaternion(...selectedWeaponTrack.rotation[currentItemIndex - 1]).premultiply(
            currentItemIndex === currentFrameNumber ? rotationKeyChange : new Quaternion(),
          ),
        });
        const startKeyPose = readKeyPose(segmentStartFrame),
          endKeyPose = readKeyPose(segmentEndFrame);
        for (
          let currentItemIndex = segmentStartFrame;
          currentItemIndex <= segmentEndFrame;
          currentItemIndex++
        ) {
          if (currentItemIndex === currentFrameNumber && segmentStartFrame === currentFrameNumber) continue;
          const interpolationTimeValue = evaluateEasing(
            curveTimingMode,
            (currentItemIndex - segmentStartFrame) / (segmentEndFrame - segmentStartFrame),
          );
          weaponCurveEdit.keys.push({
            frame: currentItemIndex,
            center: startKeyPose.center.map(
              (axisCoordinateValue, currentItemIndex) =>
                axisCoordinateValue +
                (endKeyPose.center[currentItemIndex] - axisCoordinateValue) * interpolationTimeValue,
            ),
            rotation: startKeyPose.rotation
              .clone()
              .slerp(endKeyPose.rotation, interpolationTimeValue)
              .toArray(),
            roll:
              +weaponRollDegrees *
              (segmentStartFrame === currentFrameNumber
                ? 1 - interpolationTimeValue
                : interpolationTimeValue),
          });
        }
      }
      weaponCurveEdit.smooth = 0;
    }
    return {
      curve: weaponCurveEdit,
      fit: enableReachFit,
    };
  }
  return (
    <section className="studio-edit">
      <h3>무기 궤적 편집</h3>
      <div className="studio-row">
        <label>
          시작
          <input
            type="number"
            value={intervalStartFrame}
            onChange={(inputChangeEvent) =>
              setManualFrameInterval({ start: inputChangeEvent.target.value, end: intervalEndFrame })
            }
          />
        </label>
        <label>
          끝
          <input
            type="number"
            value={intervalEndFrame}
            onChange={(inputChangeEvent) =>
              setManualFrameInterval({ start: intervalStartFrame, end: inputChangeEvent.target.value })
            }
          />
        </label>
      </div>
      <button
        disabled={!manualFrameInterval}
        title="시작이나 끝을 입력하면 구간이 고정됩니다."
        onClick={() => {
          setManualFrameInterval(null);
        }}
      >
        {manualFrameInterval ? '현재 프레임 앞뒤 8F로 복귀' : '현재 프레임 앞뒤 8F 자동 선택 중'}
      </button>
      <label>
        <input
          type="checkbox"
          checked={shouldLockKey}
          onChange={(inputChangeEvent) => setShouldLockKey(inputChangeEvent.target.checked)}
        />{' '}
        현재 {currentFrameNumber}
        F를 수정 키로 사용
      </label>
      {shouldLockKey ? (
        <>
          <CoordinateInput title="이동 m" values={keyPositionOffset} onChange={setKeyPositionOffset} />
          <CoordinateInput title="회전 °" step={1} values={keyRotationDelta} onChange={setKeyRotationDelta} />
          <label>
            검 축 비틀기 °
            <input
              type="number"
              value={weaponRollDegrees}
              onChange={(inputChangeEvent) => setWeaponRollDegrees(inputChangeEvent.target.value)}
            />
          </label>
          <label>
            시간 보간
            <select
              value={curveTimingMode}
              onChange={(inputChangeEvent) => setCurveTimingMode(inputChangeEvent.target.value)}
            >
              {Object.entries(curveTimingNames).map(([selectedInputValue, inputTitleText]) => (
                <option key={selectedInputValue} value={selectedInputValue}>
                  {inputTitleText}
                </option>
              ))}
            </select>
          </label>
        </>
      ) : (
        <label>
          평활 폭 · 프레임
          <input
            type="number"
            min="0.1"
            max="20"
            step=".5"
            value={smoothingWidthFrames}
            onChange={(inputChangeEvent) => setSmoothingWidthFrames(inputChangeEvent.target.value)}
          />
        </label>
      )}
      <label>
        <input
          type="checkbox"
          checked={enableReachFit}
          onChange={(inputChangeEvent) => setEnableReachFit(inputChangeEvent.target.checked)}
        />{' '}
        양팔 도달 범위로 검 이동
      </label>
      <details>
        <summary>파지 · 접지 IK</summary>
        <label>
          <input
            type="checkbox"
            checked={contactOptionsData.fingers}
            onChange={(inputChangeEvent) =>
              setContactOptionsData({ ...contactOptionsData, fingers: inputChangeEvent.target.checked })
            }
          />
          손가락 파지
        </label>
        <label>
          손잡이 반경 mm
          <input
            type="number"
            min={5}
            max={50}
            value={Math.round(contactOptionsData.radius * 1000)}
            onChange={(inputChangeEvent) =>
              setContactOptionsData({
                ...contactOptionsData,
                radius: Number(inputChangeEvent.target.value) / 1000,
              })
            }
          />
        </label>
        <label>
          <input
            type="checkbox"
            checked={contactOptionsData.feet}
            onChange={(inputChangeEvent) =>
              setContactOptionsData({ ...contactOptionsData, feet: inputChangeEvent.target.checked })
            }
          />
          발 접지
        </label>
        <p>수정 클립만 보정합니다. 손가락에는 3절 본이 필요합니다.</p>
        <button onClick={() => saveStudioRevision(commands.curve, () => ({ contacts: contactOptionsData }))}>
          IK 설정 적용 · 베이크
        </button>
        {studioRevisionData.metrics.fingerChains && (
          <p>손가락 {studioRevisionData.metrics.fingerChains}개 적용</p>
        )}
      </details>
      <p>원본과 자동 궤적을 보존하고 수정한 검에 양팔 IK를 적용합니다.</p>
      <button onClick={() => saveStudioRevision(commands.curve, buildCurveEdit)}>구간 적용 · 베이크</button>
      <button
        onClick={() =>
          saveStudioRevision(commands.curve, () => ({
            clear: true,
            fit: enableReachFit,
          }))
        }
      >
        자동 궤적으로 새 리비전
      </button>
    </section>
  );
}

import { generationStatus } from './generationIds.mjs';
import { handoffState } from './gpuHandoffIds.mjs';
import { managementCommandIds } from './managementIds.mjs';
import React, { useEffect, useId, useRef, useState } from 'react';
import { managementCommand } from './managementCommand.js';
import { executeGpuHandoffCommand } from './readGpuHandoffStatus.mjs';
import {
  handoffUncertaintyKey,
  handoffSessionStorage,
  readHandoffUncertainty,
  markHandoffUncertainty,
  clearHandoffUncertainty,
} from './handoffUncertainty.mjs';
import JobIdentifier from './JobIdentifier.jsx';
import { requestErrorMessage } from './requestError.mjs';

const handoffStateLabels = {
  [handoffState.approved]: '승인됨',
  [handoffState.waitingRelease]: '헤르메스 작업 종료 및 모델 해제 대기',
  [handoffState.submitting]: '생성 접수 확인 중',
  [handoffState.running]: '생성 작업 진행 중',
  [handoffState.reloadQueued]: 'Qwen 3.8 재적재 대기',
  [handoffState.reloading]: 'Qwen 3.8 재적재 중',
  [handoffState.cancelWaitingRelease]: '중지 후 모델 해제 확인 중',
  [handoffState.cancelReloadQueued]: '중지 후 Qwen 3.8 재적재 대기',
  [handoffState.cancelReloading]: '중지 후 Qwen 3.8 재적재 중',
  [handoffState.rejectedReloadQueued]: '요청 검증 실패 · Qwen 3.8 재적재 대기',
  [handoffState.rejectedReloading]: '요청 검증 실패 · Qwen 3.8 재적재 중',
  [handoffState.rejected]: '요청 검증 실패 · Qwen 3.8 재적재 완료',
  [handoffState.ready]: 'Qwen 3.8 재적재 완료',
  [handoffState.cancelled]: '취소 완료',
  [handoffState.withdrawn]: '미접수 요청 철회 완료',
  [handoffState.needsAttention]: '확인 필요',
  [handoffState.notFound]: '접수 여부 확인 필요',
  [handoffState.checking]: '접수 확인 중',
};
const targetLabels = {
  [generationStatus.completed]: '완료',
  [generationStatus.failed]: '실패',
  [generationStatus.cancelled]: '취소됨',
};
// 게이트웨이는 복구 사유를 별도 코드 없이 이 문구로 전달한다.
const handoffRecoveryReasons = Object.freeze({
  release: '헤르메스 종료와 GPU 예약 해제를 확인할 수 없습니다.',
  cancelRelease: '취소 후 헤르메스 종료와 GPU 예약 해제를 확인할 수 없습니다.',
  submission: '대상 접수 결과를 확인할 수 없습니다. 자동 재접수하지 않습니다.',
  reload: '3.8 재적재 또는 GPU 예약을 확인할 수 없습니다.',
});
const cancellableHandoffStates = new Set([handoffState.approved, handoffState.waitingRelease, handoffState.running]);
const closableHandoffStates = new Set([handoffState.ready, handoffState.cancelled, handoffState.rejected, handoffState.withdrawn]);

export default function GpuHandoffStatus(props) {
  return <GpuHandoffScope key={handoffUncertaintyKey(props.session, props.id, props.service)} {...props} />;
}

function GpuHandoffScope({ session, id, service, status, onUpdate, onClose, children }) {
  const busyId = useId();
  const uncertaintyKey = handoffUncertaintyKey(session, id, service);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  const [uncertain, setUncertain] = useState(
    () => readHandoffUncertainty(handoffSessionStorage(), uncertaintyKey).uncertain,
  );
  const [storageAvailable, setStorageAvailable] = useState(
    () => readHandoffUncertainty(handoffSessionStorage(), uncertaintyKey).available,
  );
  const [confirmReload, setConfirmReload] = useState(false);
  const statusRequest = useRef(null),
    actionPending = useRef(false),
    reloadTriggerRef = useRef(null),
    reloadConfirmRef = useRef(null),
    statusButtonRef = useRef(null);
  const scope = JSON.stringify([session, id, service]),
    currentScope = useRef(scope);
  currentScope.current = scope;
  useEffect(
    () => () => {
      statusRequest.current?.abort();
      statusRequest.current = null;
    },
    [session, id, service],
  );
  useEffect(() => {
    const focused = reloadConfirmRef.current?.contains(document.activeElement)
      ? document.activeElement
      : null;
    setConfirmReload(false);
    if (focused)
      requestAnimationFrame(() => {
        if (document.activeElement === document.body || document.activeElement === focused)
          (reloadTriggerRef.current || statusButtonRef.current)?.focus();
      });
  }, [session, id, status?.revision]);
  function closeReloadConfirm() {
    const focused = document.activeElement;
    setConfirmReload(false);
    requestAnimationFrame(() => {
      if (document.activeElement === document.body || document.activeElement === focused)
        (reloadTriggerRef.current || statusButtonRef.current)?.focus();
    });
  }
  // 복구와 취소는 사용자가 확인한 상태의 리비전에서만 실행한다.
  function performConfirmedHandoff(command) {
    return perform(
      command,
      { session_id: session, request_id: id, expected_revision: status.revision, confirmed: true },
      true,
    );
  }

  // 변경 결과가 불확실하면 상태 조회가 성공할 때까지 중복 변경을 막는다.
  async function perform(command, payload, mutation = false) {
    if (actionPending.current || (mutation && uncertain)) return;
    if (mutation && !markHandoffUncertainty(handoffSessionStorage(), uncertaintyKey)) {
      setStorageAvailable(false);
      setUncertain(true);
      setError(
        '브라우저 저장소를 사용할 수 없어 요청 상태를 보관할 수 없습니다. 저장소를 확인한 뒤 다시 시도하세요.',
      );
      return;
    }
    actionPending.current = true;
    setBusy(true);
    setError('');
    const controller = new AbortController();
    statusRequest.current = controller;
    let timedOut = false;
    const requestScope = scope;
    const timeout = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, 30000);
    try {
      const value = await executeGpuHandoffCommand(
        managementCommand,
        command,
        payload,
        session,
        id,
        service,
        controller.signal,
      );
      if (statusRequest.current === controller && currentScope.current === requestScope) {
        onUpdate(value);
        if (clearHandoffUncertainty(handoffSessionStorage(), uncertaintyKey)) {
          setStorageAvailable(true);
          setUncertain(false);
        } else {
          setStorageAvailable(false);
          setUncertain(true);
          setError(
            '브라우저 저장소에서 요청 확인 표시를 지우지 못했습니다. 저장소를 확인한 뒤 상태를 다시 조회하세요.',
          );
        }
      }
    } catch (problem) {
      if (statusRequest.current === controller && currentScope.current === requestScope) {
        if (mutation) setUncertain(true);
        setError(
          mutation
            ? '요청 결과를 확인하지 못했습니다. 다시 변경하기 전에 GPU 양도 상태를 확인하세요.'
            : timedOut
              ? 'GPU 양도 상태 조회 시간이 초과됐습니다. 다시 확인하세요.'
              : problem?.message
                ? requestErrorMessage(problem)
                : 'GPU 양도 상태를 확인할 수 없습니다. 다시 확인하세요.',
        );
      }
    } finally {
      clearTimeout(timeout);
      if (statusRequest.current === controller) {
        statusRequest.current = null;
        actionPending.current = false;
        setBusy(false);
      }
    }
  }
  const summary = status?.target_summary;
  const needsHandoffRecovery = status?.state === handoffState.needsAttention;
  const cancelRecovery = status?.reason === handoffRecoveryReasons.cancelRelease;
  return (
    <section className="kimodo-submission-status" aria-label="GPU 양도 상태">
      <h3>GPU 양도 상태</h3>
      <p>접수 ID</p>
      <JobIdentifier id={id} label="접수 ID" compact />
      <p>{handoffStateLabels[status?.state] || '상태 확인 필요'}</p>
      {busy && (
        <p id={busyId} role="status">
          GPU 양도 요청을 처리하고 있습니다.
        </p>
      )}
      {uncertain && (
        <p role="status">
          {storageAvailable
            ? '이전 요청의 결과가 확인되지 않았습니다. GPU 양도 상태를 먼저 확인하세요.'
            : '브라우저 저장소를 사용할 수 없습니다. 저장소를 확인한 뒤 GPU 양도 상태를 다시 조회하세요.'}
        </p>
      )}
      {targetLabels[status?.target_status] && (
        <>
          <p role={status.target_status === generationStatus.failed ? 'alert' : undefined}>
            생성 작업 {targetLabels[status.target_status]}
          </p>
          {status.job_id && <JobIdentifier id={status.job_id} compact />}
        </>
      )}
      {status?.reason && <p role="alert">{status.reason}</p>}
      {needsHandoffRecovery &&
        (cancelRecovery || status.reason === handoffRecoveryReasons.release) &&
        summary && (
          <>
            <p>
              기존 요청:{' '}
              {[
                summary.mode,
                summary.target_path,
                summary.prompt,
                summary.frames
                  ? `${summary.frames}프레임`
                  : summary.width && summary.height
                    ? `${summary.width}×${summary.height}`
                    : null,
                summary.steps != null ? `${summary.steps}단계` : null,
                summary.seed != null ? `시드 ${summary.seed}` : null,
              ]
                .filter(Boolean)
                .join(' · ') || '입력 요약 없음'}
            </p>
            <button
              type="button"
              disabled={busy || uncertain}
              onClick={() => {
                if (
                  window.confirm(
                    cancelRecovery
                      ? '모델 해제와 생성 미접수 여부를 다시 확인한 뒤 Qwen 3.8을 재적재할까요?'
                      : '모델 해제와 생성 미접수 여부를 다시 확인한 뒤 기존 요청을 계속하고 작업 후 Qwen 3.8을 재적재할까요?',
                  )
                )
                  performConfirmedHandoff(managementCommandIds.hermesGpuHandoffRecoverRelease);
              }}
            >
              {cancelRecovery ? '확인 후 모델 재적재' : '확인 후 기존 요청 계속'}
            </button>
          </>
        )}
      {needsHandoffRecovery && status.reason === handoffRecoveryReasons.submission && (
        <>
          <p>기존 접수 영수증을 다시 확인합니다. 새 생성은 접수하지 않습니다.</p>
          <button
            type="button"
            disabled={busy || uncertain}
            onClick={() => {
              if (window.confirm('확인된 기존 생성 작업의 추적을 다시 시작할까요?'))
                performConfirmedHandoff(managementCommandIds.hermesGpuHandoffRecoverSubmission);
            }}
          >
            기존 접수 확인 후 추적
          </button>
        </>
      )}
      {needsHandoffRecovery && status.reason === handoffRecoveryReasons.reload && (
        <>
          <p>기존 Qwen 3.8 재적재가 준비됐는지 다시 확인합니다. 새 작업은 접수하지 않습니다.</p>
          <button
            type="button"
            disabled={busy || uncertain}
            onClick={() => {
              if (window.confirm('기존 재적재의 모델과 GPU 예약을 다시 확인할까요?'))
                performConfirmedHandoff(managementCommandIds.hermesGpuHandoffRecoverReload);
            }}
          >
            기존 재적재 상태 확인
          </button>
          {status.reload_retry === 0 && !confirmReload && (
            <button
              ref={reloadTriggerRef}
              type="button"
              disabled={busy || uncertain}
              onClick={() => setConfirmReload(true)}
            >
              정리 확인 후 재적재 재시도
            </button>
          )}
          {status.reload_retry === 0 && confirmReload && (
            <div
              ref={reloadConfirmRef}
              role="group"
              aria-label="재적재 재시도 확인"
              onKeyDown={(event) => {
                if (event.key === 'Escape') {
                  event.preventDefault();
                  event.stopPropagation();
                  closeReloadConfirm();
                }
              }}
            >
              <p>실패한 재적재의 정리 상태를 확인하고 Qwen 3.8을 한 번 다시 적재할까요?</p>
              <button type="button" disabled={busy} autoFocus onClick={closeReloadConfirm}>
                취소
              </button>
              <button
                type="button"
                disabled={busy || uncertain}
                onClick={() => {
                  const focused = document.activeElement;
                  setConfirmReload(false);
                  requestAnimationFrame(() => {
                    if (document.activeElement === document.body || document.activeElement === focused)
                      statusButtonRef.current?.focus();
                  });
                  performConfirmedHandoff(managementCommandIds.hermesGpuHandoffRetryReload);
                }}
              >
                재적재 확인
              </button>
            </div>
          )}
        </>
      )}
      {children}
      <button
        ref={statusButtonRef}
        type="button"
        aria-disabled={busy}
        aria-describedby={busy ? busyId : undefined}
        onClick={() =>
          perform(managementCommandIds.hermesGpuHandoffStatus, { session_id: session, request_id: id })
        }
      >
        {busy ? 'GPU 양도 요청 처리 중…' : 'GPU 양도 상태 확인'}
      </button>
      {status?.state === handoffState.notFound && (
        <button
          type="button"
          disabled={busy || uncertain}
          onClick={() => {
            if (
              window.confirm(
                '아직 접수되지 않은 이 요청을 철회할까요? 이미 접수됐다면 기존 상태를 표시합니다.',
              )
            )
              perform(
                managementCommandIds.hermesGpuHandoffWithdraw,
                { session_id: session, request_id: id, service, confirmed: true },
                true,
              );
          }}
        >
          미접수 요청 철회
        </button>
      )}
      {cancellableHandoffStates.has(status?.state) && (
        <button
          type="button"
          disabled={busy || uncertain}
          onClick={() => {
            if (window.confirm('이 생성 요청을 중지하고, 해제된 Qwen 3.8은 다시 적재할까요?'))
              performConfirmedHandoff(managementCommandIds.hermesGpuHandoffCancel);
          }}
        >
          생성 중지
        </button>
      )}
      {onClose && closableHandoffStates.has(status?.state) && (
        <button type="button" disabled={busy || uncertain} onClick={onClose}>
          상태 닫기
        </button>
      )}
      {error && (
        <p role="alert">
          {error}
          {status && ' · 위 상태는 마지막으로 확인한 내용입니다.'}
        </p>
      )}
    </section>
  );
}

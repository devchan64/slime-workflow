const ACTIVE_PREPARATION_STATES = new Set(['queued', 'running']);
export const MODEL_LICENSE_SUFFIX = '-licenses';
export const MODEL_VERIFICATION_MISSING = 'missing';
export const MODEL_VERIFICATION_PENDING = 'verifying';
const MODEL_VERIFICATION_STATES = new Set([
  MODEL_VERIFICATION_MISSING,
  'unverified',
  MODEL_VERIFICATION_PENDING,
  'verified',
  'invalid',
]);
const MODEL_PREPARATION_COMMANDS = new Set(['prepare', 'download-model']);
const ACTIVE_POLL_DELAY_MS = 5000;
const MANAGEMENT_POLL_DELAY_MS = 30000;

// 준비 요청과 검증이 진행 중이면 이전 조회의 ready 값보다 진행 상태를 우선한다.
export function modelPrepareReason(
  modelReadinessStatus,
  modelReadError,
  sendingModelRequest,
  checkingModelStatus = false,
) {
  if (sendingModelRequest) return '다운로드 요청을 접수하고 있습니다.';
  if (checkingModelStatus) return '모델 준비 상태를 확인하고 있습니다.';
  if (modelReadError) return '모델 준비 상태를 다시 확인하세요.';
  if (!modelReadinessStatus) return '모델 준비 상태를 확인하고 있습니다.';
  if (ACTIVE_PREPARATION_STATES.has(modelReadinessStatus.preparation_status))
    return '모델 준비가 진행 중입니다.';
  if (modelReadinessStatus.verification_status === MODEL_VERIFICATION_PENDING)
    return '파일 SHA-256 검증이 진행 중입니다. 완료 후 다시 확인합니다.';
  if (modelReadinessStatus.ready) {
    return modelReadinessStatus.license_only
      ? '등록된 라이선스 문서가 이미 준비되어 있습니다.'
      : '모델 파일이 이미 준비되어 있습니다.';
  }
  if (modelReadinessStatus.can_prepare === false || !modelReadinessStatus.prepare_request) {
    return (
      modelReadinessStatus.prepare_blocked_reason || '현재 상태에서는 다운로드 요청을 사용할 수 없습니다.'
    );
  }
  return '';
}

export function modelReadinessPollDelay(modelReadinessStatus, isManagementPage) {
  if (
    ACTIVE_PREPARATION_STATES.has(modelReadinessStatus.preparation_status) ||
    modelReadinessStatus.verification_status === MODEL_VERIFICATION_PENDING
  )
    return ACTIVE_POLL_DELAY_MS;
  return isManagementPage ? MANAGEMENT_POLL_DELAY_MS : null;
}

export function validModelReadiness(status) {
  if (
    !status ||
    typeof status !== 'object' ||
    Array.isArray(status) ||
    typeof status.ready !== 'boolean' ||
    typeof status.message !== 'string' ||
    (status.generation_ready != null && typeof status.generation_ready !== 'boolean') ||
    (status.license_only != null && typeof status.license_only !== 'boolean') ||
    (status.can_prepare != null && typeof status.can_prepare !== 'boolean') ||
    (status.preparation_status != null && typeof status.preparation_status !== 'string') ||
    (status.verification_status != null && !MODEL_VERIFICATION_STATES.has(status.verification_status)) ||
    (status.prepare_blocked_reason != null && typeof status.prepare_blocked_reason !== 'string') ||
    (status.missing != null &&
      (!Array.isArray(status.missing) || status.missing.some((item) => typeof item !== 'string')))
  )
    return false;
  const request = status.prepare_request;
  return (
    request == null ||
    Boolean(
      typeof request === 'object' &&
        !Array.isArray(request) &&
        typeof request.service === 'string' &&
        request.service.length > 0 &&
        MODEL_PREPARATION_COMMANDS.has(request.command) &&
        request.payload &&
        typeof request.payload === 'object' &&
        !Array.isArray(request.payload),
    )
  );
}

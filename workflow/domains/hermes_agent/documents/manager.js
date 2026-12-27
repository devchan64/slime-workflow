'use strict';
const writerModes = Object.freeze({
  prepare: 'prepare',
  learn: 'learn',
  write: 'write',
  deduplicate: 'deduplicate',
});
const writerModelActions = [writerModes.learn, writerModes.write, writerModes.deduplicate];
const writerReviewStage = 'review';

const writerStageLabels = {
  queued: '대기',
  preparing: '환경 준비',
  indexing: '학습',
  searching: '탐색',
  reasoning: '작성·중복 판단',
  [writerReviewStage]: '변경 검토 대기',
  completed: '완료',
  applied: '원본 적용 완료',
  failed: '실패',
  interrupted: '중단',
};
const writerModeLabels = {
  [writerModes.prepare]: '환경 준비',
  [writerModes.learn]: '문서 학습',
  [writerModes.write]: '작성 제안',
  [writerModes.deduplicate]: '중복 검토',
};
const writerApiRoot = '/writer-agent/api/';
const writerRoutes = Object.freeze({
  state: 'state',
  jobById: 'job?id=',
  submit: 'jobs',
  apply: 'apply',
});
const writerAgentServerBase = window.writerAgentServerBase || window.location.origin;
const writerAgentUrl = (currentPathValue) => new URL(currentPathValue, writerAgentServerBase).toString();
let writerWorkspaceState = null;
let selectedWriterJobId = '';
let selectedWriterDetail = null;
let currentWriterRequest = false;
let writerRefreshActive = false;
function createWriterElement(currentElementTag, currentTextValue) {
  const currentCreatedElement = document.createElement(currentElementTag);
  currentCreatedElement.textContent = currentTextValue;
  return currentCreatedElement;
}
function showWriterFeedback(currentMessageText, currentErrorFlag = false) {
  const currentFeedbackElement = document.querySelector('#feedback');
  currentFeedbackElement.textContent = currentMessageText;
  currentFeedbackElement.className = currentErrorFlag ? 'error' : '';
}
async function requestWriterApi(currentRoutePath, currentRequestValues) {
  const currentFetchOptions =
    currentRequestValues === undefined
      ? {}
      : {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Writer-Token': writerWorkspaceState.csrf_token },
          body: JSON.stringify(currentRequestValues),
        };
  const currentHttpResponse = await fetch(
    writerAgentUrl(writerApiRoot + currentRoutePath),
    currentFetchOptions,
  );
  const currentResponseValues = await currentHttpResponse.json();
  if (!currentHttpResponse.ok) throw new Error(currentResponseValues.error || '요청 실패');
  return currentResponseValues;
}
function renderWriterControls() {
  const currentBusyFlag = currentWriterRequest || Boolean(writerWorkspaceState?.active_job);
  document.querySelector('#prepare').disabled = currentBusyFlag || !writerWorkspaceState?.configured;
  for (const currentActionName of writerModelActions)
    document.querySelector('#' + currentActionName).disabled =
      currentBusyFlag ||
      !writerWorkspaceState?.ready ||
      !writerWorkspaceState?.configured ||
      (currentActionName !== writerModes.learn && !writerWorkspaceState?.trained);
  document.querySelector('#apply').disabled = currentBusyFlag;
}
function renderWriterState() {
  document.querySelector('#workspace').textContent = writerWorkspaceState.configured
    ? `문서: ${writerWorkspaceState.document_root}\n색인: ${writerWorkspaceState.index_path}\n기록: ${writerWorkspaceState.state_root}`
    : `설정 필요: ${writerWorkspaceState.config_path}`;
  document.querySelector('#readiness').textContent = !writerWorkspaceState.configured
    ? '운영자가 문서 폴더를 연결해야 합니다.'
    : !writerWorkspaceState.ready
      ? '로컬 모델 환경 준비가 필요합니다.'
      : !writerWorkspaceState.trained
        ? '환경 준비 완료 · 첫 학습을 실행하세요.'
        : '색인 있음 · 원문을 수정했다면 학습을 갱신하세요.';
  const currentJobList = document.querySelector('#jobs');
  currentJobList.replaceChildren();
  for (const currentJobEntry of writerWorkspaceState.jobs) {
    const currentJobRow = createWriterElement('div', '');
    currentJobRow.className = 'job';
    const currentJobButton = createWriterElement(
      'button',
      `${writerModeLabels[currentJobEntry.mode] || currentJobEntry.mode} · ${writerStageLabels[currentJobEntry.stage] || currentJobEntry.stage}`,
    );
    currentJobButton.onclick = () =>
      selectWriterJob(currentJobEntry.id).catch((currentRequestError) =>
        showWriterFeedback(currentRequestError.message, true),
      );
    currentJobRow.append(
      currentJobButton,
      createWriterElement(
        'span',
        `${currentJobEntry.id} · ${currentJobEntry.summary || currentJobEntry.error || ''}`,
      ),
    );
    currentJobList.append(currentJobRow);
  }
  if (!writerWorkspaceState.jobs.length)
    currentJobList.append(createWriterElement('p', '아직 실행 기록이 없습니다.'));
  renderWriterControls();
}
function renderWriterDetail() {
  const currentDetailValues = selectedWriterDetail;
  document.querySelector('#detailPanel').hidden = false;
  document.querySelector('#detailStatus').textContent =
    `${writerStageLabels[currentDetailValues.status.stage] || currentDetailValues.status.stage} · ${currentDetailValues.status.error || currentDetailValues.status.summary || JSON.stringify(currentDetailValues.status.progress || {})}`;
  document.querySelector('#detailPath').textContent = currentDetailValues.job_path;
  document.querySelector('#request').textContent =
    `${writerModeLabels[currentDetailValues.request.mode] || currentDetailValues.request.mode}\n${currentDetailValues.request.prompt || '작성 프롬프트 없음'}`;
  document.querySelector('#reason').textContent = currentDetailValues.proposal?.reason || '';
  document.querySelector('#log').textContent = currentDetailValues.log;
  document.querySelector('#search').textContent = JSON.stringify(
    currentDetailValues.search?.results || [],
    null,
    2,
  );
  const currentCoverageValues = currentDetailValues.proposal?.coverage;
  document.querySelector('#coverage').hidden = !currentCoverageValues;
  document.querySelector('#coverage').textContent = currentCoverageValues
    ? `검토 범위: ${JSON.stringify(currentCoverageValues, null, 2)}\nlimited=true이면 전체 후보 중 일부만 검토한 결과입니다.`
    : '';
  const currentEvidenceList = document.querySelector('#evidence');
  currentEvidenceList.replaceChildren();
  for (const currentEvidenceEntry of currentDetailValues.proposal?.evidence || []) {
    const currentEvidenceDetails = createWriterElement('details', '');
    if (currentEvidenceEntry.keep) {
      currentEvidenceDetails.append(
        createWriterElement(
          'summary',
          `보존 ${currentEvidenceEntry.keep.path} (${currentEvidenceEntry.keep_dependency}) ← 정리 ${currentEvidenceEntry.remove.path} (${currentEvidenceEntry.remove_dependency})`,
        ),
        createWriterElement('p', currentEvidenceEntry.reason),
        createWriterElement(
          'pre',
          `보존 문단\n${currentEvidenceEntry.keep.text}\n삭제 후보\n${currentEvidenceEntry.remove.text}`,
        ),
      );
    } else {
      currentEvidenceDetails.append(
        createWriterElement('summary', `${currentEvidenceEntry.path} · ${currentEvidenceEntry.heading}`),
        createWriterElement('pre', currentEvidenceEntry.text),
      );
    }
    currentEvidenceList.append(currentEvidenceDetails);
  }
  const currentChangeList = document.querySelector('#changes');
  currentChangeList.replaceChildren();
  for (const currentChangeEntry of currentDetailValues.proposal?.changes || []) {
    currentChangeList.append(
      createWriterElement('h3', currentChangeEntry.path),
      createWriterElement('pre', currentChangeEntry.diff),
    );
  }
  document.querySelector('#warnings').textContent = (currentDetailValues.proposal?.warnings || []).join('\n');
  for (const currentRetainedEntry of currentDetailValues.proposal?.retained || [])
    document.querySelector('#warnings').textContent +=
      `\n보존: ${currentRetainedEntry.path} · ${currentRetainedEntry.reason}`;
  document.querySelector('#apply').hidden =
    currentDetailValues.status.stage !== writerReviewStage ||
    !currentDetailValues.proposal?.changes?.length ||
    Boolean(currentDetailValues.application);
  document.querySelector('#applyResult').textContent = currentDetailValues.application
    ? `적용 상태: ${currentDetailValues.application.status} · 다음 작성 전 학습을 갱신하세요.`
    : '';
  renderWriterControls();
}
async function selectWriterJob(currentJobIdentifier) {
  selectedWriterJobId = currentJobIdentifier;
  selectedWriterDetail = await requestWriterApi(writerRoutes.jobById + encodeURIComponent(currentJobIdentifier));
  renderWriterDetail();
}
async function refreshWriterWorkspace() {
  if (writerRefreshActive) return;
  writerRefreshActive = true;
  try {
    writerWorkspaceState = await requestWriterApi(writerRoutes.state);
    renderWriterState();
    if (selectedWriterJobId) await selectWriterJob(selectedWriterJobId);
  } finally {
    writerRefreshActive = false;
  }
}
async function submitWriterAction(currentActionName) {
  if (currentWriterRequest) return;
  currentWriterRequest = true;
  renderWriterControls();
  try {
    const currentPromptValue = [writerModes.learn, writerModes.prepare].includes(currentActionName)
      ? ''
      : document.querySelector('#prompt').value.trim();
    if (currentActionName === writerModes.write && !currentPromptValue)
      throw new Error('아이디어나 작성 지시를 입력하세요.');
    const currentJobValues = await requestWriterApi(writerRoutes.submit, {
      mode: currentActionName,
      prompt: currentPromptValue,
    });
    selectedWriterJobId = currentJobValues.id;
    showWriterFeedback('작업을 시작했습니다. 실행 기록에서 진행 상황과 경로를 확인할 수 있습니다.');
    await refreshWriterWorkspace();
  } catch (currentRequestError) {
    showWriterFeedback(currentRequestError.message, true);
  } finally {
    currentWriterRequest = false;
    renderWriterControls();
  }
}
for (const currentActionName of Object.values(writerModes))
  document.querySelector('#' + currentActionName).onclick = () => submitWriterAction(currentActionName);
document.querySelector('#refresh').onclick = () =>
  refreshWriterWorkspace()
    .then(() => showWriterFeedback('상태와 실행 기록을 갱신했습니다.'))
    .catch((currentRequestError) => showWriterFeedback(currentRequestError.message, true));
document.querySelector('#apply').onclick = async () => {
  if (currentWriterRequest || !selectedWriterDetail) return;
  currentWriterRequest = true;
  renderWriterControls();
  try {
    await requestWriterApi(writerRoutes.apply, {
      id: selectedWriterDetail.id,
      proposal_hash: selectedWriterDetail.status.proposal_hash,
    });
    showWriterFeedback('변경을 적용했습니다. 다음 작업 전 학습을 갱신하세요.');
    await refreshWriterWorkspace();
  } catch (currentRequestError) {
    showWriterFeedback(currentRequestError.message, true);
  } finally {
    currentWriterRequest = false;
    renderWriterControls();
  }
};
refreshWriterWorkspace().catch((currentRequestError) =>
  showWriterFeedback(currentRequestError.message, true),
);
setInterval(
  () =>
    refreshWriterWorkspace().catch((currentRequestError) =>
      showWriterFeedback(currentRequestError.message, true),
    ),
  3000,
);

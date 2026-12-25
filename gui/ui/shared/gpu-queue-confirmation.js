const GPU_QUEUE_ENDPOINT = '/management/gpu-queue';
const QUEUE_GPU_BUSY = 'busy';
const QUEUE_GPU_IDLE = 'idle';

// 사용 중 표시와 프로세스 목록이 서로 다르면 빈 대기열로 오인해 접수하지 않는다.
function validGpuQueueObservation(queueStatusRecord) {
  const pendingQueueJobs = queueStatusRecord?.jobs;
  const currentGpuStatus = queueStatusRecord?.gpu_status;
  if (
    !Array.isArray(pendingQueueJobs) ||
    !pendingQueueJobs.every(
      (pendingJobRecord) =>
        typeof pendingJobRecord?.service === 'string' && typeof pendingJobRecord.id === 'string',
    )
  )
    return false;
  if (![QUEUE_GPU_IDLE, QUEUE_GPU_BUSY].includes(currentGpuStatus?.status)) return false;
  if (
    !Array.isArray(currentGpuStatus.processes) ||
    !currentGpuStatus.processes.every(
      (gpuProcessRecord) => gpuProcessRecord && typeof gpuProcessRecord === 'object',
    )
  )
    return false;
  return (currentGpuStatus.status === QUEUE_GPU_BUSY) === currentGpuStatus.processes.length > 0;
}

// GPU 사용 또는 대기 작업이 있을 때만 새 GPU 작업 접수를 확인한다.
async function confirmGpuQueueStart() {
  const queueResponseValue = await fetch(GPU_QUEUE_ENDPOINT, { cache: 'no-store' });
  if (!queueResponseValue.ok) throw new Error('GPU 대기열을 확인하지 못했습니다. 잠시 후 다시 시도하세요.');
  const queueRecordValue = await queueResponseValue.json();
  if (!validGpuQueueObservation(queueRecordValue))
    throw new Error('GPU 대기열 또는 GPU 상태를 확인하지 못했습니다. 잠시 후 다시 시도하세요.');
  const pendingJobValues = queueRecordValue.jobs;
  const activeGpuProcessValues = queueRecordValue.gpu_status.processes;
  if (!pendingJobValues.length && !activeGpuProcessValues.length) return true;
  return await new Promise((resolveConfirmation) => {
    const dialogOwnerDocument = window.top.document;
    const dialogElementValue = dialogOwnerDocument.createElement('dialog');
    dialogElementValue.className = 'management-gpu-queue-confirmation';
    dialogElementValue.setAttribute('aria-labelledby', 'gpu-queue-confirmation-title');
    dialogElementValue.setAttribute('aria-modal', 'true');
    dialogElementValue.innerHTML =
      '<h2 id="gpu-queue-confirmation-title">GPU 작업 대기열에 추가할까요?</h2><p>GPU가 사용 중이거나 대기 작업이 있습니다. 전체 대기열을 접수 순서로 확인해 현재 GPU 메모리로 실행 가능한 작업부터 처리합니다. 앞선 작업이 메모리를 기다려도 후순위 작업은 먼저 실행될 수 있습니다.</p><ul></ul><p><button type="button" data-answer="no">추가하지 않기</button><button type="button" data-answer="yes">대기열에 추가</button></p>';
    const pendingListElement = dialogElementValue.querySelector('ul');
    for (const activeProcessRecord of activeGpuProcessValues) {
      const activeItemElement = dialogOwnerDocument.createElement('li');
      activeItemElement.textContent =
        'GPU 사용 중 · ' +
        (activeProcessRecord.command || '알 수 없는 GPU 작업') +
        (activeProcessRecord.id ? ' · ' + activeProcessRecord.id : '');
      pendingListElement.append(activeItemElement);
    }
    for (const pendingJobRecord of pendingJobValues) {
      const pendingItemElement = dialogOwnerDocument.createElement('li');
      const serviceLabelValue =
        {
          image: '이미지 생성',
          kimodo: 'Kimodo 모션',
          dwpose: 'DWPose',
          'minimax-h3-image': 'MiniMax 이미지',
        }[pendingJobRecord.service] ||
        pendingJobRecord.service ||
        '알 수 없는 작업';
      pendingItemElement.textContent =
        '대기 중 · ' + serviceLabelValue + (pendingJobRecord.id ? ' · ' + pendingJobRecord.id : '');
      pendingListElement.append(pendingItemElement);
    }
    const finishConfirmationValue = (confirmedValue) => {
      dialogElementValue.close();
      dialogElementValue.remove();
      resolveConfirmation(confirmedValue);
    };
    dialogElementValue.addEventListener('cancel', (eventValue) => {
      eventValue.preventDefault();
      finishConfirmationValue(false);
    });
    dialogElementValue.querySelector('[data-answer="no"]').onclick = () => finishConfirmationValue(false);
    dialogElementValue.querySelector('[data-answer="yes"]').onclick = () => finishConfirmationValue(true);
    dialogOwnerDocument.body.append(dialogElementValue);
    dialogElementValue.showModal();
    dialogElementValue.querySelector('[data-answer="no"]').focus();
  });
}

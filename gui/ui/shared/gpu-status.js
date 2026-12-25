(() => {
  const GPU_STATUS_ELEMENT_ID = 'management-gpu-status';
  const GPU_STATUS_ENDPOINT = '/management/gpu-status';
  const GPU_POLL_INTERVAL_MS = 3000;
  const GPU_MEMORY_DOMAINS = ['gtt', 'vram'];
  const GPU_BUSY_STATE = 'busy';
  const GPU_IDLE_STATE = 'idle';

  if (window.top !== window || document.getElementById(GPU_STATUS_ELEMENT_ID)) return;

  function gpuProcessLabel(gpuProcessRecord) {
    const processMemoryLabels = [];
    for (const memoryDomainName of GPU_MEMORY_DOMAINS) {
      const memorySizeMiB = gpuProcessRecord[memoryDomainName + '_memory_mib'];
      if (Number.isInteger(memorySizeMiB))
        processMemoryLabels.push(memoryDomainName.toUpperCase() + ' ' + memorySizeMiB + ' MiB');
    }
    // 이전 응답은 메모리 종류별 사용량 없이 합계만 제공한다.
    if (!processMemoryLabels.length && gpuProcessRecord.memory_mib != null) {
      processMemoryLabels.push(gpuProcessRecord.memory_mib + ' MiB');
    }
    const processDisplayId = gpuProcessRecord.id || 'PID ' + gpuProcessRecord.pid;
    return [String(gpuProcessRecord.command), processDisplayId, ...processMemoryLabels].join(' · ');
  }

  function gpuStatusText(gpuStatusRecord) {
    let gpuSummaryText = 'GPU · 상태 확인 불가';
    if (gpuStatusRecord.status === GPU_BUSY_STATE) {
      gpuSummaryText = 'GPU 사용 중 · ' + gpuStatusRecord.processes.map(gpuProcessLabel).join(' / ');
    } else if (gpuStatusRecord.status === GPU_IDLE_STATE) {
      gpuSummaryText = 'GPU · 실행 중인 연산 작업 없음';
    }
    for (const memoryDomainName of GPU_MEMORY_DOMAINS) {
      const usedMemoryMiB = gpuStatusRecord[memoryDomainName + '_used_mib'];
      const freeMemoryMiB = gpuStatusRecord[memoryDomainName + '_free_mib'];
      const totalMemoryMiB = gpuStatusRecord[memoryDomainName + '_total_mib'];
      if (![usedMemoryMiB, freeMemoryMiB, totalMemoryMiB].every(Number.isInteger)) continue;
      gpuSummaryText += ` · ${memoryDomainName.toUpperCase()} 사용 ${usedMemoryMiB} · 여유 ${freeMemoryMiB} · 총 ${totalMemoryMiB} MiB`;
    }
    return gpuSummaryText;
  }

  const gpuStatusElement = document.createElement('div');
  gpuStatusElement.id = GPU_STATUS_ELEMENT_ID;
  gpuStatusElement.setAttribute('role', 'status');
  gpuStatusElement.className = 'input-hint';
  gpuStatusElement.style.cssText = 'min-width:0;font-size:12px;overflow-wrap:anywhere;margin:0';
  const pageHeaderElement = document.querySelector('header');
  const headerActionGroup = document.querySelector('.manager-header-actions');
  if (pageHeaderElement && headerActionGroup)
    pageHeaderElement.insertBefore(gpuStatusElement, headerActionGroup);
  else (pageHeaderElement || document.body).append(gpuStatusElement);

  let previousStatusText = '';
  async function refreshGpuStatus() {
    try {
      const gpuStatusResponse = await fetch(GPU_STATUS_ENDPOINT, { cache: 'no-store' });
      if (!gpuStatusResponse.ok) throw Error();
      const currentStatusText = gpuStatusText(await gpuStatusResponse.json());
      if (currentStatusText !== previousStatusText) gpuStatusElement.textContent = currentStatusText;
      previousStatusText = currentStatusText;
    } catch {
      gpuStatusElement.textContent = 'GPU · 상태 조회 연결 실패';
      previousStatusText = '';
    } finally {
      setTimeout(refreshGpuStatus, GPU_POLL_INTERVAL_MS);
    }
  }
  refreshGpuStatus();
})();

import { test } from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { readFileSync } from 'node:fs';

test('메모리 종류와 합계를 중복 표시하지 않고 연결 복구 뒤 같은 상태도 다시 표시한다', async () => {
  const gpuStatusElement = { style: {}, setAttribute() {} };
  const pageWindowObject = {};
  pageWindowObject.top = pageWindowObject;
  const capturedStatusRecord = {
    status: 'busy',
    processes: [
      { command: 'worker', id: 'job', gtt_memory_mib: 0, vram_memory_mib: 7, memory_mib: 7 },
      { command: 'legacy', pid: 11, memory_mib: 3 },
    ],
  };
  let nextPollCallback;
  let responseIsAvailable = true;
  vm.runInNewContext(readFileSync('gui/ui/shared/gpu-status.js', 'utf8'), {
    window: pageWindowObject,
    document: {
      getElementById: () => null,
      createElement: () => gpuStatusElement,
      querySelector: () => null,
      body: { append() {} },
    },
    fetch: async () => ({ ok: responseIsAvailable, json: async () => capturedStatusRecord }),
    setTimeout: (scheduledStatusPoll) => {
      nextPollCallback = scheduledStatusPoll;
    },
  });
  await new Promise((resolveInitialRefresh) => setImmediate(resolveInitialRefresh));
  const expectedStatusText = 'GPU 사용 중 · worker · job · GTT 0 MiB · VRAM 7 MiB / legacy · PID 11 · 3 MiB';
  assert.equal(gpuStatusElement.textContent, expectedStatusText);
  responseIsAvailable = false;
  await nextPollCallback();
  assert.match(gpuStatusElement.textContent, /연결 실패/);
  responseIsAvailable = true;
  await nextPollCallback();
  assert.equal(gpuStatusElement.textContent, expectedStatusText);
});

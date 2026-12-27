import { battleSheetSource } from './battlePreviewIds.mjs';
import { managementServiceIds } from './managementIds.mjs';
import { managementCommand, untilAborted } from './managementCommand.js';

export function afterSelection(run) {
  const controller = new AbortController();
  const timer = setTimeout(() => run(controller.signal), 250);
  return () => {
    clearTimeout(timer);
    controller.abort();
  };
}

// 이미 전송된 조회는 응답이 올 때까지 실행 슬롯을 유지한다.
// 선택이 바뀌면 구독만 해제하고 대기 중인 조회는 구독자가 없으면 건너뛴다.
export function createBattleReads(command = managementCommand) {
  const pending = new Map();
  const saved = new Map();
  async function read(name, payload, signal) {
    signal.throwIfAborted();
    const key = JSON.stringify([name, payload.source, payload.path ?? payload.query]);
    const cached = saved.get(key);
    if (cached && cached.expires > Date.now()) return structuredClone(cached.value);
    saved.delete(key);
    let entry = pending.get(key);
    if (!entry) {
      const listeners = new Set([signal]);
      const shouldStart = () => [...listeners].some((listener) => !listener.aborted);
      const promise = command(managementServiceIds.characterAnimation, name, payload, { shouldStart })
        .then((value) => {
          if (payload.source !== battleSheetSource.candidate) {
            if (saved.size >= 32) saved.delete(saved.keys().next().value);
            saved.set(key, { value, expires: Date.now() + 60000 });
          }
          return value;
        })
        .finally(() => pending.delete(key));
      entry = { listeners, promise };
      pending.set(key, entry);
    }
    entry.listeners.add(signal);
    try {
      return structuredClone(await untilAborted(entry.promise, signal));
    } finally {
      entry.listeners.delete(signal);
    }
  }
  return { read, clear: () => saved.clear() };
}

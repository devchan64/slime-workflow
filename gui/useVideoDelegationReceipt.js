import { receiptState } from './proposalReceiptStatus.mjs';
import { managementCommandIds, managementServiceIds } from './managementIds.mjs';
import { useEffect, useState } from 'react';
import { imageProposalRequestId } from './imageProposalReceipt.mjs';
import { managementCommand, untilAborted } from './managementCommand.js';
import { classifyVideoReceipt } from './videoDelegationReceipt.mjs';

/** 제안별 영상 위임 접수의 중복 여부를 확인한다. */
export function useVideoDelegationReceipt(scope, service) {
  const session = scope?.session,
    job = scope?.job;
  const scopeKey = session && job ? JSON.stringify([session, job, service]) : '';
  const [value, setValue] = useState({ state: scopeKey ? receiptState.checking : receiptState.direct, scopeKey });
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!scopeKey) {
      setValue({ state: receiptState.direct, scopeKey });
      return;
    }
    let active = true;
    const controller = new AbortController(),
      timer = setTimeout(() => controller.abort(), 30000);
    setValue({ state: receiptState.checking, scopeKey });
    (async () => {
      try {
        const id = await imageProposalRequestId(session, job, service);
        const response = await untilAborted(
          managementCommand(
            managementServiceIds.hermesAgent,
            managementCommandIds.hermesVideoStatus,
            { request_id: id, service },
            { signal: controller.signal },
          ),
          controller.signal,
        );
        if (!active) return;
        setValue({ ...classifyVideoReceipt(response, id, service), scopeKey });
      } catch (problem) {
        if (active) setValue({ state: receiptState.unknown, error: problem.message, scopeKey });
      } finally {
        clearTimeout(timer);
      }
    })();
    return () => {
      active = false;
      clearTimeout(timer);
      controller.abort();
    };
  }, [session, job, service, revision, scopeKey]);
  return {
    ...(value.scopeKey === scopeKey ? value : { state: scopeKey ? receiptState.checking : receiptState.direct }),
    refresh: () => setRevision((value) => value + 1),
    unknown: () => setValue({ state: receiptState.unknown, id: value.id, scopeKey }),
  };
}

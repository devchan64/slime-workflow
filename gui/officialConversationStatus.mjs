const states = new Set(['prepared', 'sending', 'received', 'answer_recorded', 'unavailable']);
const receipts = new Set(['queued', 'started', 'unknown', 'terminal']);

export function validOfficialStatus(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value) || !states.has(value.state)) return false;
  return value.state === 'received'
    ? Object.keys(value).length === 2 && receipts.has(value.receipt_status)
    : Object.keys(value).length === 1;
}

export function officialTurnMessages(key, text, status) {
  const user = {id:key+'-user', role:'user', content:text};
  if (!validOfficialStatus(status)) return [user, {id:key+'-status',role:'assistant',content:'공식 Hermes 접수 기록을 확인할 수 없습니다.'}];
  if (status.state === 'answer_recorded') return [user];
  const labels = {
    prepared:'공식 Hermes 전송을 준비했습니다. 아직 접수되지 않았습니다.',
    sending:'공식 Hermes 전송 결과를 확인해야 합니다. 자동 재전송하지 않습니다.',
    received:'공식 Hermes 접수 기록이 있습니다. 기록된 접수 상태: '+({queued:'대기',started:'시작',unknown:'확인 불가',terminal:'종료'}[status.receipt_status])+'. 현재 상태는 별도로 확인해야 합니다.',
    unavailable:'공식 Hermes 접수 기록을 확인할 수 없습니다.'
  };
  return [user, {id:key+'-status',role:'assistant',content:labels[status.state]}];
}

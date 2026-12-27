export const chatLayoutKeys = Object.freeze({
  sessionWidth: 'hermes-session-width',
  panelWidth: 'hermes-panel-width',
  sessionFolded: 'hermes-session-folded',
});

function readLayoutPreference(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function readChatPanelWidth(key, fallback) {
  const width = Number(readLayoutPreference(key));
  return Number.isFinite(width) && width > 0 ? width : fallback;
}

export function isSessionListFolded() {
  return readLayoutPreference(chatLayoutKeys.sessionFolded) === String(true);
}

// 화면 상태는 이미 반영됐다. 저장이 차단돼도 현재 탭의 조작은 유지한다.
export function saveLayoutPreference(key, value) {
  try {
    localStorage.setItem(key, String(value));
  } catch {
    return;
  }
}

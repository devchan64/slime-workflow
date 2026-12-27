export const chatPanel = Object.freeze({gpu:'gpu', tools:'tools', jobs:'jobs'});
export const chatQuery = Object.freeze({
  chat:'chat', project:'project', session:'session',
  panel:'panel', category:'category', search:'search', job:'job',
});
export const PROJECT_ID = 'ws_slime';
export const COMMAND_DRAFT_STORAGE_KEY = 'ws_slime-command-draft';
const LEGACY_PROJECT_ID = 'slime';

// 이전 세션 링크는 프로젝트 대화로 옮기고 선택된 대화와 도구 검색은 그대로 둔다.
export function normalizeProjectQuery(query) {
  if (!query.has(chatQuery.session) && query.get(chatQuery.project) !== LEGACY_PROJECT_ID) return false;
  query.delete(chatQuery.session);
  query.set(chatQuery.project, PROJECT_ID);
  return true;
}

export function requestedChatPanel(query) {
  const panel = query.get(chatQuery.panel);
  if (Object.values(chatPanel).includes(panel)) return panel;
  return query.has(chatQuery.category) || query.has(chatQuery.search) ? chatPanel.tools : '';
}

export function replaceChatPanel(query, panel) {
  for (const key of [chatQuery.panel, chatQuery.category, chatQuery.search, chatQuery.job]) query.delete(key);
  if (panel) query.set(chatQuery.panel, panel);
}

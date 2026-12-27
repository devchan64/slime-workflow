import {chatQuery} from './projectChatNavigation.mjs';
export const lookupId = Object.freeze({
  capabilities: 'capabilities',
  services: 'services',
  content: 'content',
  combat: 'combat',
  reports: 'reports',
});
const lookupPageKey = 'page';

export function lookupQuery(id) {
  return '?' + new URLSearchParams({[lookupPageKey]: id});
}

export const managementLookupPages = [
  {id:lookupId.capabilities, label:"관리 명령 검색", description:"관리 명령의 입력과 영향, 확인 사항 조회"},
  {id:lookupId.services, label:"서비스 등록 상태", description:"서비스 등록 및 연결 상태 조회"},
  {id:lookupId.content, label:"콘텐츠 DB 상태", description:"콘텐츠 데이터베이스와 맵 저장 상태 조회"},
  {id:lookupId.reports, label:"리포트 검수", description:"AI 리포트 항목별 승인·반려와 처리 결과"},
  {id:lookupId.combat, label:"검수 캐릭터 전투 진단", description:"장비·스킬·슬롯·공격 액션과 저장본 검사"},
].map(page=>({...page, category:"system-management", category_label:"시스템 관리", pageOnly:true,
  review_path:"/management/frame/hermes-agent/"+lookupQuery(page.id)}));

// page가 비어 있을 때만 이전 명령 검색 책갈피를 해석한다.
export function resolveLookupPage(search) {
  const query = new URLSearchParams(search);
  const legacy = query.get(chatQuery.panel) === lookupId.capabilities;
  const id = query.get(lookupPageKey) || (legacy ? lookupId.capabilities : '');
  return managementLookupPages.find(page => page.id === id);
}

// 카탈로그가 전투 진단을 이미 제공하면 서버에서 받은 항목을 유지한다.
export function toolsWithCombatReview(tools) {
  const entries = [...tools];
  if (!tools.some(tool => tool.id === lookupId.combat)) {
    entries.push(managementLookupPages.find(page => page.id === lookupId.combat));
  }
  if (!tools.some(tool => tool.id === lookupId.reports)) {
    entries.push(managementLookupPages.find(page => page.id === lookupId.reports));
  }
  return entries.sort((a, b) => a.label.localeCompare(b.label, 'ko'));
}

export const managementLookupPages = [
  {id:"capabilities", label:"관리 명령 검색", description:"관리 명령의 입력과 영향, 확인 사항 조회"},
  {id:"services", label:"서비스 등록 상태", description:"서비스 등록 및 연결 상태 조회"},
  {id:"content", label:"콘텐츠 DB 상태", description:"콘텐츠 데이터베이스와 맵 저장 상태 조회"},
  {id:"combat", label:"검수 캐릭터 전투 진단", description:"장비·스킬·슬롯·공격 액션과 저장본 검사"},
].map(page=>({...page, category:"system-management", category_label:"시스템 관리", pageOnly:true,
  review_path:"/management/frame/hermes-agent/?page="+page.id}));

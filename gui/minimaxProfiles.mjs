export const minimaxProfiles = Object.freeze({
  character: {label: '캐릭터', prompt: '게임 캐릭터 한 명의 전신을 정면에서 그린다. 머리부터 발끝까지 화면 안에 배치하고 의상과 실루엣이 잘 보이도록 단색 배경을 사용한다.'},
  expression: {label: '표정', prompt: '<Picture 1>의 인물과 구도, 헤어스타일, 조명을 유지한다. 입가와 눈매만 바꾸어 기쁜 표정을 만든다.', reference: '얼굴 참조 PNG'},
  prop: {label: '소품', prompt: '게임 소품 하나를 직교 아이소메트릭 시점으로 그린다. 전체 윤곽이 보이도록 단색 배경 중앙에 놓는다.'},
  vegetation: {label: '식생', prompt: '나무 한 그루를 게임용 식생 스프라이트로 그린다. 수관과 줄기, 지면과 닿는 부분까지 보이도록 단색 배경에 배치한다.'},
  billboard: {label: '빌보드 가이드', prompt: '<Picture 1>의 점유 범위와 바닥 접점을 따라 게임용 빌보드 오브젝트 하나를 그린다. 가이드 선은 제거하고 단색 배경을 사용한다.', reference: '배치 가이드 PNG'},
  seamless: {label: '심리스 타일', prompt: '위에서 내려다본 풀밭 텍스처로 화면을 채운다. 좌우와 상하를 이어 붙였을 때 색과 무늬가 자연스럽게 연결되도록 하고 테두리와 방향성 그림자를 제거한다.'},
});

# 3D 모델링 스튜디오 관련 출처

## 설계 참고

[SensaraIO의 Codex Modeling Studio](https://github.com/SensaraIO/codex-modeling-studio/tree/0ae32a47306fd157df369461918a46b3cfeb2c19)의 사용자·에이전트 공동 작업, 장면 조회와 편집, 시점별 검수 흐름을 참고했다. 소스 코드를 가져오지 않았다.

[peer2p의 Mesh Editor](https://github.com/peer2p/mesheditor/tree/138ba93d6d5951acc2134d5d47045435ee2e1b2b)는 가람 모델 조형과 스키닝 검수에 사용했다. Apache-2.0 적용 대상의 코드 도입과 도구 사용을 구분한다.

## 모션 입력

[AnimationGPT](https://github.com/fyyakaxyy/AnimationGPT)의 로컬 작업 결과를 연결한다. 모델 가중치와 원본 데이터는 이 스튜디오에 포함하지 않는다.

## 포함한 코드와 라이브러리

- Mesh Editor의 시간 보간 함수는 [도입 기록](vendor/mesheditor/UPSTREAM.md)과 [Apache-2.0 전문](vendor/mesheditor/LICENSE)을 함께 제공한다.
- Three.js는 [MIT 라이선스](vendor/three/LICENSE)를 따른다. 뷰포트와 미리보기에는 같은 렌더러를 사용한다.
- WebM 컨테이너 작성에 [webm-muxer 5.1.4](https://www.npmjs.com/package/webm-muxer/v/5.1.4)를 사용한다. [MIT 전문](vendor/webm-muxer/LICENSE)을 보관한다. 유지보수가 종료된 의존성이므로 영상 출력 모듈에 한정해 사용한다.

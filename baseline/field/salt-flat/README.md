# 흰소금벌 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [salt-flat-v1.png](salt-flat-v1.png) | 필드 전경 | `image.ui.world-map.salt-flat` | v1 | `d09aa163b2bc8676b01516d6ff49ac64798d5531a32b4dc6c9ebf5f523ad5efb` |
| [salt-flat-edge-v1.png](salt-flat-edge-v1.png) | 지역 환경 참고 | `baseline.field.salt-flat.edge` | v1 | `94d718fe4b1806d9b260152a011d8ca57f413eae750ceba4a527154563aaf154` |

## 지역 환경 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-6d4c0a74-c9ff-4d8e-bbfd-a0c9b7cc0ab3.png`. `image.ui.world-map.salt-flat` v1 SHA-256 `d09aa163b2bc8676b01516d6ff49ac64798d5531a32b4dc6c9ebf5f523ad5efb` — 흰 갈라진 소금 지면·청록 염수 경계. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 뒤의 환경을 잇는 구도만 참고한다.
- 근거: `slime-server-private/docs/design/world/regional-expansion.yaml`의 얕은 염수와 마른 땅의 경계. `slime-server-private/docs/design/world/cities/REGIONAL-LIFE.md`의 건조 상태 관찰·염수와 마른 지면의 변화, 소금 무한 수집 기능 없음. `slime-assets/assets/maps/field_tiles/salt-flat.yaml`의 소금 껍질·잔잔한 염수·마른 모래와 염생 관목. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Salt Flat, a fantasy game field. Image 1 is its field thumbnail: retain the pale cracked salt crust, calm turquoise shallow brine and open sky. Image 2 is another field's scene: use only its close foreground detail with the environment visible behind, not its meadow, flowers or buildings. Show the textured edge where dry white salt crust meets a still shallow brine pool in the foreground, continuing into an open flat landscape. A sparse low salt-tolerant shrub may sit on dry ground. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, tools, buildings, text, grid or UI. Atmospheric reference, not a precise map, real-time water-level change or salt collection mechanic.
- 검토: 흰 소금 껍질과 청록 염수·낮은 관목이 보이고 인물·도구·건물·문자는 없다. 수면의 범위와 관목 위치는 생성된 해석이며 실제 통행·수집·실시간 변화를 뜻하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

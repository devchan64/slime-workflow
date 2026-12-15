# 은빛 습지 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [silver-marsh-v1.png](silver-marsh-v1.png) | 필드 전경 | `image.ui.world-map.silver-marsh` | v1 | `73bd020c8dc22bcae30c62231d08519dabe7ada5b81503220cea6f908fd2164a` |
| [silver-marsh-reeds-v1.png](silver-marsh-reeds-v1.png) | 지역 환경 참고 | `baseline.field.silver-marsh.reeds` | v1 | `816d80d2375c0aba679f5adeb4c67d36f4039a5c788804b5f53d5ec9b4821d82` |

## 지역 환경 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-cdfeb2df-9c29-4e20-abec-df3adef0779b.png`. `image.ui.world-map.silver-marsh` v1 SHA-256 `73bd020c8dc22bcae30c62231d08519dabe7ada5b81503220cea6f908fd2164a` — 은빛 갈대·작은 물가·밝은 색감. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 뒤의 지역 맥락을 잇는 구도만 참고한다.
- 근거: `slime-server-private/docs/design/world/cities/REGIONAL-LIFE.md`의 갈대와 작은 수면이 생업과 서식지를 나누는 설정; 과다 채취 시스템은 없다. `slime-server-private/docs/design/world/battlefields/silver-marsh-region-data.md`의 은빛 갈대·진흙·습지길과 물을 제외한 육지 전투영역. `slime-assets/assets/maps/field_tiles/silver-marsh.yaml`에 은빛 갈대·물·진흙 풀이 있다. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Silver Marsh, a fantasy game field. Image 1 is its field thumbnail: retain the silvery reed plumes, soft green banks and small reflective water surfaces. Image 2 is another field's scene: use only its close foreground detail with the environment visible behind, not its meadow flowers, road or buildings. Show a close cluster of silver-tipped reeds rooted on a muddy grassy bank; beyond it small calm pools and more reeds spread through a bright wetland. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, boats, bridges, buildings, text, grid or UI. Atmospheric reference, not a precise map or a harvesting mechanic.
- 검토: 은빛 갈대와 진흙 둑·잔잔한 물이 보이고 사람·동물·배·다리·문자는 없다. 그림 속 수면은 연결되어 넓게 보이므로 실제 작은 수면의 개수·경계나 통행의 근거로 사용하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

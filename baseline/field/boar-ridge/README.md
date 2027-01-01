# 강모 능선 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 확정 버전 | SHA-256 |
|---|---|---|---|---|
| [boar-ridge-eagle-view-v1.png](boar-ridge-eagle-view-v1.png) | 필드 조감 보완 · r7 채택 | `baseline.field.boar-ridge.eagle-view` | v1 | `f2bffc97ff976821bd305d4f733604ad86cbbee09c74ad3ae28b69024e498b5e` |
| [boar-ridge-world-scene-v1.png](boar-ridge-world-scene-v1.png) | 세계관 장면: 길 밖으로 이어지는 짐승 자국 · r5 채택 | `baseline.field.boar-ridge.world-scene` | v1 | `e7e85383daec01d491c1d51eaa6afe78d328fca83563169163c0a1386d14dd69` |
| [boar-ridge-battleaction-main.png](boar-ridge-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.boar-ridge.battleaction` | main | `4ca1a1daa01dbee71ee0921fb5d7f37ed5edd2ac3927e203e83ba4684637419e` |

ImageGen · 검수 리포트 `field-action-texture-next5-r27-1`에서 승인한 액션 카드 배경 원화.

### 필드 화풍 3차 검수 채택본

- 이미지젠 · [boar-ridge-world-scene-v1.png](boar-ridge-world-scene-v1.png)

## 필드 조감 참고 v1

- 상태: 2026-12-16 사용자 채택. 현재 대표 조감이다. 초기 조감의 출처는 아래 제작 이력을 참고한다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_21-19-20-35d12da9`, 1536×1024 PNG. 직접 참조는 직전 조감 보완본(`2026-12-16_21-09-49-c09e193e`, SHA-256 `35d12da92f9cf4315dd4bd2a2d46d2c74e081ca639cdf5eec26f05473055c461`)과 기존 지역 환경 참고 v1이다.
- 사용 범위: 높은 사선 원경에서 자연 암반, 나무뿌리를 돌아가는 흙길과 길가의 작은 짐승 흔적을 표현하는 데 참고한다. 발자국은 종이나 위험도 표식이 아니며, 실제 배치·연결·통행은 맵 원본을 따른다. 게임 런타임에는 등록하지 않는다.

## 세계관 참고 삽화 v1 — 길 밖으로 이어지는 짐승 자국

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.boar-ridge.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-91a2ae3d`.
- 직접 참조 순서: `boar-ridge-tracks-v1.png` (`5a94e64864024fc13708ae4ac93cb215a918535a99daa70f4ab02ed80dda447c`), `boar-ridge-v1.png` (`135480ba9d5aaee3170a6136348d76aaf17f6cbcb642bd2f838fcefed02ae6f0`).
- 사용 범위: 드러난 뿌리와 암반을 돌아가는 길 가장자리에서 발자국이 관목 뒤로 사라진다. 위험 등급 표식은 없다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 이전 원화와 비교 참고

- [초기 조감 v1](https://github.com/devchan64/slime-workflow/blob/6a23d5244e7cb63f5f62c82611582b7a75333bce/baseline/field/boar-ridge/boar-ridge-eagle-view-v1.png)은 SHA-256 `c09e193e09cdc71b10049dda1b1c94b84fe313876d09ccb743c32ed19f3f8f71`로 Git 이력에 보존한다.
- [기존 지역 환경 원화](https://github.com/devchan64/slime-workflow/blob/9065f0ccb872a5922ab9a7938c6d07f5c1a3442b/baseline/field/boar-ridge/boar-ridge-tracks-v1.png)와 월드맵 전경의 로컬 링크는 현행 목록에서 제외했다. 이전 제작 근거와 해시는 [변경 전 README](https://github.com/devchan64/slime-workflow/blob/9065f0ccb872a5922ab9a7938c6d07f5c1a3442b/baseline/field/boar-ridge/README.md)에 남아 있다.
- [푸른 숲](../grove/README.md)의 운반길 장면은 길의 원근, [뿌리 오솔길](../root-trail/README.md)은 드러난 뿌리와 길바닥의 관계를 비교하는 자료다. 이번 두 그림의 직접 생성 참조는 아니다.

## 현행 파일과 제작 이력

- `boar-ridge-eagle-view-v1.png`는 현행 확정본 v1이다. 채택 당시 등록 버전은 v2였으며 원본과 SHA-256을 유지했다.

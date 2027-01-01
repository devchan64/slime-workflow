---
name: slime-image-texture
description: 이미지의 잔질감과 미세 명암을 수치로 측정하거나, 원화·배경·빌보드·스프라이트의 질감을 기준작 및 수정 전후와 비교할 때 사용한다. 액션 카드 발밑 검사와 일반 이미지의 부분 영역 검사를 지원한다.
---

# 이미지 질감 측정

문서 버전: main

원본과 기준작의 용도, 재질, 표시 크기부터 확인한다. 스킬 링크의 실제 경로를 기준으로 slime-workflow 루트에서 가상환경의 Pillow와 NumPy를 사용한다. 이미지 생성이나 원장 쓰기 없이 JSON을 표준 출력으로 받는다.

## 실행

```sh
tool=skills/shared/slime-image-texture/scripts/measure.py
.venv/bin/python "$tool" --reference 기준.png 수정전.png 수정후.png
.venv/bin/python "$tool" --area 0.2 0.4 0.8 0.9 --min-alpha 128 그림.png
.venv/bin/python "$tool" --action --reference baseline/field/rope-bank/rope-bank-battleaction-main.png baseline/field/jaeul-road/jaeul-road-battleaction-main.png
```

- 기본값은 전체 영역의 가로·세로 이웃 쌍이다. 방향성이 강하면 `--direction horizontal` 또는 `--direction vertical`을 각각 실행한다. 가로 이웃은 세로 줄무늬에 민감하다.
- `--area`는 왼쪽, 위, 오른쪽, 아래 순으로 0~1 비율이다. 오른쪽·아래 경계를 제외한다. EXIF 회전 적용 후 최소 3×2 픽셀이 필요하다. 애니메이션은 같은 동작의 정지 프레임을 준비한다.
- 두 픽셀의 알파가 모두 최소값 이상인 쌍만 계산한다. 기본값 255, 허용 범위 1~255다. 빈 구간은 null이며 전체에 유효한 쌍이 없으면 실패한다.
- `--action`은 가로 20~80%, 세로 61~84%의 세로 이웃만 본다. 흙은 달돌밭, 풀은 줄둑을 우선 참고한다. 등록된 배경 전체를 볼 때는 [액션 카드 질감 비교표](../../../docs/tools/battlefield-backgrounds.md#액션-카드-배경-질감-검수)를 사용한다.

## 해석

파일명·해상도·측정 영역·방향·알파와 함께 평균 밝기 차이(mean), 95백분위(p95), 왼쪽·중앙·오른쪽 평균(zones), 유효 쌍 수(pairs)를 보고한다. delta_mean은 대상 평균에서 기준 평균을 뺀 값이다. 밝기 차이는 0~255이고 색상만 다른 같은 밝기의 무늬는 검출하지 못한다.

same_size가 거짓이거나 재질·구도·투명 범위가 다르면 직접 비교의 한계를 명시한다. 그림자 경계, 줄눈, 인물 윤곽과 반복되는 잔질감을 원본에서 구분한다. 값 하나로 화풍 일치나 채택을 판정하지 않는다.

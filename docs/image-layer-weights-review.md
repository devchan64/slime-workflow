# 이미지 레이어 분리 모델 가중치 조사 이력

2026-12-17에 GitHub와 Hugging Face에서 Qwen-Image-Layered 대체 후보의 공개 가중치를 조사했다. 두 모델 모두 조사 당시 다운로드 가능한 가중치와 공개 일정을 확인하지 못했다.

## PixelART

- [논문](https://arxiv.org/abs/2609.22789) 제목과 번호, 저자명으로 GitHub를 검색했다. [연구 목록](https://github.com/layergrab/awesome-image-layer-decomposition)에서 논문을 확인했으나 공식 구현이나 B·L·H 가중치는 찾지 못했다.
- [Hugging Face 논문 페이지](https://huggingface.co/papers/2609.22789)에 연결된 모델은 0개였다. 이름으로 검색한 모델 203개와 Spaces 105개 중 해당 연구의 배포본으로 식별한 항목은 없었다.

## LayersAsFrames

- [프로젝트 페이지](https://manushree635.github.io/LayersAsFrames/)에는 코드 공개 예고만 있었다. [소개 페이지 저장소](https://github.com/manushree635/LayersAsFrames)에는 가중치 링크가 없었고 [동명 저장소](https://github.com/mvasu6/LayersAsFrames)는 비어 있었다.
- Hugging Face에서 LayersAsFrames와 공백·하이픈·밑줄 표기를 검색한 결과 모델과 Spaces 모두 0개였다. [논문](https://arxiv.org/abs/2612.06004)에 [연결된 모델](https://huggingface.co/api/models?filter=arxiv:2612.06004)도 없었으며 Wan 2.2와 LTX-2.5용 레이어 분리 LoRA를 찾지 못했다.

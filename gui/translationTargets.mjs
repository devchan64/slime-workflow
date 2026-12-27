export const translationTarget = Object.freeze({
  english: 'en',
  simplifiedChinese: 'zh-CN',
});

const targetLabels = new Map([
  [translationTarget.english, '영어'],
  [translationTarget.simplifiedChinese, '중국어 간체'],
]);

// 미지원 언어는 추가 설정에 원본 값을 남기고 자동 복원하지 않는다.
export function translationTargetLabel(code) {
  return targetLabels.get(code);
}

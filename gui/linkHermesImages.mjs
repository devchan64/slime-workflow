// 대화 본문의 허용된 이미지 경로만 링크로 변환한다. 코드와 기존 링크는 그대로 둔다.
const imagePath = /\/management\/assistant\/hermes-image\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}/g;

// MEDIA 지시문은 한 줄 전체가 로컬 미디어 경로인 경우에만 처리한다.
export function mediaParts(text) {
  return text.split(/^[ \t]*MEDIA:[ \t]*(\/[^\r\n]*?\.(?:png|jpe?g|webp|gif|avif|mp4|webm|mp3|wav|ogg|m4a))[ \t]*$/gim);
}

export default function linkHermesImages() {
  return tree => {
    function visit(node) {
      if (!node.children || ['a', 'code', 'pre'].includes(node.tagName)) return;
      node.children = node.children.flatMap(child => {
        if (child.type !== 'text') { visit(child); return [child]; }
        return mediaParts(child.value).flatMap((value,index) => {
          if (index % 2) return [{type:'element',tagName:'a',properties:{},data:{mediaPath:value},children:[]}];
          return linkImageText(value);
        });
      });
    }
    visit(tree);
  };
}

function linkImageText(value) {
  const output = [];
  let start = 0;
  for (const match of value.matchAll(imagePath)) {
    const before = value[match.index - 1] || '';
    const after = value[match.index + match[0].length] || '';
    if ((before && !/[\s:：([（]/u.test(before)) || (after && !/[\s.,!?;:，。！？、)）\]]/u.test(after))) continue;
    if (match.index > start) output.push({type:'text', value:value.slice(start, match.index)});
    output.push({type:'element', tagName:'a', properties:{href:match[0]}, children:[{type:'text', value:match[0]}]});
    start = match.index + match[0].length;
  }
  if (start < value.length) output.push({type:'text', value:value.slice(start)});
  return output;
}

// 대화 본문의 허용된 이미지 경로만 링크로 변환한다. 코드와 기존 링크는 그대로 둔다.
const imagePath = /\/management\/assistant\/hermes-image\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}/g;

export default function linkHermesImages() {
  return tree => {
    function visit(node) {
      if (!node.children || ['a', 'code', 'pre'].includes(node.tagName)) return;
      node.children = node.children.flatMap(child => {
        if (child.type !== 'text') { visit(child); return [child]; }
        const output = [];
        let start = 0;
        for (const match of child.value.matchAll(imagePath)) {
          const before = child.value[match.index - 1] || '';
          const after = child.value[match.index + match[0].length] || '';
          if ((before && !/[\s:：([（]/u.test(before)) || (after && !/[\s.,!?;:，。！？、)）\]]/u.test(after))) continue;
          if (match.index > start) output.push({type:'text', value:child.value.slice(start, match.index)});
          output.push({type:'element', tagName:'a', properties:{href:match[0]}, children:[{type:'text', value:match[0]}]});
          start = match.index + match[0].length;
        }
        if (!output.length) return [child];
        if (start < child.value.length) output.push({type:'text', value:child.value.slice(start)});
        return output;
      });
    }
    visit(tree);
  };
}

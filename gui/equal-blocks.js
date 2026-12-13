// The guide loads this same file as a classic script so local file links work.
(() => {
  const selector = '.ui-option-grid';
  const groups = new Set();

  function layout(group) {
    group.setAttribute('data-measuring', '');
    const blocks = Array.from(group.children).filter(block => block.getClientRects().length);
    const width = Math.ceil(Math.max(0, ...blocks.map(block => block.getBoundingClientRect().width)));
    group.removeAttribute('data-measuring');
    if (!width) return;
    group.style.setProperty('--block-width', width + 'px');

    const columns = getComputedStyle(group).gridTemplateColumns.split(' ').filter(track => track !== '0px').length;
    blocks.forEach((block, i) => {
      const edges = [];
      if (i >= columns) edges.push('top');
      if (i % columns) edges.push('left');
      const last = blocks.length - 1;
      if (i + columns > last && Math.floor(i / columns) < Math.floor(last / columns)) edges.push('bottom');
      if (i === last && (i + 1) % columns) edges.push('right');
      block.dataset.edges = edges.join(' ');
    });
  }

  const resize = new ResizeObserver(entries => entries.forEach(entry => layout(entry.target)));
  function register(group) {
    if (groups.has(group)) return;
    groups.add(group);
    resize.observe(group);
    layout(group);
  }

  document.querySelectorAll(selector).forEach(register);
  new MutationObserver(records => {
    const changed = new Set();
    for (const record of records) {
      // Numeric controls resize as their display precision changes.
      if (record.attributeName === 'style' && !record.target.matches('.number-control,input[type=number]')) continue;
      const parent = record.target.parentElement;
      const group = (record.target.closest?.(selector) || parent?.closest(selector));
      if (group) changed.add(group);
      for (const node of record.addedNodes) {
        if (node.matches?.(selector)) register(node);
        node.querySelectorAll?.(selector).forEach(register);
      }
    }
    for (const group of groups) {
      if (!group.isConnected) {
        groups.delete(group);
        resize.unobserve(group);
      }
    }
    changed.forEach(group => { if (group.isConnected) layout(group); });
  }).observe(document.documentElement, {subtree:true, childList:true, characterData:true, attributes:true, attributeFilter:['hidden','style']});
  document.fonts.addEventListener('loadingdone', () => groups.forEach(layout));
})();

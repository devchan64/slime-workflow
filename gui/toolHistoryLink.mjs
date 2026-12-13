// 도구 탐색에서 실제 이력 전용 화면이 있는 생성기의 경로만 제공한다.
export function toolHistoryLink(id, session = '') {
  let path, params = new URLSearchParams();
  const image = /^minimax-h3-(character|expression|prop|vegetation|billboard|seamless|building|mannequin|image)-generator$/.exec(id);
  if (image) {
    path = '/management/frame/minimax-h3-image-history/';
    if (image[1] !== 'image') params.set('form', image[1]);
  } else if (id === 'minimax-h3-i2v-generator' || id === 'minimax-h3-ref2va-generator') {
    path = '/management/frame/minimax-h3-video-history/';
    params.set('service', id.replace(/-generator$/, ''));
  } else if (id === 'sfx-dasheng-audiogen' || id === 'music-heartmula') {
    path = '/management/frame/audio-history/';
    params.set('service', id);
  } else if (id === 'kimodo-generator') path = '/management/frame/kimodo-history/';
  else if (id === 'dwpose-generator') path = '/management/frame/dwpose-history/';
  else if (id === 'qwen-image-layered-generator') {
    path = '/management/frame/qwen-image-layered-generator/';
    params.set('view', 'history');
  } else return '';
  if (session) params.set('session', session);
  return path + (params.size ? '?' + params : '');
}

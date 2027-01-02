import React, { useEffect, useRef, useState } from 'react';
import { createStudioRenderer } from './SceneRenderer.mjs';

// A는 별도 장면에 그리되 입력과 카메라는 B 한 곳에서만 처리한다.
export function ReviewCompare({ reference, current, session, stages, settings, section, position }) {
  const canvas = useRef(null);
  const [renderer, setRenderer] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let closed = false, scene, unsubscribe;
    setError('');
    setRenderer(null);
    createStudioRenderer(canvas.current, { ...reference, model: reference.sourceModel, tracks: null },
      stages, () => {}, () => {}).then(result => {
      if (closed) return result.dispose();
      scene = result;
      unsubscribe = session.watchCamera(() => scene.setStudioCamera(...session.readStudioCamera()));
      setRenderer(scene);
    }).catch(reason => { if (!closed) setError(reason.message); });
    return () => {
      closed = true;
      unsubscribe?.();
      scene?.dispose();
    };
  }, [reference, session, stages]);
  useEffect(() => {
    renderer?.showStudioFrame(0, { ...settings, section, handles: false, inspectPoint: false,
      skeletonOnly: false, dividerPercent: 0, gazeAnchor: undefined });
  }, [renderer, settings, section]);
  return <>
    <canvas ref={canvas} aria-label={'기준 검수본 ' + reference.reviewId} className="review-reference"
      style={{ clipPath: 'inset(0 ' + (100 - position) + '% 0 0)', visibility: renderer ? 'visible' : 'hidden' }} />
    {renderer ? <>
      {position > 0 && <span style={{left:'2%',top:'2%'}}>A · {reference.reviewId}</span>}
      {position < 100 && <span style={{right:'2%',top:'2%'}}>B · {current}</span>}
      {position > 0 && position < 100 &&
        <div className="studio-divider" aria-hidden="true" style={{left:position + '%'}} />}
    </> : <span role="status">{error || '기준 검수본 준비 중…'}</span>}
  </>;
}

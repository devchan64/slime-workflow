import React, {useEffect, useRef, useState} from 'react';
import {wallScene} from './billboardWall.mjs';

function paintPair(canvas, scene, shadowsOnly) {
  const ctx = canvas.getContext('2d');
  const {models, seam, size} = scene;
  ctx.save();
  // 어두운 관리 화면에서도 접지 경계와 옅은 이음새를 구분한다.
  ctx.fillStyle = '#eeeade';
  ctx.fillRect(0,0,canvas.width,canvas.height);
  ctx.translate(canvas.width/2,canvas.height*.6);
  const scale = canvas.width/(size.width*5);
  ctx.scale(scale,scale);
  ctx.translate(-seam.x,-seam.y);
  const layers = models.flatMap(model=>model.layers);
  if (!shadowsOnly) layers.push(...models);
  for (const layer of layers.sort((a,b)=>a.depth-b.depth)) {
    ctx.save();
    if (layer.points) {
      ctx.beginPath();
      for (const p of layer.points) ctx.lineTo(p.x,p.y);
      ctx.fillStyle = '#'+layer.color.toString(16).padStart(6,'0');
      ctx.globalAlpha = layer.alpha;
      ctx.fill();
    } else {
      ctx.translate(layer.left,layer.top);
      if (layer.flipX) {
        ctx.translate(layer.width,0);
        ctx.scale(-1,1);
      }
      ctx.drawImage(layer.image,0,0,layer.width,layer.height);
    }
    ctx.restore();
  }
  ctx.restore();
}

export default function BillboardWallReview({result,assets,values,profile}) {
  const [index,setIndex] = useState(0);
  const [rotation,setRotation] = useState(0);
  const [error,setError] = useState('');
  const body = useRef(null), shadow = useRef(null);
  const {joins,issueCount} = result.wallReview;
  const join = joins[index];
  useEffect(()=>{
    if (!join) return;
    try {
      const scene = wallScene(assets.renderer,values,profile,result.surfaces[join.map],join,rotation,assets.image);
      paintPair(body.current,scene,false);
      paintPair(shadow.current,scene,true);
      setError('');
    } catch {
      setError('연결부 미리보기를 생성하지 못했습니다. 필드 번들과 원본을 확인하세요.');
    }
  },[assets,values,profile,result,join,rotation]);
  if (!join) return <p>돌담 연결 배치 없음 · 이음새 미검증</p>;
  const bends = joins.filter(j=>j.turn).length;
  const d = join.directions[rotation];
  return <fieldset>
    <legend>돌담 이음새 · 직선 {joins.length-bends}쌍 · 곡선 {bends}쌍 · 확인 필요 {issueCount}쌍</legend>
    <label>연결부 <select value={index} onChange={e=>setIndex(Number(e.target.value))}>
      {joins.map((j,i)=><option key={i} value={i}>
        {j.turn?'곡선':'직선'} · {j.map} · {j.leftId} → {j.rightId}
      </option>)}
    </select></label>
    <div>{join.directions.map(item=><button type="button" key={item.rotation}
      aria-pressed={item.rotation===rotation} onClick={()=>setRotation(item.rotation)}>
      {item.rotation*90}° {item.overlapSamples && item.seamOpacity && !item.lostPoints.length?'':'· 확인 필요'}
    </button>)}</div>
    <p>단면 겹침 {d.overlapSamples}/20 · 이음새 최소 불투명도 {(d.seamOpacity*100).toFixed(2)}% ·
      접지 손실 {d.lostPoints.length}/{d.sampleCount} {d.lostPoints.length ? ' · 점 번호 '+d.lostPoints.join(', ') : ''}</p>
    {error && <p role="alert">{error}</p>}
    <div hidden={!!error}>
      <canvas ref={body} width={480} height={260} style={{maxWidth:'100%'}} aria-label="돌담 연결부 합성"/>
      <canvas ref={shadow} width={480} height={260} style={{maxWidth:'100%'}} aria-label="돌담 연결부 그림자 단독"/>
    </div>
    <p>아래 개별 배치 검수는 직선 PNG 기준입니다. 곡선은 이 연결부에서 확인하세요.</p>
  </fieldset>;
}

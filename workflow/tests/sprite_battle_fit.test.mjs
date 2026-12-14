import test from 'node:test';
import assert from 'node:assert/strict';
import {fitBattlePreview} from '../../gui/battlePreviewFit.mjs';

const idle = {rect:{width:80,height:100},anchor:{x:40,y:90}};
const actor = {x:180,mirror:false,travel:[-5,110],sheets:[{frames:[idle],scale:1}]};

test('기본 장면은 배율과 바닥선, 위치를 유지한다',()=>{
  assert.deepEqual(fitBattlePreview([actor],720,360,230),{scale:1,ground:230,positions:[180]});
});

test('대형 공격과 피격의 모든 모서리가 반전과 프레임 밖 앵커에서도 여백 안에 남는다',()=>{
  const large = {rect:{width:340,height:360},anchor:{x:-16,y:285}};
  const sheets = [...actor.sheets,{frames:[idle,large],scale:1.6}];
  const pair = [{...actor,sheets},{...actor,sheets,x:540,mirror:true,travel:[-20,35]}];
  const fit = fitBattlePreview(pair,720,360,230);
  assert.ok(fit.scale>0 && fit.scale<1);
  pair.forEach(({travel,sheets,mirror},i)=>{
    for(const {frames,scale} of sheets)for(const {rect,anchor} of frames){
      for(const dx of travel)for(const x of [0,rect.width]){
        const px = fit.positions[i]+(dx+(mirror?-1:1)*(x-anchor.x)*scale)*fit.scale;
        assert.ok(px>=12-1e-8 && px<=708+1e-8);
      }
      for(const y of [0,rect.height]){
        const py = fit.ground+(y-anchor.y)*scale*fit.scale;
        assert.ok(py>=12-1e-8 && py<=348+1e-8);
      }
    }
  });
});

test('머리 위 공간만 부족하면 배율을 유지하고 바닥선을 낮춘다',()=>{
  const tall = {...idle,rect:{width:80,height:300},anchor:{x:40,y:280}};
  const fit = fitBattlePreview([{...actor,sheets:[{frames:[tall],scale:1}]}],720,360,230);
  assert.equal(fit.ground,292);
  assert.equal(fit.scale,1);
});

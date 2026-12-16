import test from 'node:test';
import assert from 'node:assert/strict';
import {panelSizes,submitOnEnter} from '../../gui/projectChatControls.mjs';

test('양쪽 패널을 크게 열어도 대화 영역을 남긴다',()=>{
  for(const viewport of [1000,1024,1440,1920]){
    const both=panelSizes(viewport,false,true,600,1200);
    assert.ok(both.sidebar>=200 && both.sidebar<=600);
    assert.ok(both.width>=260 && both.width<=1200);
    assert.ok(viewport-both.sidebar-8-both.width>=320);
    assert.ok(panelSizes(viewport,true,true,600,1200).width>=both.width);
  }
});
test('작은 화면에서는 오른쪽 패널이 화면을 넘지 않는다',()=>{
  for(const viewport of [240,360,700,999]){
    const {width,min,max}=panelSizes(viewport,true,true,288,1200);
    assert.ok(width<=viewport && width>=min && width<=max);
  }
  assert.equal(panelSizes(1440,false,false,328,480).sidebar,328);
});
test('Enter로 전송하고 줄바꿈과 한글 조합은 보존한다',()=>{
  const enter={key:'Enter',nativeEvent:{}};
  assert.ok(submitOnEnter(enter));
  assert.ok(submitOnEnter({...enter,ctrlKey:true}));
  for(const changes of [{shiftKey:true},{altKey:true},{key:'a'},{nativeEvent:{isComposing:true}},{nativeEvent:{keyCode:229}}]){
    assert.equal(submitOnEnter({...enter,...changes}),false);
  }
});

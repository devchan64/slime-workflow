import { sheetChange } from '../../gui/spriteSheetIds.mjs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

test('스프라이트 검색 재시도는 사라질 버튼의 초점을 검색 입력으로 돌린다',()=>{
  const source=readFileSync(new URL('../../gui/SpriteSheetEditor.jsx',import.meta.url),'utf8');
  const match=source.match(/onClick=\{(event=>\{if\(document\.activeElement===event\.currentTarget\)searchRef\.current\?\.focus\(\);setSearchBusy\(true\);setError\(""\);setRequest\(\{\.\.\.request\}\);\})\}>이전 조건으로 다시 검색/);
  assert.ok(match);
  for(const focused of [true,false]){
    const button={},other={},document={activeElement:focused?button:other};let moved=false,busy=false,error='오류',requestValue;
    const context=vm.createContext({document,searchRef:{current:{focus(){moved=true;}}},setSearchBusy:value=>busy=value,setError:value=>error=value,setRequest:value=>requestValue=value,request:{source:'assets',query:'rest'}});
    vm.runInContext('('+match[1]+')',context)({currentTarget:button});
    assert.equal(moved,focused);assert.equal(busy,true);assert.equal(error,'');assert.equal(requestValue.query,'rest');
  }
});

test('명시적 시트 선택은 다른 곳으로 이동한 초점을 빼앗지 않는다',()=>{
  const source=readFileSync(new URL('../../gui/SpriteSheetEditor.jsx',import.meta.url),'utf8');
  const start=source.indexOf('  useEffect(()=>{\n    if(focusFrom &&'),end=source.indexOf('\n  useEffect(()=>{',start+1);
  assert.ok(start>=0 && end>start);
  for(const state of ['origin','body','other','automatic']){
    const body={},origin={},document={body,activeElement:state==='body'?body:state==='other'?{}:origin};let focused=false,scrolled=false;
    const context=vm.createContext({document,focusFrom:state==='automatic'?null:origin,region:{current:{focus(){focused=true;},scrollIntoView(){scrolled=true;}}},useEffect:fn=>fn()});
    vm.runInContext(source.slice(start,end),context);
    assert.equal(focused,state==='origin'||state==='body');assert.equal(scrolled,focused);
  }
});

test('같은 원본 재검색은 이전 결과를 유지하고 원본이 바뀌면 비운다',()=>{
  const sourceText=readFileSync(new URL('../../gui/SpriteSheetEditor.jsx',import.meta.url),'utf8');
  const start=sourceText.indexOf('  function applyChange(change){'),end=sourceText.indexOf('\n  function requestChange(',start);
  for(const nextCategory of ['character','effect','baseline']){
    let items=['이전 결과'],busy=false,request;
    const context=vm.createContext({sheetChange,category:'character',selected:'',setResultsOpen:()=>{},setItems:value=>items=value,setCategory:()=>{},setSearchBusy:value=>busy=value,setError:()=>{},setLinkNotice:()=>{},select:()=>{},setRequest:value=>request=value});
    vm.runInContext(sourceText.slice(start,end)+'\nthis.applyChange=applyChange;',context);
    context.applyChange({kind:'search',category:nextCategory,query:'rest'});
    assert.equal(items===null,nextCategory!=='character');assert.equal(busy,true);assert.equal(request.category,nextCategory);
  }
});

test('연결 후보를 직접 선택하면 원본 선택 안내를 해제한다',()=>{
  const sourceText=readFileSync(new URL('../../gui/SpriteSheetEditor.jsx',import.meta.url),'utf8');
  const start=sourceText.indexOf('  function applyChange(change){'),end=sourceText.indexOf('\n  function requestChange(',start);
  let notice='원본 선택', chosen='';
  const context=vm.createContext({sheetChange,source:'assets',selected:'',setResultsOpen:()=>{},document:{activeElement:{}},selectionFocus:{current:null},setLinkNotice:value=>notice=value,select:value=>chosen=value});
  vm.runInContext(sourceText.slice(start,end)+'\nthis.applyChange=applyChange;',context);
  context.applyChange({kind:'select',path:'candidate.png'});
  assert.equal(notice,'');
  assert.equal(chosen.path,'candidate.png');assert.equal(chosen.source,'assets');
});

test('검색 초기화와 분류 변경은 편집 원본을 보존하고 다른 시트 선택만 확인한다',()=>{
  const source=readFileSync(new URL('../../gui/SpriteSheetEditor.jsx',import.meta.url),'utf8');
  const start=source.indexOf('  function applyChange(change){'),end=source.indexOf('\n  function search(nextCategory)',start);
  const trigger={},state={selection:{path:'aura.png',source:'assets'},category:'effect',query:'aura',selected:'aura.png',resultsOpen:true};
  const context=vm.createContext({sheetChange,...state,document:{activeElement:trigger},changeTrigger:{current:null},
    searchRef:{current:{focus(){state.focused=true;}}},setPendingChange:change=>state.pending=change,
    select:path=>state.selected=path,setQuery:value=>state.query=value,setRequest:value=>state.request=value,
    setItems:()=>{},setCategory:value=>state.category=value,setResultsOpen:open=>state.resultsOpen=open,setSearchBusy:()=>{},setError:()=>{},setLinkNotice:()=>{}});
  vm.runInContext(source.slice(start,end),context);
  context.requestChange({kind:'search',category:'effect',query:'',reset:true});
  assert.equal(state.pending,undefined);
  assert.equal(state.resultsOpen,true);
  assert.equal(state.selected,'aura.png');
  assert.equal(state.query,'');
  assert.equal(state.request.category,'effect');
  assert.equal(state.request.query,'');
  assert.equal(state.focused,true);
  context.requestChange({kind:'search',category:'baseline',query:'walk'});
  assert.equal(state.request.category,'baseline');
  assert.equal(state.selected,'aura.png');
  assert.equal(state.pending,undefined);
  context.requestChange({kind:'select',path:'walk.png'});
  assert.equal(state.resultsOpen,false);
  assert.equal(state.pending.path,'walk.png');
  assert.equal(state.selected,'aura.png');
});

test('같은 몬스터의 두 공격 시트는 제목이 다르고 일반 파일명은 유지한다',async()=>{
  const {sheetTitle}=await import('../../gui/spriteSourceLink.mjs');
  assert.equal(sheetTitle('assets/sprites/monsters/registered/field-rabbit/attack-v1/sheet.png'),'field-rabbit · 공격 v1 · 등록본');
  assert.equal(sheetTitle('assets/sprites/monsters/attack-v1/field-rabbit/attack-v1.png'),'field-rabbit · 공격 v1 · 기존본');
  assert.equal(sheetTitle('walk.png'),'walk.png');
});

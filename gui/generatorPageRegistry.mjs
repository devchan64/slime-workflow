/** 공통 페이지 식별 정보. 이 등록은 기능 구현·전환 완료를 의미하지 않는다. */
import {minimaxProfiles} from './minimaxProfiles.mjs';
export const generatorPages=Object.freeze({
  'asset-editor':Object.freeze({title:'공용 빌보드 에셋 관리',changelog:'asset-editor'}),
  ...Object.fromEntries(Object.entries(minimaxProfiles).map(([name,{label}]) => [
    'minimax-h3-'+name, Object.freeze({title: 'MiniMax H3 '+label+' 생성', changelog: 'minimax-h3-'+name+'-generator'})
  ])),
  'qwen-image-layered':Object.freeze({title:'Qwen 이미지 레이어 분리',changelog:'qwen-image-layered-generator'}),
  'see-through':Object.freeze({title:'See-through 캐릭터 레이어 분리',changelog:'see-through-generator'}),
  dwpose:Object.freeze({title:'DWPose 이미지 추출',changelog:'dwpose-generator'}),
  kimodo:Object.freeze({title:'Kimodo 모션 생성기',changelog:'kimodo-generator'}),
  'minimax-h3-i2v':Object.freeze({title:'MiniMax H3 FL2VA 영상 생성 · 첫 프레임 모드',changelog:'minimax-h3-i2v-generator'}),
  'minimax-h3-ref2va':Object.freeze({title:'MiniMax H3 영상 편집',changelog:'minimax-h3-ref2va-generator'}),
  'minimax-h3-mannequin':Object.freeze({title:'MiniMax H3 마네킨 이미지 생성',changelog:'minimax-h3-mannequin-generator'}),
  'minimax-h3-building':Object.freeze({title:'MiniMax H3 건물 이미지 생성',changelog:'minimax-h3-building-generator'}),
  'minimax-h3-image':Object.freeze({title:'MiniMax H3 이미지 생성',changelog:'minimax-h3-image-generator'}),
});
export function generatorPageIdentity(service){
  if(!Object.hasOwn(generatorPages,service)) throw new Error(`등록되지 않은 생성기 페이지: ${service}`);
  return generatorPages[service];
}

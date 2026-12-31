/** 공통 페이지 식별 정보. 이 등록은 기능 구현·전환 완료를 의미하지 않는다. */
import {minimaxProfiles} from './minimaxProfiles.mjs';
export const generatorPages=Object.freeze({
  'music-minimax':Object.freeze({title:'MiniMax Music 3 음악 생성',changelog:'music-minimax'}),
  'asset-editor':Object.freeze({title:'빌보드 에셋 관리',changelog:'asset-editor'}),
  ...Object.fromEntries(Object.entries(minimaxProfiles).map(([name,{label}]) => [
    'minimax-h3-'+name, Object.freeze({title: 'MiniMax H3 '+label+' 생성', changelog: 'minimax-h3-'+name+'-generator'})
  ])),
  dwpose:Object.freeze({title:'DWPose 이미지 추출',changelog:'dwpose-generator'}),
  'modeling-studio':Object.freeze({title:'3D 모델링 스튜디오',changelog:'modeling-studio'}),
  animationgpt:Object.freeze({title:'AnimationGPT 모션 생성기',changelog:'animationgpt-generator'}),
  kimodo:Object.freeze({title:'Kimodo 모션 생성기',changelog:'kimodo-generator'}),
  'minimax-h3-i2v':Object.freeze({title:'MiniMax H3 영상 생성 · FL2VA 프레임 지정 / Ref2VA 원화 참조',changelog:'minimax-h3-i2v-generator'}),
  'minimax-h3-ref2va':Object.freeze({title:'MiniMax H3 영상 편집',changelog:'minimax-h3-ref2va-generator'}),
  'minimax-h3-mannequin':Object.freeze({title:'MiniMax H3 마네킨 이미지 생성',changelog:'minimax-h3-mannequin-generator'}),
  'minimax-h3-building':Object.freeze({title:'MiniMax H3 건물 이미지 생성',changelog:'minimax-h3-building-generator'}),
  'minimax-h3-image':Object.freeze({title:'MiniMax H3 이미지 생성',changelog:'minimax-h3-image-generator'}),
});
export function generatorPageIdentity(service){
  if(!Object.hasOwn(generatorPages,service)) throw new Error(`등록되지 않은 생성기 페이지: ${service}`);
  return generatorPages[service];
}

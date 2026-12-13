import React,{useState} from 'react';

function MediaThumbnail({item}){const [failed,setFailed]=useState(!item.src),[fallback,setFallback]=useState(false);const thumbnail=/^\/management\/assistant\/(?:animate-input\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}\/motion|vace-input\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}\/(?:pose_video|edit_video|edit_mask))$/.test(item.src) ? item.src+'-thumbnail' : /^\/management\/assistant\/fun-pose\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(item.src) ? item.src.replace('/fun-pose/','/fun-pose-thumbnail/') : '';return <figure>{failed ? <span role="status">미리보기를 불러올 수 없습니다.</span> : item.type==='image' || fallback ? <img src={fallback ? thumbnail : item.src} alt={item.label} onError={()=>setFailed(true)}/> : <video src={item.src} controls preload="metadata" muted playsInline aria-label={item.label} onError={()=>thumbnail ? setFallback(true) : setFailed(true)}/>}<figcaption>{item.label}</figcaption></figure>;}

import {historyInputAdditionalSettings,historyInputDetails,historyInputSummary,isTranslationCheckTerms,historyImageSource,historyVideoSource} from './historyInputSummary.mjs';

/** 저장 입력은 읽기 전용으로 표시하고 첨부 데이터는 미디어 미리보기로 표시한다. */
export default function HistoryInputPreview({request,service,jobId}){
  const summary=historyInputSummary(request,service);
  const prompts=[['user_prompt','사용자 프롬프트'],['prompt',service==='music-heartmula' ? '음악 태그' : service==='sfx-dasheng-audiogen' ? '효과음 설명' : '프롬프트'],['negative_prompt','부정 프롬프트'],['translation_source_ko','번역 원문'],...(service==='prompt-translation' ? [['text','한국어 원문']] : [])].filter(([key])=>typeof request[key]==='string' && request[key].trim());
  const additional=historyInputAdditionalSettings(request,service);
  const media=[];
  if(Array.isArray(request.images))request.images.forEach((value,index)=>{if(typeof value==='string' && value)media.push({label:`참조 이미지 ${index+1}`,src:historyImageSource(value),type:'image'});});
  for(const [key,label] of [['edit_video','원본 영상'],['driving_video','동작 영상'],['pose_video','포즈 영상'],['edit_mask','마스크 영상']]){
    const value=request[key];
    if(typeof value!=='string' || !value)continue;
    const ref2vaPreview=service==='minimax-h3-ref2va' && key==='edit_video' && /^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(jobId || '') ? `/management/assistant/minimax-h3-ref2va-input/${jobId}/preview` : '';
    const src=ref2vaPreview || historyVideoSource(value);
    media.push({label,src,type:'video'});
  }
  return <><strong>저장된 입력</strong>{summary.length>0 && <p>{summary.join(' · ')}</p>}{prompts.map(([key,label])=><div key={key}><strong>{label}</strong><pre>{request[key]}</pre></div>)}{service==='prompt-translation' && ['en','zh-CN'].includes(request.target_language) && <p>목표 언어 · {request.target_language==='en' ? '영어' : '중국어 간체'}</p>}{service==='prompt-translation' && Array.isArray(request.glossary) && request.glossary.every(term=>term && typeof term.source==='string' && typeof term.target==='string') && <section aria-label="사용자가 지정한 용어"><strong>사용자가 지정한 용어</strong>{request.glossary.length ? <ul>{request.glossary.map((term,index)=><li key={index}>{term.source} → {term.target}</li>)}</ul> : <p>지정한 용어 없음</p>}</section>}{service==='prompt-translation' && isTranslationCheckTerms(request.check_terms) && <section aria-label="번역 검사 용어"><strong>번역 검사 용어</strong>{request.check_terms.length ? <ul>{request.check_terms.map((term,index)=><li key={index}>{term.source} → {term.target} · 출처: {term.source_ref}</li>)}</ul> : <p>검사 용어 없음</p>}</section>}{service==='prompt-translation' && typeof request.model_id==='string' && request.model_id.trim() && <p>번역 모델 · {request.model_id}</p>}{service==='music-heartmula' && typeof request.lyrics==='string' && <section aria-label="가사·구간 태그"><strong>가사·구간 태그</strong>{request.lyrics.trim() ? <pre>{request.lyrics}</pre> : <p>입력된 가사 없음</p>}</section>}{service==='sfx-dasheng-audiogen' && typeof request.loop_request==='boolean' && <p>반복 구조 · {request.loop_request ? '요청' : '없음'}</p>}{media.length>0 && <div className="history-input-media" aria-label="입력 미디어">{media.map(item=><MediaThumbnail key={item.label} item={item}/>)}</div>}{Object.keys(additional).length>0 && <section aria-label="추가 입력 설정"><strong>추가 입력 설정</strong><pre>{historyInputDetails(additional)}</pre></section>}</>;
}

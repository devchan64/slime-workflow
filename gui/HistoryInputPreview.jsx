import React,{useEffect,useState} from 'react';
import CopyTextButton from './CopyTextButton.jsx';
import GalleryIconButton from './GalleryIconButton.jsx';
import PromptWordCount from './PromptWordCount.jsx';
import {layeredHistoryInputFields} from './historyInputSummary.mjs';

const layeredReferenceMessages={
  'not-recorded':'첨부 기록이 없습니다.',
  missing:'저장된 PNG 파일이 없습니다.',
  unverified:'저장된 PNG의 무결성을 확인할 수 없습니다.'
};

function VerifiedHistoryImage({imageBase64,imageLabel}){
  const [imageUrl,setImageUrl]=useState('');
  const [imageFailed,setImageFailed]=useState(false);
  useEffect(()=>{
    let objectUrl;
    try{
      const imageBytes=Uint8Array.from(atob(imageBase64),character=>character.charCodeAt(0));
      objectUrl=URL.createObjectURL(new Blob([imageBytes],{type:'image/png'}));
      setImageUrl(objectUrl);
    }catch{setImageFailed(true);}
    return ()=>{if(objectUrl)URL.revokeObjectURL(objectUrl);};
  },[imageBase64]);
  if(imageFailed)return <p role="status">PNG 미리보기를 불러올 수 없습니다. 입력을 접고 다시 조회하세요.</p>;
  if(!imageUrl)return <p role="status">미리보기를 준비하고 있습니다.</p>;
  return <><img src={imageUrl} alt={imageLabel} onError={()=>setImageFailed(true)}/><GalleryIconButton icon="open" label="원본 PNG 새 탭에서 열기" onClick={()=>window.open(imageUrl,'_blank','noopener,noreferrer')}/></>;
}

function HistoryInputFields({fieldRows}){
  return <dl>{fieldRows.map(([fieldLabel,fieldValue])=><div key={fieldLabel}><dt>{fieldLabel}</dt><dd>{fieldValue}</dd></div>)}</dl>;
}

function LayeredHistoryInputPreview({request}){
  const {summary,settings}=layeredHistoryInputFields(request);
  const savedPrompt=typeof request.prompt==='string' && request.prompt.trim() ? request.prompt : '';
  const imageLabel='참조 이미지 1';
  const imageBase64=request.reference_status==='verified' && Array.isArray(request.images) && request.images.length===1 && typeof request.images[0]==='string' && request.images[0].startsWith('iVBORw0KGgo') ? request.images[0] : '';
  return <div className="history-input-review"><h4>저장된 입력</h4><HistoryInputFields fieldRows={summary}/>
    <section aria-label="프롬프트"><h5>프롬프트</h5>{savedPrompt ? <details open>
      <summary><PromptWordCount text={savedPrompt} label="사용자 원문"/></summary>
      <div className="history-input-prompt-body"><p className="fun-review-prompt">{savedPrompt}</p><CopyTextButton value={savedPrompt} label="프롬프트 원문 복사"/></div>
    </details> : <p>프롬프트 기록 없음</p>}</section>
    <section aria-label="입력 미디어"><h5>입력 미디어</h5><div className="history-input-media"><figure><figcaption>{imageLabel}</figcaption>
      {imageBase64 ? <VerifiedHistoryImage imageBase64={imageBase64} imageLabel={imageLabel}/> : <p>{Object.hasOwn(layeredReferenceMessages,request.reference_status) ? layeredReferenceMessages[request.reference_status] : '저장된 PNG를 확인할 수 없습니다.'}</p>}
    </figure></div></section>
    <section aria-label="추가 입력 설정"><h5>추가 입력 설정</h5><HistoryInputFields fieldRows={settings}/></section>
  </div>;
}

function MediaThumbnail({item}){const [failed,setFailed]=useState(!item.src),[fallback,setFallback]=useState(false);const thumbnail=/^\/management\/assistant\/(?:animate-input\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}\/motion|vace-input\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}\/(?:pose_video|edit_video|edit_mask))$/.test(item.src) ? item.src+'-thumbnail' : /^\/management\/assistant\/fun-pose\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(item.src) ? item.src.replace('/fun-pose/','/fun-pose-thumbnail/') : '';return <figure>{failed ? <span role="status">미리보기를 불러올 수 없습니다.</span> : item.type==='image' || fallback ? <img src={fallback ? thumbnail : item.src} alt={item.label} onError={()=>setFailed(true)}/> : <video src={item.src} controls preload="metadata" muted playsInline aria-label={item.label} onError={()=>thumbnail ? setFallback(true) : setFailed(true)}/>}<figcaption>{item.label}</figcaption></figure>;}

import {historyInputAdditionalSettings,historyInputDetails,historyInputSummary,isTranslationCheckTerms,historyImageSource,historyVideoSource} from './historyInputSummary.mjs';

/** 저장 입력은 읽기 전용으로 표시하고 첨부 데이터는 미디어 미리보기로 표시한다. */
export default function HistoryInputPreview({request,service,jobId}){
  if(service==='qwen-image-layered')return <LayeredHistoryInputPreview request={request}/>;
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

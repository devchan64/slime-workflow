export function historyImageSource(value) {
  if (typeof value !== 'string') return '';
  if (value.startsWith('data:image/') || /^\/management\/assistant\/(?:animate-input|vace-input)\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}\/reference$/.test(value)) return value;
  if (value.startsWith('iVBORw0KGgo') || value.startsWith('/9j/')) return `data:${value.startsWith('/9j/') ? 'image/jpeg' : 'image/png'};base64,${value}`;
  return '';
}

export function historyVideoSource(value) {
  if (typeof value !== 'string') return '';
  if (value.startsWith('data:video/') || /^\/management\/assistant\/(?:animate-input\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}\/motion|vace-input\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}\/(?:pose_video|edit_video|edit_mask)|fun-pose\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8})$/.test(value)) return value;
  return value.length>100 && /^[A-Za-z0-9+/=]+$/.test(value) ? `data:video/mp4;base64,${value}` : '';
}

export function isTranslationCheckTerms(value) {
  return Array.isArray(value) && value.every(term=>term && typeof term.source==='string' && typeof term.target==='string' && typeof term.source_ref==='string' && Object.keys(term).every(key=>['source','target','source_ref'].includes(key)));
}

export function layeredHistoryInputFields(savedLayeredRequest) {
  const missingValue='기록 없음';
  const formatIntegerValue=(value,minimum,suffix='')=>value==null ? missingValue : Number.isInteger(value) && value>=minimum ? `${value}${suffix}` : '확인 불가';
  const formatBooleanValue=value=>value==null ? missingValue : typeof value==='boolean' ? value ? '켜짐' : '꺼짐' : '확인 불가';
  const {width,height,steps,seed,engine,layers,merge_edges,clean_background,lightning}=savedLayeredRequest;
  const recordedImageSize=width==null || height==null ? missingValue : [width,height].every(value=>Number.isInteger(value) && value>0) ? `${width}×${height}` : '확인 불가';
  return {
    summary:[['원본 크기',recordedImageSize],['레이어',formatIntegerValue(layers,1,'개')],['스텝',formatIntegerValue(steps,1)],['시드',formatIntegerValue(seed,0)]],
    settings:[['엔진',engine==null ? missingValue : engine==='diffusers' ? 'Diffusers' : engine==='lightx2v' ? 'LightX2V' : '확인 불가'],
      ['전신 경계 병합',formatBooleanValue(merge_edges)],['밝은 연결 배경 정리',formatBooleanValue(clean_background)],
      ...(lightning==null ? [] : [['Lightning',formatBooleanValue(lightning)]])]
  };
}

export function historyInputSummary(request, service="") {
  if (!request || typeof request!=="object" || Array.isArray(request)) return [];
  const result=[];
  if (typeof request.history_tag==="string" && request.history_tag.trim()) result.push(`태그 ${request.history_tag.trim()}`);
  if (typeof request.tag==="string" && request.tag.trim() && request.tag.trim()!==service) result.push(`태그 ${request.tag.trim()}`);
  if (Number.isInteger(request.width) && request.width>0 && Number.isInteger(request.height) && request.height>0) result.push(`${request.width} × ${request.height}`);
  if (typeof request.duration_seconds==="number" && Number.isFinite(request.duration_seconds) && request.duration_seconds>0) result.push(`${service==="music-heartmula" ? "최대 출력 시간" : "길이"} ${request.duration_seconds}초`);
  if (request.audio_available===true) result.push("WAV 오디오 결과");
  if (service!=="dwpose" && Number.isInteger(request.frames) && request.frames>0) result.push(`${request.frames}프레임`);
  if (service!=="dwpose" && Number.isInteger(request.steps) && request.steps>0) result.push(`${request.steps}스텝`);
  if (service==="minimax-h3-image") result.push(request.sampler==="euler" ? "Euler" : request.sampler==="lcm" ? "LCM · 실험" : "샘플러 확인 필요");
  if (service!=="dwpose" && Number.isInteger(request.seed) && request.seed>=0) result.push(`시드 ${request.seed}`);
  if (["wan21-i2v","wan21-t2v"].includes(service) && typeof request.action_lora==="boolean") {
    if (!request.action_lora) result.push("동작 LoRA 사용 안 함");
    else {
      const variants={fight:service==="wan21-t2v" ? "KXSR" : "Fight",attack_high:"Attack Sprite high",attack_low:"Attack Sprite low"};
      const name=request.action_variant ?? "fight";
      const variant=Object.hasOwn(variants,name) ? variants[name] : "";
      if (variant) result.push(`동작 LoRA ${variant}${typeof request.action_strength==="number" && Number.isFinite(request.action_strength) ? ` · 강도 ${request.action_strength}` : ""}`);
      else result.push("동작 LoRA 종류 확인 필요");
    }
  }
  if (typeof request.pose_include_hands==="boolean") result.push(`손 상세 ${request.pose_include_hands ? "포함" : "제외"}`);
  if (typeof request.pose_include_face==="boolean") result.push(`얼굴 상세 ${request.pose_include_face ? "포함" : "제외"}`);
  return result;
}

export function historyInputDetails(request){
  return JSON.stringify(request,(key,value)=>{
    if(key==='images' && Array.isArray(value))return value.map(item=>
      typeof item==='string' && (item.startsWith('data:') || /^(?:iVBORw0KGgo|\/9j\/|R0lGOD|UklGR|Qk0)/.test(item)) ? '[이미지 데이터 생략]' : item);
    if(['edit_video','driving_video','pose_video','edit_mask'].includes(key) && typeof value==='string' && value.length>100 && /^[A-Za-z0-9+/=]+$/.test(value))return '[영상 데이터 생략]';
    return typeof value==='string' && (value.startsWith('data:') || value.length>10000) ? '[첨부 또는 긴 데이터 생략]' : value;
  },2);
}

/** 미리보기에서 이미 표시한 최상위 필드만 제외하고 나머지 설정은 보존한다. */
export function historyInputAdditionalSettings(request, service="") {
  if (!request || typeof request !== "object" || Array.isArray(request)) return {};
  const rest={...request};
  if (service==='prompt-translation') {
    if (typeof request.text==='string' && request.text.trim()) delete rest.text;
    if (['en','zh-CN'].includes(request.target_language)) delete rest.target_language;
    if (Array.isArray(request.glossary) && request.glossary.every(term=>term && typeof term.source==='string' && typeof term.target==='string' && Object.keys(term).every(key=>['source','target'].includes(key)))) delete rest.glossary;
    if (isTranslationCheckTerms(request.check_terms)) delete rest.check_terms;
    if (typeof request.model_id==='string' && request.model_id.trim()) delete rest.model_id;
  }
  if (service==='music-heartmula' && typeof request.lyrics==='string') delete rest.lyrics;
  if (service==='sfx-dasheng-audiogen' && typeof request.loop_request==='boolean') delete rest.loop_request;
  for (const key of ["user_prompt","prompt","negative_prompt","translation_source_ko"]) {
    if (typeof request[key] === "string" && request[key].trim()) delete rest[key];
  }
  if (Array.isArray(request.images) && request.images.length && request.images.every(value=>Boolean(historyImageSource(value)))) delete rest.images;
  for (const key of ["edit_video","driving_video","pose_video","edit_mask"]) {
    if (historyVideoSource(request[key])) delete rest[key];
  }
  if (typeof request.tag === "string" && request.tag.trim()) delete rest.tag;
  if (Number.isInteger(request.width) && request.width>0 && Number.isInteger(request.height) && request.height>0) { delete rest.width; delete rest.height; }
  if (typeof request.duration_seconds==="number" && Number.isFinite(request.duration_seconds) && request.duration_seconds>0) delete rest.duration_seconds;
  if (request.audio_available===true) delete rest.audio_available;
  if (service!=="dwpose") for (const key of ["frames","steps"]) if (Number.isInteger(request[key]) && request[key]>0) delete rest[key];
  if (service!=="dwpose" && Number.isInteger(request.seed) && request.seed>=0) delete rest.seed;
  if (typeof request.pose_include_hands==="boolean") delete rest.pose_include_hands;
  if (typeof request.pose_include_face==="boolean") delete rest.pose_include_face;
  if (service==="minimax-h3-image" && ["euler","lcm"].includes(request.sampler)) delete rest.sampler;
  return rest;
}

export const REQUIRED_DESCRIPTION_FIELD = 'detailed_description';

export const ref2vaPromptSections = [
  ['subject_definitions','참조 대상 정의 (선택)'],
  ['summary','작업 요약 (선택)'],
  ['retention_analysis','참조 유지 관계 (선택)'],
  [REQUIRED_DESCRIPTION_FIELD,'상세 장면·편집 지시'],
  ['overall_soundscape','장면의 소리 (선택)'],
  ['non_diegetic_music','배경음악 (선택)'],
];

export function splitRef2vaPrompt(prompt='') {
  const result=Object.fromEntries(ref2vaPromptSections.map(([key])=>[key,'']));
  const pattern=/^(subject_definitions|summary|retention_analysis|detailed_description|overall_soundscape|non_diegetic_music):[ \t]*/gm;
  const matches=[...prompt.matchAll(pattern)];
  const indexes=matches.map(match=>ref2vaPromptSections.findIndex(([key])=>key===match[1]));
  if (!matches.length || matches[0].index!==0 || !matches.some(match=>match[1]===REQUIRED_DESCRIPTION_FIELD) || indexes.some((index,i)=>i>0 && index<=indexes[i-1])) return {...result,detailed_description:prompt,raw:true};
  for (let i=0;i<matches.length;i++) result[matches[i][1]]=prompt.slice(matches[i].index+matches[i][0].length,matches[i+1]?.index ?? prompt.length).trim();
  return {...result,raw:false};
}

export function combineRef2vaPrompt(fields) {
  const selected=ref2vaPromptSections.filter(([key])=>fields[key]?.trim());
  if (fields.raw && selected.length===1 && selected[0][0]===REQUIRED_DESCRIPTION_FIELD) return fields.detailed_description;
  return selected.map(([key])=>`${key}:\n${fields[key].trim()}`).join('\n\n');
}

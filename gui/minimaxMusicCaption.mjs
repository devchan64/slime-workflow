export const captionMode = Object.freeze({structured: 'structured', free: 'free'});
export const captionFields=[
  {key:"global",heading:"Global Metadata",label:"곡의 전체 특성",hint:"장르, 빠르기, 감정의 흐름, 사용 장면과 음향 특성을 적으세요."},
  {key:"vocal",heading:"Vocal Details",label:"보컬과 주선율",hint:"연주곡은 무보컬 여부와 주선율 악기를, 보컬곡은 음색과 창법을 적으세요."},
  {key:"arrangement",rows:6,heading:"Arrangement",label:"구간별 편곡",hint:"순서대로 악기의 등장과 퇴장, 리듬 변화, 구간 전환과 마무리를 설명하세요."}
];
export const sectionTags=["Intro","Verse","Pre-Chorus","Chorus","Post-Chorus","Bridge","Instrumental","Solo","Outro"];
export function formatCaption(parts){
  return captionFields.map(({key,heading})=>heading+":\n"+parts[key].trim()).join("\n\n");
}

// 다시 조합했을 때 저장된 설명이 그대로 유지되는 경우에만 구조화 입력으로 복원한다.
export function parseCaption(text){
  const match=/^Global Metadata:\n([\s\S]+?)\n\nVocal Details:\n([\s\S]+?)\n\nArrangement:\n([\s\S]+)$/.exec(text);
  if(!match)return null;
  const [,global,vocal,arrangement]=match;
  const parts={global,vocal,arrangement};
  return formatCaption(parts)===text ? parts : null;
}

export function insertSection(text,position,tag){
  const before=text.slice(0,position),after=text.slice(position);
  const prefix=before && !before.endsWith("\n") ? "\n" : "";
  const left=before+prefix+"["+tag+"]";
  return {text:left+(after.startsWith("\n")?"":"\n")+after,cursor:left.length+1};
}

export function tagError(lyrics){
  const invalid=lyrics.split(/\r?\n/).findIndex(line=>{
    const trimmed=line.trim();
    return sectionTags.some(tag=>trimmed.toLowerCase().includes("["+tag.toLowerCase()+"]")) &&
      !/^\[[^\[\]]+\]$/.test(trimmed);
  });
  return invalid<0 ? "" : `${invalid+1}행의 구간 태그를 한 줄에 하나씩 적고 가사는 다음 줄에 입력하세요.`;
}

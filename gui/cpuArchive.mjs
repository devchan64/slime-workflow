export const hex=buffer=>Array.from(new Uint8Array(buffer),n=>n.toString(16).padStart(2,'0')).join('');

export async function downloadCpuArchive(job,fetchPart){
  const parts=[];
  let offset=0;
  while(offset<job.bytes){
    const part=await fetchPart({id:job.id,offset});
    const bytes=Uint8Array.from(atob(part.data),char=>char.charCodeAt(0));
    if(!bytes.length || part.total!==job.bytes || part.sha256!==job.sha256)throw Error('다운로드 정보가 변경됐습니다.');
    parts.push(bytes);
    offset+=bytes.length;
  }
  const blob=new Blob(parts,{type:'application/zip'});
  if(offset!==job.bytes || hex(await crypto.subtle.digest('SHA-256',await blob.arrayBuffer()))!==job.sha256)
    throw Error('다운로드 파일을 확인할 수 없습니다.');
  const link=document.createElement('a');
  link.download=job.id+'.zip';
  link.href=URL.createObjectURL(blob);
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
}

export function validGeneratorHistoryPage(page,offset,limit,snapshot) {
  if(!page || !Number.isSafeInteger(offset) || offset<0 || !Number.isSafeInteger(limit) || limit<1 ||
     !Number.isSafeInteger(page.total) || page.total<offset || page.offset!==offset ||
     !Array.isArray(page.records) || page.records.length>limit || offset+page.records.length>page.total ||
     !page.records.every(row=>row && typeof row.id==="string" && row.id.length>0 && typeof row.recorded_status==="string") ||
     new Set(page.records.map(row=>row.id)).size!==page.records.length ||
     typeof page.snapshot!=="string" || !/^[a-f0-9]{64}$/.test(page.snapshot) || (snapshot && page.snapshot!==snapshot))return false;
  const end=offset+page.records.length;
  return page.next_offset===null ? end===page.total : page.records.length===limit && page.next_offset===end && end<page.total;
}

// Keep the current search, pagination snapshot and other cards intact.
export function withJobStatus(page,id,status) {
  if(!status || !page?.records.some(row=>row.id===id && row.recorded_status!==status))return page;
  return {...page,records:page.records.map(row=>row.id===id ? {...row,recorded_status:status} : row)};
}

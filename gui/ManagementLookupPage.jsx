import React, {useState} from "react";
import CapabilitySearch from "./CapabilitySearch.jsx";
import ServiceRegistry from "./ServiceRegistry.jsx";
import ContentDatabaseStatus from "./ContentDatabaseStatus.jsx";
import usePageTitle from "./usePageTitle.js";

export const lookupPages = [
  {id:"capabilities", label:"관리 명령 검색", description:"관리 명령의 입력과 영향, 확인 사항 조회"},
  {id:"services", label:"서비스 등록 상태", description:"서비스 등록 및 연결 상태 조회"},
  {id:"content", label:"콘텐츠 DB 상태", description:"콘텐츠 데이터베이스와 맵 저장 상태 조회"},
].map(page=>({...page, category:"system-management", category_label:"시스템 관리", pageOnly:true,
  review_path:"/management/frame/hermes-agent/?page="+page.id}));

export default function ManagementLookupPage({page}) {
  const params = new URLSearchParams(location.search);
  const [search,setSearch] = useState(()=>params.get("search") || "");
  const session = params.get("session") || "";
  const conversation = new URL("/management/frame/hermes-agent/",location.origin);
  if(session) conversation.searchParams.set("session",session);
  usePageTitle(page.label,false);

  function chooseCommand(label,command) {
    const key = "hermes-draft-"+session;
    const draft = sessionStorage.getItem(key);
    sessionStorage.setItem(key,[draft,"사용할 도구: "+label+" ("+command+")\n"].filter(Boolean).join("\n"));
    location.assign(conversation.href);
  }

  return <article className="generator-page-common management-lookup-page">
    <a href={conversation.href}>헤르메스 대화로 돌아가기</a>
    <h1>{page.label}</h1>
    {page.id!=="content" && <label>{page.id==="services" ? "서비스 검색" : "명령 검색"}
      <input type="search" maxLength={100} value={search} onChange={event=>setSearch(event.target.value)}/>
    </label>}
    {page.id==="capabilities" && <CapabilitySearch search={search} choose={chooseCommand}/>}
    {page.id==="services" && <ServiceRegistry query={search}/>}
    {page.id==="content" && <ContentDatabaseStatus/>}
  </article>;
}

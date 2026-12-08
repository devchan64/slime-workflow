import React from "react";
import FluxHistoryPage,{fluxHistoryUrl} from "./FluxHistoryPage.jsx";

export default function FluxImagePage(props={}){
  const service=props.serviceOverride || location.pathname.match(/\/management\/frame\/(flux-[a-z]+)-generator/)?.[1] || "flux-image";
  const q=new URLSearchParams(location.search);
  if(!props.embedded && (q.get('view')==='history' || q.has('job')))return <FluxHistoryPage service={service}/>;
  const profile=service.slice(5);
  return <article className="generator-page-common"><h1>FLUX 이미지 생성기 아카이브</h1>
    <p>신규 생성과 재개가 종료되었습니다.</p>
    <p><a href={"/management/frame/minimax-h3-"+profile+"-generator/"}>MiniMax H3 대체 생성기</a></p>
    <p><a href={fluxHistoryUrl(service,undefined,props.session || q.get("session") || "")}>기존 FLUX 이력과 결과</a></p>
  </article>;
}

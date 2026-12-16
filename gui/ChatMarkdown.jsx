import React,{memo,useState} from "react";
import ChatMedia from "./ChatMedia.jsx";
import GalleryIconButton from "./GalleryIconButton.jsx";
import Markdown from "react-markdown";
import linkHermesImages from "./linkHermesImages.mjs";
import remarkGfm from "remark-gfm";
import MarkdownTable from "./MarkdownTable.jsx";

const fluxResultImagePath = /^\/flux-[a-z0-9-]+-generator\/jobs\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}\/result\.png$/;
const miniMaxVideoPath = /^\/minimax-h3-i2v\/jobs\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}\/attempts\/[a-f0-9]{32}\/preview\.mp4$/;
function markChatThumbnails() {
  return tree => {
    const seen = new Set();
    function visit(node) {
      const href = node.properties?.href;
      if (node.tagName === "a" && /^\/management\/assistant\/hermes-image\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(href) && !seen.has(href)) {
        node.data = {...node.data, hermesImage: true};
        seen.add(href);
      }
      if (node.tagName === "a" && (fluxResultImagePath.test(href) || /^\/minimax-h3-image\/jobs\/\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}\/result\.png$/.test(href)) && !seen.has(href)) {
        node.data = {...node.data, thumbnail: true};
        seen.add(href);
      }
      if (node.tagName === "a" && miniMaxVideoPath.test(href) && !seen.has(href)) {
        node.data = {...node.data, video: true};
        seen.add(href);
      }
      node.children?.forEach(visit);
    }
    visit(tree);
  };
}
function ChatResultLink({href, children, node}) {
  const [failedSource, setFailedSource] = useState("");
  if (node.data?.mediaPath) return <ChatMedia path={node.data.mediaPath}/>;
  if (!href) return <>{children}</>;
  if (node.data?.hermesImage) {
    const jobId=href.slice(href.lastIndexOf('/')+1);
    return <span className="chat-image-result" role="group" aria-label="OpenAI 생성 이미지">
      {failedSource===href ? <span role="status">이미지 미리보기를 불러오지 못했습니다.</span> : <img className="chat-result-thumbnail" src={href} alt="생성 이미지 미리보기" loading="lazy" onError={()=>setFailedSource(href)}/>}
      <span className="chat-image-result-actions">
        <GalleryIconButton icon="open" label="생성 이미지 새 탭에서 열기" onClick={()=>window.open(href,"_blank","noopener,noreferrer")}/>
        <GalleryIconButton icon="download" label="생성 이미지 PNG 저장" onClick={()=>{const link=document.createElement("a");link.href=href;link.download=`openai-image-${jobId}.png`;link.click();}}/>
      </span>
    </span>;
  }
  const preview = node.data?.thumbnail && failedSource !== href;
  return <>{node.data?.video && failedSource !== href && <video controls playsInline preload="metadata" aria-label="생성 결과 영상" style={{display:"block",width:"min(100%, 640px)",marginBottom:"0.5rem"}} src={href} onError={()=>setFailedSource(href)}/>}
    <a href={href} target="_blank" rel="noopener noreferrer">
    {preview && <img className="chat-result-thumbnail" src={href} alt="생성 이미지 미리보기" loading="lazy" onError={()=>setFailedSource(href)}/>}
    {children}
  </a></>;
}
function linkMiniMaxImageJobs() {
  return tree => {
    function visit(node) {
      if (!node.children || ['a','pre','code'].includes(node.tagName)) return;
      node.children = node.children.flatMap(child => {
        if (child.type !== 'text') { visit(child); return [child]; }
        const match = /(작업\s*ID\s*[:：]\s*)(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8})(?=\s*\(minimax-h3-image(?:\s*[,，)]))/.exec(child.value)
          || /^(minimax-h3-image 이미지 생성 대기열에 등록했습니다\. 작업 ID: )(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8})$/.exec(child.value);
        if (!match) return [child];
        const start = match.index + match[1].length;
        const id = match[2];
        return [{type:'text',value:child.value.slice(0,start)},
          {type:'element',tagName:'a',properties:{href:'/management/frame/minimax-h3-image-generator/?job='+id+'#job-result'},children:[{type:'text',value:id}]},
          {type:'text',value:child.value.slice(start+id.length)}];
      });
    }
    visit(tree);
  };
}
export default memo(function ChatMarkdown({text}){
  return <div className="assistant-markdown"><Markdown remarkPlugins={[remarkGfm]} rehypePlugins={[linkMiniMaxImageJobs,linkHermesImages,markChatThumbnails]} skipHtml components={{
    a:ChatResultLink,
    table:MarkdownTable,
    img:({alt})=><span>{alt || "이미지"}</span>,
  }}>{text}</Markdown>
  </div>;
});

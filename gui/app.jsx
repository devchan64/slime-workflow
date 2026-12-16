import StoryEditor from "./StoryEditor.jsx";
import ManagementLookupPage, {lookupPages} from "./ManagementLookupPage.jsx";
import "./equal-blocks.js";
import AgentHubPanel from "./AgentHubPanel.jsx";
import FunControlHistoryPage from "./FunControlHistoryPage.jsx";
import VaceHistoryPage from "./VaceHistoryPage.jsx";
import AnimateHistoryPage from "./AnimateHistoryPage.jsx";
import WanVideoHistoryPage,{WanI2VHistoryPage} from "./WanVideoHistoryPage.jsx";
import AudioHistoryPage from "./AudioHistoryPage.jsx";
import DwposeHistoryPage from "./DwposeHistoryPage.jsx";
import KimodoHistoryPage from "./KimodoHistoryPage.jsx";
import MiniMaxVideoHistoryPage from "./MiniMaxVideoHistoryPage.jsx";
import FluxHistoryPage from "./FluxHistoryPage.jsx";
import QwenArchive from "./QwenArchive.jsx";
import KimodoPage from "./KimodoPage.jsx";
import BillboardCatalog from "./BillboardCatalog.jsx";
import SpriteSheetEditor from "./SpriteSheetEditor.jsx";
import EffectEditor from "./EffectEditor.jsx";
import BuildingEditor from "./BuildingEditor.jsx";
import MapReview from "./MapReview.jsx";
import BattlefieldReview from "./BattlefieldReview.jsx";
import MiniMaxH3Page from "./MiniMaxH3Page.jsx";
import MiniMaxH3Ref2VAPage from "./MiniMaxH3Ref2VAPage.jsx";
import {minimaxProfiles} from './minimaxProfiles.mjs';
import MiniMaxH3ImagePage from "./MiniMaxH3ImagePage.jsx";
import MiniMaxImageHistoryPage from "./MiniMaxImageHistoryPage.jsx";
const MiniMaxH3MannequinPage = props => <MiniMaxH3ImagePage {...props} mannequin/>;
const minimaxProfilePages = Object.fromEntries(Object.keys(minimaxProfiles).map(profile => [
  'minimax-h3-'+profile+'-generator', props => <MiniMaxH3ImagePage {...props} profile={profile}/>
]));
const MiniMaxH3BuildingPage = props => <MiniMaxH3ImagePage {...props} building/>;
import {Wan21T2VPage,Wan21I2VPage,FunControlArchive,VaceArchive,I2VArchive,AnimateArchive} from "./Wan21VideoPage.jsx";
import WriterPage from "./WriterPage.jsx";
import SoundEffectPage, {HeartmulaPage} from "./SoundEffectPage.jsx";
import LayeredPage from "./LayeredPage.jsx";
import DwposePage from "./DwposePage.jsx";
import ModelPage from "./ModelPage.jsx";
import TranslationPage from "./TranslationPage.jsx";
import WorldMap from "./WorldMap.jsx";

import React from "react";
import HermesProjectChat from "./HermesProjectChat.jsx";
import {createRoot} from "react-dom/client";

const query = () => new URLSearchParams(location.search);
const pages = {
  "/management/frame/agent-hub": AgentHubPanel,
  "/management/frame/kimodo-generator": KimodoPage,
  "/management/frame/kimodo-history": KimodoHistoryPage,
  "/management/assistant/qwen-archive": QwenArchive,
  "/management/assistant/kimodo": KimodoPage,
  "/management/frame/effect-editor": EffectEditor,
  "/management/frame/story-editor": StoryEditor,
  "/management/frame/sprite-sheet-editor": SpriteSheetEditor,
  "/management/assistant/sprite-sheets": SpriteSheetEditor,
  "/management/assistant/effects": EffectEditor,
  "/management/frame/building-editor": BuildingEditor,
  "/management/frame/asset-editor": BillboardCatalog,
  "/management/assistant/billboards": BillboardCatalog,
  "/management/assistant/buildings": BuildingEditor,
  "/management/assistant/field-map": MapReview,
  "/management/assistant/town-map": MapReview,
  "/management/assistant/battlefield": BattlefieldReview,
  "/management/frame/wan22-fun-control-generator": FunControlArchive,
  "/management/frame/wan22-fun-control-history": FunControlHistoryPage,
  "/management/assistant/fun-control": FunControlArchive,
  "/management/frame/wan22-vace-generator": VaceArchive,
  "/management/frame/wan22-vace-history": VaceHistoryPage,
  "/management/frame/wan22-i2v-generator": I2VArchive,
  "/management/frame/wan-video-history": WanVideoHistoryPage,
  "/management/frame/wan22-i2v-history": WanI2VHistoryPage,
  "/management/frame/minimax-h3-video-history": MiniMaxVideoHistoryPage,
  "/management/frame/minimax-h3-i2v-generator": MiniMaxH3Page,
  "/management/frame/minimax-h3-ref2va-generator": MiniMaxH3Ref2VAPage,
  "/management/frame/minimax-h3-image-history": MiniMaxImageHistoryPage,
  ...Object.fromEntries(Object.entries(minimaxProfilePages).map(([name,page]) => ["/management/frame/"+name,page])),
  "/management/frame/minimax-h3-image-generator": MiniMaxH3ImagePage,
  "/management/frame/minimax-h3-building-generator": MiniMaxH3BuildingPage,
  "/management/frame/minimax-h3-mannequin-generator": MiniMaxH3MannequinPage,
  "/management/frame/wan21-t2v-generator": Wan21T2VPage,
  "/management/frame/wan21-i2v-generator": Wan21I2VPage,
  "/management/assistant/vace": VaceArchive,
  "/management/frame/wan22-animate2-generator": AnimateArchive,
  "/management/frame/wan22-animate2-history": AnimateHistoryPage,
  "/management/frame/hermes-agent/documents": WriterPage,
  "/management/frame/writer-agent": WriterPage,
  "/management/frame/flux-image-history": FluxHistoryPage,
  "/management/frame/audio-history": AudioHistoryPage,
  "/management/frame/music-heartmula": HeartmulaPage,
  "/management/assistant/heartmula": HeartmulaPage,
  "/management/frame/sfx-dasheng-audiogen": SoundEffectPage,
  "/management/assistant/sound-effect": SoundEffectPage,
  "/management/assistant/dwpose": DwposePage,
  "/management/frame/qwen-image-layered-generator":LayeredPage,
  "/management/frame/dwpose-generator": DwposePage,
  "/management/frame/dwpose-history": DwposeHistoryPage,
  "/management/assistant/models": ModelPage,
  "/management/frame/model-management": ModelPage,
  "/management/frame/world-map": WorldMap,
  "/management/frame/prompt-translation": TranslationPage,
  "/management/assistant/translation": TranslationPage,
};
const Page = pages[location.pathname.replace(/\/$/, "")] || HermesProjectChat;
const lookup = Page===HermesProjectChat && lookupPages.find(page=>page.id===(query().get("page") || (query().get("panel")==="capabilities" ? "capabilities" : "")));
createRoot(document.getElementById("root")).render(lookup ? <ManagementLookupPage page={lookup}/> : <Page/>);

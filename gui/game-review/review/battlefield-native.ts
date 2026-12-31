import {setLocale} from '../src/i18n';
import {mountBattlefieldReview} from './battlefield-runtime';
import type {State,Battlefield} from '../src/client/types';
import {isInterfaceLocale} from '../src/i18n/supportedLocales';

export function mountReviewPage(currentReviewHost:HTMLElement,currentReviewOptions:{locale:string;targetReview?:boolean;onPreview?:(data:object)=>void;onTarget?:(id:string|null)=>void;field?:string;overview?:boolean;fixtures?:State[];battlefields?:Battlefield[]}){
 if(!(currentReviewHost instanceof HTMLElement)||!currentReviewHost.isConnected||currentReviewHost.shadowRoot)throw new Error('비어 있는 연결된 검수 호스트가 필요합니다.');
 if(!isInterfaceLocale(currentReviewOptions.locale))throw new Error('지원하지 않는 검수 언어');
 setLocale(currentReviewOptions.locale);
 const currentReviewShadow=currentReviewHost.attachShadow({mode:'open'});
 const currentReviewDocument=document.createElement('section');currentReviewDocument.setAttribute('data-review-document','');
 currentReviewShadow.append(currentReviewDocument);
 const currentReviewController=mountBattlefieldReview(currentReviewDocument,{field:currentReviewOptions.field??'all',locale:currentReviewOptions.locale,overview:currentReviewOptions.overview??false,controls:false,targetReview:currentReviewOptions.targetReview,onTarget:currentReviewOptions.onTarget,onPreview:currentReviewOptions.onPreview,fixtures:currentReviewOptions.fixtures,battlefields:currentReviewOptions.battlefields});
 return {...currentReviewController,dispose(){currentReviewController.dispose();currentReviewShadow.replaceChildren();}};
}

import React, {useEffect, useId, useRef, useState} from "react";
import ActionButton from "./ActionButton.jsx";
import {createMapReceiptLookup, prepareReceiptInput} from "./mapReceiptLookup.mjs";

export {validMapReceiptId} from "./mapReceiptLookup.mjs";

export default function MapDatabaseReceipt() {
  const [databaseRequestId, setDatabaseRequestId] = useState("");
  const [originalRequestHash, setOriginalRequestHash] = useState("");
  const [isLookupBusy, setLookupBusy] = useState(false);
  const [currentReceiptNotice, setReceiptNotice] = useState(null);
  const [mapReceiptLookup] = useState(() => createMapReceiptLookup({setLookupBusy, setReceiptNotice}));
  const requestIdHint = useId();
  const requestIdError = useId();
  const requestHashHint = useId();
  const requestHashError = useId();
  const lookupProgressId = useId();
  const lookupButtonRef = useRef(null);
  const restoreLookupFocus = useRef(false);

  useEffect(() => mapReceiptLookup.cancelReceiptLookup, [mapReceiptLookup]);
  useEffect(() => {
    if (isLookupBusy || !restoreLookupFocus.current) return;
    restoreLookupFocus.current = false;
    if (document.activeElement === document.body) lookupButtonRef.current?.focus();
  }, [isLookupBusy]);

  const receiptInputValues = prepareReceiptInput(databaseRequestId, originalRequestHash);
  const showIdError = Boolean(receiptInputValues.database_request_id && !receiptInputValues.validRequestId);
  const showHashError = Boolean(receiptInputValues.request_sha256 && !receiptInputValues.validRequestHash);
  const missingInputReasons = [
    !receiptInputValues.validRequestId && "180자 이내의 DB 요청 ID를 입력하세요.",
    !receiptInputValues.validRequestHash && "원본 요청 SHA-256 해시 64자리를 입력하세요.",
  ];

  function startReceiptLookup() {
    restoreLookupFocus.current = document.activeElement === lookupButtonRef.current;
    void mapReceiptLookup.lookupMapReceipt(receiptInputValues);
  }

  return <details>
    <summary>맵 DB 변경 접수 확인</summary>
    <fieldset disabled={isLookupBusy} aria-describedby={isLookupBusy ? lookupProgressId : undefined}>
      <legend className="generator-visually-hidden">맵 DB 접수 조회 입력</legend>
      <label>DB 요청 ID <input value={databaseRequestId} aria-invalid={showIdError || undefined}
        aria-describedby={showIdError ? [requestIdHint, requestIdError].join(" ") : requestIdHint}
        onChange={requestIdEvent => {
          mapReceiptLookup.invalidateReceiptInput();
          setDatabaseRequestId(requestIdEvent.target.value);
        }}/>
      </label>
      <p id={requestIdHint}>요청 ID는 180자 이내로 입력하세요.</p>
      {showIdError && <p id={requestIdError} role="alert">요청 ID는 180자 이내여야 합니다.</p>}
      <label>원본 요청 SHA-256 <input value={originalRequestHash} aria-invalid={showHashError || undefined}
        aria-describedby={showHashError ? [requestHashHint, requestHashError].join(" ") : requestHashHint}
        onChange={requestHashEvent => {
          mapReceiptLookup.invalidateReceiptInput();
          setOriginalRequestHash(requestHashEvent.target.value);
        }}/>
      </label>
      <p id={requestHashHint}>원본 요청에 기록된 64자리 해시를 입력하세요.</p>
      {showHashError && <p id={requestHashError} role="alert">SHA-256 해시는 0~9와 a~f로 된 64자리여야 합니다.</p>}
      <ActionButton buttonRef={lookupButtonRef} reasons={missingInputReasons} onClick={startReceiptLookup}>
        DB 접수 확인
      </ActionButton>
      {isLookupBusy && <p id={lookupProgressId} role="status">접수 기록을 조회하고 있습니다.</p>}
      {currentReceiptNotice && <p role={currentReceiptNotice.role}>{currentReceiptNotice.message}</p>}
    </fieldset>
  </details>;
}

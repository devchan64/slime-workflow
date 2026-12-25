// 저장형 도구가 공유하는 카드 선택·페이지 탐색 UI. 서버 명령은 호출자가 제공한다.
function renderSavedRecordHistory(
  containerElement,
  historyRecordItems,
  historyViewState,
  historyActionHandlers,
) {
  const historyPageSize = 8;
  const historyPageCount = Math.max(1, Math.ceil(historyRecordItems.length / historyPageSize));
  historyViewState.page = Math.max(0, Math.min(historyViewState.page || 0, historyPageCount - 1));
  if (
    !historyRecordItems.some((currentHistoryRecord) => currentHistoryRecord.id === historyViewState.selected)
  )
    historyViewState.selected = null;
  containerElement.classList.add('saved-record-history');
  containerElement.replaceChildren();
  const makeHistoryElement = (elementTagName, elementClassName, elementTextValue) => {
    const createdHistoryElement = document.createElement(elementTagName);
    createdHistoryElement.className = elementClassName;
    createdHistoryElement.textContent = elementTextValue || '';
    return createdHistoryElement;
  };
  const historyToolbarElement = makeHistoryElement('div', 'generation-history-toolbar');
  historyToolbarElement.append(
    makeHistoryElement(
      'span',
      '',
      `총 ${historyRecordItems.length}건 · ${historyViewState.page + 1} / ${historyPageCount}페이지`,
    ),
  );
  for (const [buttonLabelValue, buttonDisabledValue, buttonActionHandler] of [
    ['새로고침', false, historyActionHandlers.refresh],
    ['← 이전', !historyViewState.page, () => changeHistoryPage(-1)],
    ['다음 →', historyViewState.page === historyPageCount - 1, () => changeHistoryPage(1)],
  ]) {
    const historyButtonElement = makeHistoryElement('button', '', buttonLabelValue);
    historyButtonElement.disabled = buttonDisabledValue;
    historyButtonElement.onclick = buttonActionHandler;
    historyToolbarElement.append(historyButtonElement);
  }
  const historyPageInput = makeHistoryElement('input', '', '');
  historyPageInput.type = 'number';
  historyPageInput.min = 1;
  historyPageInput.max = historyPageCount;
  historyPageInput.value = historyViewState.page + 1;
  historyPageInput.disabled = historyPageCount === 1;
  historyPageInput.setAttribute('aria-label', '이력 페이지 이동');
  historyPageInput.onchange = () => {
    const nextHistoryPage = Number(historyPageInput.value);
    if (!Number.isFinite(nextHistoryPage)) {
      historyPageInput.value = historyViewState.page + 1;
      return;
    }
    historyViewState.page = Math.max(0, Math.min(historyPageCount - 1, Math.trunc(nextHistoryPage) - 1));
    historyViewState.selected = null;
    renderSavedRecordHistory(containerElement, historyRecordItems, historyViewState, historyActionHandlers);
  };
  historyToolbarElement.insertBefore(historyPageInput, historyToolbarElement.lastChild);
  containerElement.append(historyToolbarElement);
  function changeHistoryPage(pageDeltaValue) {
    historyViewState.page += pageDeltaValue;
    historyViewState.selected = null;
    renderSavedRecordHistory(containerElement, historyRecordItems, historyViewState, historyActionHandlers);
  }
  const historyCardsElement = makeHistoryElement('div', 'generation-detail-cards');
  containerElement.append(historyCardsElement);
  for (const historyRecordValue of historyRecordItems.slice(
    historyViewState.page * historyPageSize,
    (historyViewState.page + 1) * historyPageSize,
  )) {
    const historyCardElement = makeHistoryElement('button', 'generation-detail-card');
    historyCardElement.setAttribute(
      'aria-pressed',
      String(historyViewState.selected === historyRecordValue.id),
    );
    const historyHeadingElement = makeHistoryElement('span', 'history-card-heading');
    historyHeadingElement.append(
      makeHistoryElement('strong', '', historyRecordValue.label || '좌표 저장'),
      makeHistoryElement('span', 'history-card-state', '완료'),
    );
    historyCardElement.append(
      historyHeadingElement,
      makeHistoryElement('time', '', historyRecordValue.created_at.replace('T', ' ').slice(0, 19)),
    );
    const historyFieldsElement = makeHistoryElement('dl', '');
    const historyFrameField = makeHistoryElement('div', 'history-record-field');
    historyFrameField.append(
      makeHistoryElement('dt', '', '프레임'),
      makeHistoryElement('dd', '', `${historyRecordValue.frames}개`),
    );
    historyFieldsElement.append(historyFrameField);
    historyCardElement.append(
      historyFieldsElement,
      makeHistoryElement('span', 'history-card-id', 'ID · ' + historyRecordValue.id),
      makeHistoryElement(
        'span',
        'history-card-select',
        historyViewState.selected === historyRecordValue.id ? '선택됨' : '이 작업 선택',
      ),
    );
    historyCardElement.onclick = () => {
      historyViewState.selected = historyRecordValue.id;
      renderSavedRecordHistory(containerElement, historyRecordItems, historyViewState, historyActionHandlers);
    };
    const historyCardWrapper = makeHistoryElement('div', 'saved-history-card-wrapper');
    historyCardWrapper.append(historyCardElement);
    historyCardsElement.append(historyCardWrapper);
    const historyCopyButton = makeHistoryElement('button', 'history-id-copy', '📋');
    const historyCopyStatus = makeHistoryElement('p', 'history-copy-status', '');
    historyCopyStatus.setAttribute('role', 'status');
    historyCopyButton.type = 'button';
    historyCopyButton.title = 'ID 복사';
    historyCopyButton.setAttribute('aria-label', '저장 이력 ID 복사 · ' + historyRecordValue.id);
    historyCopyButton.onclick = async () => {
      try {
        await navigator.clipboard.writeText(historyRecordValue.id);
        historyCopyStatus.textContent = 'ID를 복사했습니다.';
      } catch (currentClipboardError) {
        historyCopyStatus.textContent = '복사 실패 · 브라우저 클립보드 권한을 확인하세요.';
      }
    };
    historyCardWrapper.append(historyCopyButton, historyCopyStatus);
    if (historyViewState.selected === historyRecordValue.id) {
      const historyActionsElement = makeHistoryElement('div', 'generation-history-selected-actions');
      historyActionsElement.append(makeHistoryElement('p', 'history-action-caption', '선택한 저장 이력'));
      const historyActionButtons = makeHistoryElement('div', 'saved-history-actions');
      historyActionsElement.append(historyActionButtons);
      for (const [actionLabelValue, actionCallbackValue] of [
        ['입력값 조회', historyActionHandlers.inspect],
        ['입력값 불러오기', historyActionHandlers.restore],
        ...(historyActionHandlers.remove ? [['선택 이력 초기화', historyActionHandlers.remove]] : []),
      ]) {
        const actionButtonElement = makeHistoryElement('button', '', actionLabelValue);
        actionButtonElement.onclick = () => actionCallbackValue(historyRecordValue);
        historyActionButtons.append(actionButtonElement);
      }
      historyCardsElement.append(historyActionsElement);
    }
  }
  if (historyActionHandlers.reset) {
    const resetHistoryDetails = makeHistoryElement('details', '', ''),
      resetHistoryButton = makeHistoryElement('button', 'danger', '전체 이력 초기화');
    resetHistoryDetails.append(
      makeHistoryElement('summary', '', '이력 수동 초기화'),
      makeHistoryElement('p', '', '현재 원본의 이력 목록만 초기화하며 저장 파일은 보존합니다.'),
    );
    resetHistoryButton.disabled = !historyRecordItems.length;
    resetHistoryButton.title = historyRecordItems.length
      ? ''
      : '초기화할 이력이 없습니다. 프로젝트 저장 후 사용할 수 있습니다.';
    resetHistoryButton.onclick = historyActionHandlers.reset;
    resetHistoryDetails.append(resetHistoryButton);
    containerElement.append(resetHistoryDetails);
  }
}

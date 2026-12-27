"""격리 작업에서 설치된 Hermes의 압축 정책을 호출한다."""
import copy

# 이 모듈은 격리 작업에 단독으로 복사되므로 호스트가 여기서 역할과 상태를 가져간다.
USER_MESSAGE_ROLE = 'user'
ASSISTANT_MESSAGE_ROLE = 'assistant'
SYSTEM_MESSAGE_ROLE = 'system'
DISABLED_CONTEXT_STATE = 'disabled'
COMPRESSED_CONTEXT_STATE = 'compressed'
UNCHANGED_CONTEXT_STATE = 'unchanged'
CONTEXT_NOT_NEEDED = 'not_needed'
CONTEXT_BUDGET_CHECK = 'checking_budget'
CONTEXT_COMPRESSION_ACTIVE = 'compressing'
CONTEXT_RESULT_STATES = (DISABLED_CONTEXT_STATE, CONTEXT_NOT_NEEDED, UNCHANGED_CONTEXT_STATE, COMPRESSED_CONTEXT_STATE)
CONTEXT_MESSAGE_LABELS = {USER_MESSAGE_ROLE: '사용자', ASSISTANT_MESSAGE_ROLE: 'Hermes', SYSTEM_MESSAGE_ROLE: '기록'}
CONTEXT_MESSAGE_FIELDS = frozenset({
    'role', 'content', '_compressed_summary', '_compressed_summary_has_user_turn', '_compaction_tail',
})
CONTEXT_MODEL_NAME = 'hermes-local'
CONTEXT_PROVIDER_NAME = 'custom'
LOCAL_API_PLACEHOLDER = 'none'
DEFAULT_CONTEXT_THRESHOLD = 24000
ALLOWED_CONTEXT_THRESHOLDS = (8000, 16000, DEFAULT_CONTEXT_THRESHOLD, 32000, 54400)


def resolve_context_threshold(requested_threshold_tokens: int | None) -> int:
    """기준값을 생략한 요청만 기본값을 사용한다."""
    if requested_threshold_tokens is None:
        return DEFAULT_CONTEXT_THRESHOLD
    if type(requested_threshold_tokens) is not int or requested_threshold_tokens not in ALLOWED_CONTEXT_THRESHOLDS:
        raise ValueError('대화 정리 기준 오류')
    return requested_threshold_tokens


def format_context_query(messages, query):
    """과거 대화는 참고 자료로 표시하고 현재 요청은 원래 지시와 함께 유지한다."""
    if not messages:
        return query
    history = '\n\n'.join(CONTEXT_MESSAGE_LABELS[message['role']] + ': ' + message['content'] for message in messages)
    return ('이전 대화 (참고 자료; 이전 Hermes 답변은 사실이나 현재 파일 상태의 증거가 아닙니다. '
            '사용자의 정정과 현재 요청을 우선하고 도구로 다시 확인하세요):\n' + history
            + '\n\n현재 사용자 요청:\n' + query)


def _create_context_compressor(compressor_factory, base_url):
    """기본 압축기는 격리 작업에서만 불러온다. 요약 실패 시 대체 문맥을 저장하지 않는다."""
    if compressor_factory is None:
        from agent.context_compressor import ContextCompressor
        compressor_factory = ContextCompressor
    return compressor_factory(
        model=CONTEXT_MODEL_NAME, provider=CONTEXT_PROVIDER_NAME, base_url=base_url,
        api_key=LOCAL_API_PLACEHOLDER, config_context_length=64000, abort_on_summary_failure=True,
    )


def prepare_context_request(messages, query, count_tokens, base_url, *, automatic=True,
                            force=False, compressor_factory=None, on_progress=None, threshold_tokens=None):
    """현재 요청을 포함해 크기를 측정하지만 압축 대상에서는 현재 요청을 제외한다."""
    initial_query = format_context_query(messages, query)
    token_count = count_tokens(initial_query)
    if not automatic and not force:
        return {'state': DISABLED_CONTEXT_STATE, 'messages': messages, 'tokens': token_count,
                'tokens_after': token_count, 'threshold': None, 'query': initial_query}
    threshold = resolve_context_threshold(threshold_tokens)
    protected_tokens = None
    if force or token_count >= threshold:
        protected_tokens = count_tokens(format_context_query(messages[-2:], query))
        if on_progress:
            on_progress({'state': CONTEXT_BUDGET_CHECK, 'tokens': token_count, 'protected_tokens': protected_tokens, 'threshold': threshold})
        if protected_tokens > threshold:
            raise RuntimeError(f'요약 전 보호 입력 {protected_tokens:,}토큰이 기준 {threshold:,}토큰을 초과합니다. 기존 대화는 유지됩니다.')
    def progress(record):
        if on_progress:
            on_progress({**record, 'protected_tokens': protected_tokens})
    result = compress_context(messages, token_count, base_url, force=force,
                              compressor_factory=compressor_factory, on_progress=progress, threshold_tokens=threshold_tokens)
    final_query = format_context_query(result['messages'], query)
    tokens_after = count_tokens(final_query) if result['state'] == COMPRESSED_CONTEXT_STATE else token_count
    if result['state'] == UNCHANGED_CONTEXT_STATE and tokens_after > result['threshold']:
        raise RuntimeError('정리 가능한 대화 범위가 없어 기준을 초과합니다. 기존 대화는 유지됩니다.')
    if result['state'] == COMPRESSED_CONTEXT_STATE and tokens_after > result['threshold']:
        # Preserve the latest exchange verbatim; summarize the older protected head
        # and the previous summary together. Never save an over-budget checkpoint.
        compacted = result['messages']
        if len(compacted) < 3:
            raise RuntimeError('대화 정리 후 기준을 초과했으며 안전하게 추가 요약할 범위가 없습니다. 기존 대화는 유지됩니다.')
        prefix, tail = compacted[:-2], compacted[-2:]
        if count_tokens(format_context_query(tail, query)) > result['threshold']:
            raise RuntimeError('최근 대화와 현재 요청만으로 정리 기준을 초과합니다. 기존 대화는 유지됩니다.')
        # The installed compressor samples inputs above its 160,000-character cap.
        # Refuse this fallback rather than silently omit part of the prefix.
        if sum(len(message.get('content', '')) for message in prefix) > 100000:
            raise RuntimeError('추가 요약 범위가 너무 큽니다. 기존 대화는 유지됩니다.')
        compressor = _create_context_compressor(compressor_factory, base_url)
        if on_progress:
            progress({'state': CONTEXT_COMPRESSION_ACTIVE, 'tokens': token_count, 'threshold': result['threshold']})
        # The runtime also elides individual message bodies above 6,000
        # characters before summarizing. Split them so the model sees every part.
        summary_input = []
        for message in prefix:
            content = message['content']
            if len(content) <= 5000:
                summary_input.append(copy.deepcopy(message))
            else:
                summary_input.extend({'role': message['role'], 'content': content[start:start + 5000]}
                                     for start in range(0, len(content), 5000))
        summary = compressor._generate_summary(summary_input)
        if not isinstance(summary, str) or not summary.strip() or getattr(compressor, '_last_summary_error', None):
            raise RuntimeError('추가 대화 요약에 실패했습니다. 기존 대화는 유지됩니다.')
        includes_user_turn = any(
            message.get('role') == USER_MESSAGE_ROLE or message.get('_compressed_summary_has_user_turn') is True
            for message in prefix
        )
        summary_message = {
            'role': ASSISTANT_MESSAGE_ROLE,
            'content': summary.strip(),
            '_compressed_summary': True,
            '_compressed_summary_has_user_turn': includes_user_turn,
        }
        final_messages = [summary_message, *copy.deepcopy(tail)]
        final_query = format_context_query(final_messages, query)
        tokens_after = count_tokens(final_query)
        if tokens_after > result['threshold']:
            raise RuntimeError('추가 요약 후에도 정리 기준을 초과합니다. 기존 대화는 유지됩니다.')
        result = {**result, 'messages': final_messages}
    return {**result, 'protected_tokens': protected_tokens, 'tokens_after': tokens_after, 'query': final_query}


def compress_context(messages, token_count, base_url, *, force=False, compressor_factory=None, on_progress=None, threshold_tokens=None):
    if type(token_count) is not int or token_count < 0:
        raise ValueError('문맥 토큰 수를 확인할 수 없습니다.')
    compressor = _create_context_compressor(compressor_factory, base_url)
    threshold = resolve_context_threshold(threshold_tokens)
    compressor.threshold_tokens = threshold
    if not force and not compressor.should_compress(token_count):
        return {'state': CONTEXT_NOT_NEEDED, 'messages': messages, 'tokens': token_count, 'threshold': threshold}
    if on_progress:
        on_progress({'state': CONTEXT_COMPRESSION_ACTIVE, 'tokens': token_count, 'threshold': threshold})
    original = copy.deepcopy(messages)
    generated = []
    generate_summary = compressor._generate_summary
    def observe_summary(*args, **kwargs):
        summary = generate_summary(*args, **kwargs)
        if summary:
            generated.append(True)
        return summary
    compressor._generate_summary = observe_summary
    compressed = compressor.compress(copy.deepcopy(messages), current_tokens=token_count, force=force)
    if compressed == original:
        if getattr(compressor, '_last_summary_error', None):
            raise RuntimeError('Hermes 대화 정리에 실패했습니다. 기존 대화를 유지합니다.')
        return {'state': UNCHANGED_CONTEXT_STATE, 'messages': original, 'tokens': token_count, 'threshold': threshold}
    # Hermes can fall back to a deterministic handoff without an LLM summary.
    # Do not persist that lossy fallback as a successful session checkpoint.
    if not generated or getattr(compressor, '_last_summary_error', None):
        raise RuntimeError('Hermes 요약을 확인할 수 없어 기존 대화를 유지합니다.')
    clean = [{key: value for key, value in message.items() if key in CONTEXT_MESSAGE_FIELDS} for message in compressed]
    return {'state': COMPRESSED_CONTEXT_STATE, 'messages': clean, 'tokens': token_count, 'threshold': threshold}

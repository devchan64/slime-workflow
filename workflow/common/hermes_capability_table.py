"""운영 대화와 직접 조회 화면이 공유하는 관리 기능 목록."""

CAPABILITY_EFFECT_LABELS = {'read': '조회',
 'write': '원본 저장',
 'enqueue': '대기열 접수',
 'recovery_possible': '상태 복구 가능',
 'cancel_request': '중지 요청',
 'local_bookkeeping': '상태 조회·로컬 잠금'}
CAPABILITY_GPU_LABELS = {'none': '사용 안 함',
 'exclusive': '배타 사용',
 'queued': '대기열 사용',
 'inspection': 'GPU 상태 조회 · 대기열 밖'}
CAPABILITY_INTERFACE_LABELS = {'gui': '화면', 'mcp': 'Codex MCP', 'isolated_fixed_bridge': '격리 조회'}
CAPABILITY_RETRY_LABELS = {'safe': '같은 요청 재시도 가능',
 'request_id': '같은 접수 ID',
 'request_id_or_unknown': '같은 ID · 불확실 시 확인',
 'check_status': '상태 확인'}


def _format_capability_row(capability_record: dict, capability_command_id: str, capability_interface_names: list[str]) -> list[str]:
    """화면과 운영 대화가 공유하는 8열 순서를 유지하고 미등록 분류는 원문으로 표시한다."""
    required_input_names = ', '.join(capability_record['required']) or '없음'
    optional_input_names = ', '.join(capability_record.get('optional', [])) or '없음'
    return [
        capability_record['label'],
        capability_command_id,
        ', '.join(
            CAPABILITY_INTERFACE_LABELS.get(current_interface_name, current_interface_name)
            for current_interface_name in capability_interface_names
        ),
        f'필수: {required_input_names} · 선택: {optional_input_names}',
        CAPABILITY_EFFECT_LABELS.get(capability_record['effect'], capability_record['effect']),
        CAPABILITY_GPU_LABELS.get(capability_record['gpu'], capability_record['gpu']),
        CAPABILITY_RETRY_LABELS.get(capability_record['retry'], capability_record['retry']),
        capability_record['note'],
    ]


def format_capability_table(current_catalog_record: dict, current_search_text: str = "") -> tuple[list[list[str]], str]:
    """게이트웨이 명령 뒤에 MCP 전용 도구를 붙이고 화면에 표시하는 모든 열을 검색한다."""
    all_capability_rows = [
        _format_capability_row(gateway_command_record, gateway_command_record['command'], gateway_command_record['interfaces'])
        for gateway_command_record in current_catalog_record['records']
    ]
    for mcp_tool_record in current_catalog_record.get('mcp_only_tools', []):
        all_capability_rows.append(_format_capability_row(mcp_tool_record, mcp_tool_record['name'], ['mcp']))

    if not isinstance(current_search_text, str) or len(current_search_text) > 100:
        raise ValueError('검색어는 100자 이하여야 합니다.')
    normalized_search_text = current_search_text.strip().casefold()
    matching_capability_rows = [
        capability_table_row for capability_table_row in all_capability_rows
        if not normalized_search_text or normalized_search_text in ' '.join(capability_table_row).casefold()
    ]
    capability_status_text = (
        f'기능 {len(matching_capability_rows)}개 / 전체 {len(all_capability_rows)}개 · '
        '작업 변경은 각 확인 절차와 서비스 검증을 따릅니다. MCP 표시는 서버 구현 기준입니다. '
        '현재 Codex 연결의 도구 목록에 없으면 MCP를 다시 연결하세요.'
    )
    unlisted_command_names = current_catalog_record.get('unlisted_commands', [])
    if unlisted_command_names:
        capability_status_text += ' 목록에 없는 등록 명령: ' + ', '.join(unlisted_command_names) + ' · 지원 여부 확인 필요'
    return matching_capability_rows, capability_status_text

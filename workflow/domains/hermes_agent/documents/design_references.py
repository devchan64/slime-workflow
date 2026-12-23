"""설계 원문 경로나 규칙 ID의 유출·유입 링크를 근거 줄 및 판본과 함께 조회한다."""
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from .documents import DOCUMENT_LINK_PATTERN, is_story_archive, scan_workspace_documents


def rule_documents(entries):
    """설계 등록부에 명시된 규칙별 대표 사양을 선택한다."""
    import yaml
    from .documents import UniqueDocumentLoader

    registry = entries.get('system/registry.yaml')
    if registry is not None:
        systems = yaml.load(registry['text'], Loader=UniqueDocumentLoader)['systems']
        rules = {}
        for system in systems:
            identifier, path = system['id'], system['spec']
            if identifier in rules or path not in entries or not Path(path).name.startswith(identifier + '-'):
                raise ValueError(f'규칙 등록부의 대표 사양을 확인하세요: {identifier}')
            rules[identifier] = entries[path]
        return rules
    rules = {}
    for path, entry in entries.items():
        match = re.fullmatch(r'(SYS-[0-9]{4})-.+\.md', Path(path).name)
        if match:
            if match[1] in rules:
                raise ValueError(f'대표 사양을 선택할 등록부가 필요합니다: {match[1]}')
            rules[match[1]] = entry
    return rules


def read_design_references(workspace_config_values, reference_lookup_request):
    if not isinstance(reference_lookup_request, dict) or set(reference_lookup_request) - {'target','offset'}:
        raise ValueError('설계 참조 조회 필드 오류')
    requested_document_target = reference_lookup_request.get('target')
    requested_page_offset = reference_lookup_request.get('offset', 0)
    if (not isinstance(requested_document_target, str) or not requested_document_target
            or len(requested_document_target) > 512 or type(requested_page_offset) is not int or requested_page_offset < 0):
        raise ValueError('설계 문서 경로 또는 규칙 ID와 페이지 위치를 확인하세요.')
    design_document_entries = scan_workspace_documents(
        workspace_config_values, include_story_archive=is_story_archive(requested_document_target))
    if re.fullmatch(r'SYS-[0-9]{4}', requested_document_target):
        spec = rule_documents(design_document_entries).get(requested_document_target)
        if spec is None:
            raise ValueError('등록된 규칙 원본이 없습니다.')
        requested_document_target = spec['path']
    if requested_document_target not in design_document_entries:
        raise ValueError('조회 범위에 없는 문서입니다.')
    design_document_root = Path(workspace_config_values['document_root'])
    matching_reference_rows = []
    for source_document_path, source_document_entry in sorted(design_document_entries.items()):
        if source_document_path != requested_document_target and requested_document_target not in source_document_entry['links']:
            continue
        source_parent_path = (design_document_root / source_document_path).parent
        for source_line_number, source_line_text in enumerate(source_document_entry['text'].splitlines(), 1):
            for link_text_match in DOCUMENT_LINK_PATTERN.finditer(source_line_text):
                target_url_parts = urlsplit(link_text_match[1])
                if target_url_parts.scheme or not target_url_parts.path:
                    continue
                resolved_target_path = (source_parent_path / unquote(target_url_parts.path)).resolve()
                if not resolved_target_path.is_relative_to(design_document_root):
                    continue
                target_document_path = resolved_target_path.relative_to(design_document_root).as_posix()
                if (target_document_path not in design_document_entries
                        or requested_document_target not in (source_document_path,target_document_path)):
                    continue
                matching_reference_rows.append({'source':source_document_path,'target':target_document_path,
                                                'line':source_line_number,'citation':link_text_match[0][:512],
                                                'source_hash':source_document_entry['hash']})
    page_end_offset = requested_page_offset + 20
    return {'target':requested_document_target,'title':design_document_entries[requested_document_target]['title'],
            'revision':design_document_entries[requested_document_target]['hash'],'total':len(matching_reference_rows),
            'references':matching_reference_rows[requested_page_offset:page_end_offset],
            'next_offset':page_end_offset if page_end_offset < len(matching_reference_rows) else None}

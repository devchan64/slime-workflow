"""비공개 문서 스냅샷·경로·문단과 승인 전 변경을 엄격하게 관리한다."""
from .document_fields import (
    DESIGN_DATA_ROOT_FIELD,
    DOCUMENT_ROOT_FIELD,
    DOCUMENT_TEXT_FIELD,
    LORE_DOCUMENT_ROOT_FIELD,
    MARKDOWN_SUFFIX,
    STORY_DOCUMENT_ROOT_FIELD,
    SYSTEM_DOCUMENT_ROOT_FIELD,
)
from contextlib import contextmanager
from hashlib import sha256
from workflow.common.story_paths import CHARACTER_STORY
from pathlib import Path
from urllib.parse import unquote, urlsplit
import fcntl
import json
import os
import re
import tempfile
import yaml

GITHUB_LINK_SCHEME = 'https'
GITHUB_LINK_HOST = 'github.com'
LEGACY_DESIGN_REPOSITORY = 'slime-server-private'
GITHUB_MAIN_PATH = '/devchan64/{repository}/blob/main/'
DESIGN_DOCUMENT_DIRECTORY = 'docs/design/'
DESIGN_DATA_DIRECTORY = 'data/design/'
PROTECTED_DOCUMENT_NAMES = {'README.md', 'CATALOG.md', 'MANAGEMENT.md', 'SUMMARY.md'}

WORKFLOW_REPOSITORY_ROOT=Path(__file__).resolve().parents[4]
DEFAULT_WORKSPACE_CONFIG=WORKFLOW_REPOSITORY_ROOT/'.local/writer-agent/workspace.yaml'
WORKSPACE_REQUIRED_FIELDS={'schema_version',DOCUMENT_ROOT_FIELD,'state_root','write_roots','excluded_roots','protected_paths','catalog_path'}
MAXIMUM_DOCUMENT_BYTES=2_000_000
MAXIMUM_CHUNK_CHARACTERS=2400
MINIMUM_DUPLICATE_CHARACTERS=100
DOCUMENT_LINK_PATTERN=re.compile(r'!?\[[^\]\n]*\]\(([^\s)]+)\)')

class UniqueDocumentLoader(getattr(yaml, 'CSafeLoader', yaml.SafeLoader)):
    pass

def construct_unique_mapping(current_yaml_loader,current_mapping_node):
    current_mapping_values={}
    for current_key_node,current_value_node in current_mapping_node.value:
        current_key_text=current_yaml_loader.construct_object(current_key_node,deep=True)
        if current_key_text in current_mapping_values:raise ValueError(f'중복 YAML 키: {current_key_text}')
        current_mapping_values[current_key_text]=current_yaml_loader.construct_object(current_value_node,deep=True)
    return current_mapping_values
UniqueDocumentLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,construct_unique_mapping)

def parse_unique_json(current_source_text):
    def collect_unique_fields(current_field_pairs):
        current_result_values={}
        for current_field_name,current_field_value in current_field_pairs:
            if current_field_name in current_result_values:raise ValueError(f'중복 JSON 필드: {current_field_name}')
            current_result_values[current_field_name]=current_field_value
        return current_result_values
    def reject_invalid_constant(current_constant_name):
        raise ValueError(f'유한수가 아닌 JSON 값: {current_constant_name}')
    return json.loads(current_source_text,object_pairs_hook=collect_unique_fields,parse_constant=reject_invalid_constant)

def calculate_content_hash(current_source_bytes):
    return sha256(current_source_bytes).hexdigest()

def read_yaml_document(current_document_path):
    return yaml.load(current_document_path.read_text(),Loader=UniqueDocumentLoader)

def write_atomic_bytes(current_document_path,current_source_bytes):
    current_document_path.parent.mkdir(parents=True,exist_ok=True)
    current_file_handle,current_temporary_name=tempfile.mkstemp(prefix='.writer-',dir=current_document_path.parent)
    try:
        with os.fdopen(current_file_handle,'wb') as current_output_stream:
            current_output_stream.write(current_source_bytes)
            current_output_stream.flush()
            os.fsync(current_output_stream.fileno())
        os.replace(current_temporary_name,current_document_path)
    finally:
        Path(current_temporary_name).unlink(missing_ok=True)

def save_yaml_document(current_document_path,current_document_values):
    write_atomic_bytes(current_document_path,yaml.safe_dump(current_document_values,allow_unicode=True,sort_keys=False).encode())

def resolve_document_path(current_root_path,current_relative_path):
    if not isinstance(current_relative_path,str) or not current_relative_path or '\\' in current_relative_path:raise ValueError('문서 상대 경로가 필요합니다.')
    current_relative_value=Path(current_relative_path)
    if current_relative_value.is_absolute() or any(current_part_value.startswith('.') for current_part_value in current_relative_value.parts):raise ValueError('숨김·상위·절대 경로 금지')
    current_target_path=current_root_path/current_relative_value
    for current_parent_path in [current_target_path,*current_target_path.parents]:
        if current_parent_path==current_root_path:break
        if current_parent_path.is_symlink():raise ValueError('심볼릭 링크 문서 금지')
    if not current_target_path.resolve().is_relative_to(current_root_path.resolve()):raise ValueError('문서 루트 이탈')
    return current_target_path

def load_workspace_config(current_config_path=DEFAULT_WORKSPACE_CONFIG):
    current_config_values=read_yaml_document(current_config_path)
    if not isinstance(current_config_values,dict) or (set(current_config_values) - set(REFERENCE_ROOTS) - {STORY_DOCUMENT_ROOT_FIELD})!=WORKSPACE_REQUIRED_FIELDS or type(current_config_values['schema_version']) is not int or current_config_values['schema_version']!=1:raise ValueError('작업 공간 설정 필드·버전 오류')
    for current_field_name in (DOCUMENT_ROOT_FIELD,'state_root'):
        current_path_text=current_config_values[current_field_name]
        if not isinstance(current_path_text,str) or not Path(current_path_text).is_absolute():raise ValueError('문서·상태 루트에는 절대 경로가 필요합니다.')
        current_config_values[current_field_name]=str(Path(current_path_text).resolve())
    current_document_root=Path(current_config_values[DOCUMENT_ROOT_FIELD])
    current_state_root=Path(current_config_values['state_root'])
    if not current_document_root.is_dir():raise ValueError('설정된 문서 폴더가 없거나 접근할 수 없습니다. 작업 공간 설정을 확인하세요.')
    if current_state_root==current_document_root or current_document_root.is_relative_to(current_state_root):raise ValueError('문서·상태 루트 분리 오류')
    other_roots = [current_document_root, current_state_root]
    for field, (_, marker, _) in REFERENCE_ROOTS.items():
        if field not in current_config_values:
            continue
        value = current_config_values[field]
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ValueError(f'{field}에 문서 저장소의 절대 경로가 필요합니다.')
        root = Path(value).resolve()
        if any(root.is_relative_to(other) or other.is_relative_to(root) for other in other_roots):
            raise ValueError('참조 저장소는 다른 문서·상태 루트와 분리하세요.')
        if not resolve_document_path(root, marker).is_file():
            raise ValueError(f'참조 저장소의 기준 파일이 없습니다: {marker}')
        current_config_values[field] = str(root)
        other_roots.append(root)
    if STORY_DOCUMENT_ROOT_FIELD in current_config_values:
        value = current_config_values[STORY_DOCUMENT_ROOT_FIELD]
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ValueError('스토리 저장소의 절대 경로가 필요합니다.')
        story_root = Path(value).resolve()
        if str(story_root) != current_config_values.get(LORE_DOCUMENT_ROOT_FIELD):
            raise ValueError('스토리 원본은 연결한 세계관 저장소에 있어야 합니다.')
        if not resolve_document_path(story_root, 'world/character-story/README.md').is_file():
            raise ValueError('스토리 원고 폴더를 확인하세요.')
        current_config_values[STORY_DOCUMENT_ROOT_FIELD] = str(story_root)
    for current_field_name in ('write_roots','excluded_roots','protected_paths'):
        current_path_values=current_config_values[current_field_name]
        if not isinstance(current_path_values,list) or any(not isinstance(current_path_value,str) for current_path_value in current_path_values) or len(set(current_path_values))!=len(current_path_values):raise ValueError('경로 목록 오류')
        for current_path_value in current_path_values:resolve_document_path(current_document_root,current_path_value)
    current_catalog_path=current_config_values['catalog_path']
    if current_catalog_path is not None:
        if not isinstance(current_catalog_path,str) or not current_catalog_path.endswith(MARKDOWN_SUFFIX):raise ValueError('목록 경로 오류')
        if not resolve_document_path(current_document_root,current_catalog_path).is_file():raise ValueError('목록 파일이 없습니다.')
    # 보관본에는 문서 수정 권한을 부여하지 않는다.
    if (current_document_root.parent.parent / 'git-tree.txt').is_file():
        if current_config_values['write_roots'] or current_state_root.is_relative_to(current_document_root.parent.parent):
            raise ValueError('보관본은 읽기 전용이며 상태 경로는 외부에 두어야 합니다.')
    elif not current_config_values['write_roots']:
        raise ValueError('쓰기 허용 루트가 필요합니다.')
    current_state_root.mkdir(parents=True,exist_ok=True)
    return current_config_values

def is_path_within(current_relative_path,current_root_values):
    return any(current_relative_path==current_root_value or current_relative_path.startswith(current_root_value.rstrip('/')+'/') for current_root_value in current_root_values)

STORY_ARCHIVES = frozenset(('history', 'reviews', 'episode-reviews'))


def is_story_archive(path):
    """이관 전 검수 기록과 작품별 보관 폴더 모두 일반 집필에서 제외한다."""
    return is_path_within(path, (CHARACTER_STORY,)) and any(
        part in STORY_ARCHIVES for part in Path(path).parts[2:]
    )


# 운영자가 연결한 저장소에서 이관이 끝난 경로만 읽는다.
SYSTEM_MARKDOWN_ROOTS = ('overview', 'gameplay', 'ideas', 'frontend/interface', 'world/battlefields')
DESIGN_DATA_FOLDERS = ('world', 'world-expansion', 'gameplay')
REFERENCE_ROOTS = {
    DESIGN_DATA_ROOT_FIELD: (LEGACY_DESIGN_REPOSITORY, 'world-expansion/index.yaml', ()),
    SYSTEM_DOCUMENT_ROOT_FIELD: ('slime-system-docs', 'system/registry.yaml', ('system', 'ssot')),
    LORE_DOCUMENT_ROOT_FIELD: ('slime-lore', 'world/README.md', (
        'world/README.md', 'world/cities', 'world/society', 'world/economy',
        'world/ecology', 'world/decisions')),
}


STORY_DIRECTORIES = (CHARACTER_STORY, 'world/stories')
STORY_REGISTER_PATH = CHARACTER_STORY + '/classification.yaml'


def document_owner(config, path):
    # 발행 등록부와 세계관 원고는 각 소유 경로를 유지한다.
    if (config.get(DESIGN_DATA_ROOT_FIELD) and path.endswith('.yaml')
            and is_path_within(path, DESIGN_DATA_FOLDERS)
            and not is_path_within(path, STORY_DIRECTORIES)):
        return DESIGN_DATA_ROOT_FIELD
    if (config.get(SYSTEM_DOCUMENT_ROOT_FIELD) and path.endswith(MARKDOWN_SUFFIX)
            and is_path_within(path, SYSTEM_MARKDOWN_ROOTS)):
        return SYSTEM_DOCUMENT_ROOT_FIELD
    if (config.get(STORY_DOCUMENT_ROOT_FIELD) and path != STORY_REGISTER_PATH
            and is_path_within(path, STORY_DIRECTORIES)):
        return STORY_DOCUMENT_ROOT_FIELD
    for field, (_, _, paths) in REFERENCE_ROOTS.items():
        if config.get(field) and is_path_within(path, paths):
            return field
    return DOCUMENT_ROOT_FIELD


def resolve_workspace_read(config, relative_path):
    return resolve_document_path(Path(config[document_owner(config, relative_path)]), relative_path)


def workspace_sources(config):
    root = Path(config[DOCUMENT_ROOT_FIELD])
    for path in root.rglob('*'):
        yield root, path
    if config.get(STORY_DOCUMENT_ROOT_FIELD):
        story_root = Path(config[STORY_DOCUMENT_ROOT_FIELD])
        for folder in STORY_DIRECTORIES:
            for path in resolve_document_path(story_root, folder).rglob('*'):
                yield story_root, path
    for field, (_, _, paths) in REFERENCE_ROOTS.items():
        if not config.get(field):
            continue
        reference = Path(config[field])
        if field == DESIGN_DATA_ROOT_FIELD:
            for folder in DESIGN_DATA_FOLDERS:
                for path in resolve_document_path(reference, folder).rglob('*.yaml'):
                    yield reference, path
        if field == SYSTEM_DOCUMENT_ROOT_FIELD:
            for folder in SYSTEM_MARKDOWN_ROOTS:
                for path in resolve_document_path(reference, folder).rglob('*.md'):
                    yield reference, path
        for relative in paths:
            entry = resolve_document_path(reference, relative)
            if entry.is_file():
                yield reference, entry
            else:
                for path in entry.rglob('*'):
                    yield reference, path


def link_owner(config, path):
    field = document_owner(config, path)
    return LORE_DOCUMENT_ROOT_FIELD if field == STORY_DOCUMENT_ROOT_FIELD else field


def document_link(config, source, link):
    """세 저장소의 링크를 색인에서 사용하는 논리 경로로 변환한다."""
    url = urlsplit(link)
    if not url.path:
        return None
    if url.scheme or url.netloc:
        if url.scheme != GITHUB_LINK_SCHEME or url.netloc != GITHUB_LINK_HOST:
            return None
        legacy_root = GITHUB_MAIN_PATH.format(repository=LEGACY_DESIGN_REPOSITORY)
        prefixes = {DOCUMENT_ROOT_FIELD: legacy_root + DESIGN_DOCUMENT_DIRECTORY}
        for field, (repo, _, _) in REFERENCE_ROOTS.items():
            if config.get(field):
                suffix = DESIGN_DATA_DIRECTORY if field == DESIGN_DATA_ROOT_FIELD else ''
                prefixes[field] = GITHUB_MAIN_PATH.format(repository=repo) + suffix
        if len(prefixes) == 1:
            return None
        for field, prefix in prefixes.items():
            if url.path.startswith(prefix):
                relative = unquote(url.path[len(prefix):])
                if (not Path(relative).is_absolute() and '..' not in Path(relative).parts
                        and link_owner(config, relative) == field):
                    return relative
        return None
    field = link_owner(config, source)
    root = Path(config[field])
    target = ((root / source).parent / unquote(url.path)).resolve()
    if target.is_relative_to(root):
        relative = target.relative_to(root).as_posix()
        if link_owner(config, relative) == field:
            return relative
    if field == DOCUMENT_ROOT_FIELD and config.get(DESIGN_DATA_ROOT_FIELD):
        data_root = Path(config[DESIGN_DATA_ROOT_FIELD])
        if target.is_relative_to(data_root):
            relative = target.relative_to(data_root).as_posix()
            if document_owner(config, relative) == DESIGN_DATA_ROOT_FIELD:
                return relative
    return None


def allow_document_write(current_config_values,current_relative_path):
    owner = document_owner(current_config_values, current_relative_path)
    if owner == STORY_DOCUMENT_ROOT_FIELD:
        # 신규 문서와 색인 발행은 세계관 저장소에서 수행한다.
        if (not resolve_workspace_read(current_config_values, current_relative_path).is_file()
                or re.search(r'-r[0-9]+(?:[.][0-9]+)?[.]md$', current_relative_path)):
            return False
    elif owner != DOCUMENT_ROOT_FIELD:
        return False
    if is_story_archive(current_relative_path):
        return False
    return (
        current_relative_path.endswith(MARKDOWN_SUFFIX)
        and Path(current_relative_path).name not in PROTECTED_DOCUMENT_NAMES
        and is_path_within(current_relative_path, current_config_values['write_roots'])
        and not is_path_within(
            current_relative_path,
            current_config_values['protected_paths'] + current_config_values['excluded_roots'],
        )
    )


@contextmanager
def lock_workspace_state(current_config_values):
    with (Path(current_config_values['state_root'])/'workspace.lock').open('a') as current_lock_stream:
        try:fcntl.flock(current_lock_stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as current_lock_error:raise RuntimeError('다른 학습·작성·적용 작업이 실행 중입니다.') from current_lock_error
        try:yield
        finally:fcntl.flock(current_lock_stream,fcntl.LOCK_UN)

def scan_workspace_documents(current_config_values, *, include_story_archive=False):
    """이력·후보는 명시적 참조 조회에서만 읽고 현행 검색과 제안에서 제외한다."""
    current_document_root=Path(current_config_values[DOCUMENT_ROOT_FIELD])
    current_state_root=Path(current_config_values['state_root'])
    current_document_entries={}
    for source_root, current_document_path in sorted(workspace_sources(current_config_values)):
        current_relative_path=current_document_path.relative_to(source_root).as_posix()
        if not include_story_archive and is_story_archive(current_relative_path):
            continue
        if any(current_part_name.startswith('.') for current_part_name in Path(current_relative_path).parts) or current_document_path.resolve().is_relative_to(current_state_root) or is_path_within(current_relative_path,current_config_values['excluded_roots']):continue
        if current_document_path.suffix not in {MARKDOWN_SUFFIX,'.yaml','.yml'} or not current_document_path.is_file():continue
        if resolve_workspace_read(current_config_values, current_relative_path) != current_document_path:
            raise ValueError(f'이관된 문서가 기존 경로에 남아 있습니다: {current_relative_path}')
        current_source_bytes=current_document_path.read_bytes()
        if len(current_source_bytes)>MAXIMUM_DOCUMENT_BYTES:raise ValueError(f'문서 크기 제한 초과: {current_relative_path}')
        current_source_text=current_source_bytes.decode('utf-8')
        if current_document_path.suffix!=MARKDOWN_SUFFIX:yaml.load(current_source_text,Loader=UniqueDocumentLoader)
        current_title_match=re.search(r'^# +(.+)',current_source_text,re.M)
        current_link_paths=[]
        for current_link_target in DOCUMENT_LINK_PATTERN.findall(current_source_text):
            relative_target = document_link(current_config_values, current_relative_path, current_link_target)
            if relative_target and (include_story_archive or not is_story_archive(relative_target)):
                current_link_paths.append(relative_target)
        current_document_entries[current_relative_path]={'path':current_relative_path,'hash':calculate_content_hash(current_source_bytes),'title':current_title_match.group(1) if current_title_match else current_document_path.stem,DOCUMENT_TEXT_FIELD:current_source_text,'links':sorted(set(current_link_paths)),'writable':allow_document_write(current_config_values,current_relative_path),'incoming':0}
    if not current_document_entries:raise ValueError('학습할 Markdown·YAML 문서가 없습니다.')
    for current_document_entry in current_document_entries.values():
        for current_link_path in current_document_entry['links']:
            if current_link_path in current_document_entries:current_document_entries[current_link_path]['incoming']+=1
    return current_document_entries

def chunk_document_blocks(current_document_entry):
    """문단을 보존하고 긴 블록은 검색 청크만 분리한다. 삭제 후보는 일반 산문만 허용한다."""
    current_source_text=current_document_entry[DOCUMENT_TEXT_FIELD]
    current_block_ranges=[]
    current_block_start=0
    current_line_offset=0
    current_fence_marker=None
    for current_line_text in current_source_text.splitlines(keepends=True):
        current_fence_match=re.match(r'^\s*(`{3,}|~{3,})',current_line_text)
        if current_fence_match:
            if current_fence_marker is None:current_fence_marker=current_fence_match.group(1)[0]
            elif current_fence_match.group(1)[0]==current_fence_marker:current_fence_marker=None
        current_line_offset+=len(current_line_text)
        if not current_line_text.strip() and current_fence_marker is None:
            if current_source_text[current_block_start:current_line_offset].strip():current_block_ranges.append((current_block_start,current_line_offset))
            current_block_start=current_line_offset
    if current_source_text[current_block_start:].strip():current_block_ranges.append((current_block_start,len(current_source_text)))
    current_chunk_entries=[]
    current_heading_text=current_document_entry['title']
    current_heading_stack=[]
    for current_start_offset,current_end_offset in current_block_ranges:
        current_block_text=current_source_text[current_start_offset:current_end_offset]
        current_heading_match=re.match(r'^(#{1,6}) +(.+)',current_block_text)
        if current_heading_match:
            current_heading_level=len(current_heading_match.group(1))
            current_heading_stack=[current_heading_entry for current_heading_entry in current_heading_stack if current_heading_entry[0]<current_heading_level]
            current_heading_stack.append((current_heading_level,current_heading_match.group(2)))
            current_heading_text=' / '.join(current_heading_entry[1] for current_heading_entry in current_heading_stack)
        current_removable_flag=(current_document_entry['writable'] and MINIMUM_DUPLICATE_CHARACTERS<=len(current_block_text.strip())<=MAXIMUM_CHUNK_CHARACTERS and not re.search(r'^\s*(?:[#>|`~]|[-*+] |\d+[.)] )',current_block_text,re.M) and not re.search(r'확정|승인|SSOT|채택|상태:',current_document_entry['title']+'\n'+current_heading_text+'\n'+current_block_text) and not DOCUMENT_LINK_PATTERN.search(current_block_text))
        for current_chunk_start in range(current_start_offset,current_end_offset,MAXIMUM_CHUNK_CHARACTERS):
            current_chunk_end=min(current_end_offset,current_chunk_start+MAXIMUM_CHUNK_CHARACTERS)
            current_chunk_text=current_source_text[current_chunk_start:current_chunk_end]
            current_chunk_identifier=sha256((current_document_entry['path']+':'+str(current_chunk_start)+':'+current_chunk_text).encode()).hexdigest()[:24]
            current_chunk_entries.append({'id':current_chunk_identifier,'path':current_document_entry['path'],'heading':current_heading_text,'start':current_chunk_start,'end':current_chunk_end,'text':current_chunk_text,'removable':current_removable_flag,'incoming':current_document_entry['incoming']})
    return current_chunk_entries

def snapshot_document_hashes(current_document_entries):
    return {current_path_text:current_document_entry['hash'] for current_path_text,current_document_entry in current_document_entries.items()}

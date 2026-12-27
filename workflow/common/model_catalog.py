"""Versioned model declarations joined with explicitly separate observations."""
from workflow.common.model_survey_contract import (
    CONTENT_MATCHES, CONTENT_STATES, CONTENT_UNAVAILABLE,
    IDENTITY_CHANGED, IDENTITY_MATCHES, IDENTITY_UNAVAILABLE,
    LINK_PRESENT, LINK_STATES, LINK_UNKNOWN,
)
from workflow.common.model_catalog_ids import MODELS_DIRECTORY
from workflow.common.model_retention_contract import (
    MINIMAX_CACHE_COMPONENT,
    ORIGINAL_DIRECTORY,
    retained_original_path,
    RETENTION_TRANSACTION,
    SOURCE_COPY_VERIFICATION,
    TRELLIS_DINO_COMPONENT,
    TRELLIS_IMAGE_COMPONENT,
)
import json
import posixpath
from pathlib import Path, PurePosixPath
import re
import stat

NESTED_MODEL_PREFIX = MODELS_DIRECTORY + '/'
CATALOG = Path(__file__).resolve().parents[1] / 'catalog' / 'models.json'
DEFAULT_MODEL_ROOT = Path(__file__).resolve().parents[2] / '.model'
SURVEY_DIR = DEFAULT_MODEL_ROOT.parent / '.local/model-catalog/surveys'
DUPLICATE_SURVEY = DEFAULT_MODEL_ROOT.parent / '.local/model-catalog/duplicate-observations.json'
IDENTIFIER = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
SERVICE_IDENTIFIER = re.compile(r'^[a-z0-9]+(?:[.-][a-z0-9]+)*$')
KINDS = {'model', 'shared', 'cache', 'collection'}


def valid_license_source_url(url):
    """공식 Apache 원문, 고정 GitHub 원본 또는 Ollama 해시 블롭을 허용한다."""
    if url == 'https://www.apache.org/licenses/LICENSE-2.0.txt':
        return True
    if url == 'https://gemma.ai/resources/terms/':
        return True
    if not isinstance(url, str):
        return False
    if re.fullmatch(r'https://registry\.ollama\.ai/v2/library/[a-z0-9][a-z0-9_-]*/blobs/sha256:[0-9a-f]{64}', url):
        return True
    match = re.fullmatch(r'https://raw\.githubusercontent\.com/([A-Za-z0-9][A-Za-z0-9_.-]*)/([A-Za-z0-9][A-Za-z0-9_.-]*)/([0-9a-f]{40})/([A-Za-z0-9_.\-/]+)', url)
    return bool(match and all(part not in ('', '.', '..') for part in match.group(4).split('/')))


def validate_catalog(value):
    if not isinstance(value, dict) or value.get('schema_version') != 1 or not isinstance(value.get('components'), list):
        raise ValueError('지원하지 않는 카탈로그 형식입니다.')
    ids, paths = set(), set()
    for component in value['components']:
        if not isinstance(component, dict):
            raise ValueError('구성요소 형식이 올바르지 않습니다.')
        identifier, label, path = component.get('id'), component.get('label'), component.get('path')
        if not isinstance(identifier, str) or not IDENTIFIER.fullmatch(identifier) or identifier in ids:
            raise ValueError('구성요소 ID가 올바르지 않거나 중복됩니다.')
        if not isinstance(label, str) or not label.strip() or component.get('kind') not in KINDS:
            raise ValueError('구성요소 이름 또는 종류가 올바르지 않습니다.')
        if not isinstance(path, str) or not path or '\\' in path or '\x00' in path:
            raise ValueError('구성요소 경로가 올바르지 않습니다.')
        normalized = PurePosixPath(path)
        if normalized.is_absolute() or '..' in normalized.parts or normalized.as_posix() != path or path == '.' or path in paths:
            raise ValueError('구성요소 경로가 올바르지 않거나 중복됩니다.')
        services = component.get('services')
        if not isinstance(services, list) or any(not isinstance(s, str) or not SERVICE_IDENTIFIER.fullmatch(s) for s in services) or len(set(services)) != len(services):
            raise ValueError('서비스 관계가 올바르지 않습니다.')
        optional = component.get('optional_services', [])
        if not isinstance(optional, list) or any(not isinstance(s, str) or s not in services for s in optional) or len(set(optional)) != len(optional):
            raise ValueError('선택적 서비스 관계가 올바르지 않습니다.')
        if any(component.get(key) is not None and (not isinstance(component[key], str) or not component[key].strip()) for key in ('source', 'revision')):
            raise ValueError('출처 또는 리비전이 올바르지 않습니다.')
        if component.get('usage_note') is not None and (not isinstance(component['usage_note'], str) or not component['usage_note'].strip()):
            raise ValueError('사용 설명이 올바르지 않습니다.')
        license_download = component.get('license_download')
        if license_download is not None:
            if (not isinstance(license_download, dict) or set(license_download) not in ({'profiles', 'files'}, {'profiles', 'files', 'license'})
                    or (license_download.get('license') is not None and license_download['license'] not in ('apache-2.0', 'mit', 'gemma'))
                    or not isinstance(license_download['profiles'], list) or not license_download['profiles']
                    or any(not isinstance(p, str) or not IDENTIFIER.fullmatch(p) for p in license_download['profiles'])
                    or len(set(license_download['profiles'])) != len(license_download['profiles'])
                    or not isinstance(license_download['files'], list) or not license_download['files']):
                raise ValueError('라이선스 다운로드 선언이 올바르지 않습니다.')
            names = set()
            for entry in license_download['files']:
                if (not isinstance(entry, dict) or set(entry) not in ({'path', 'size', 'sha256'}, {'path', 'size', 'sha256', 'source_url'}, {'path', 'size', 'sha256', 'source'})
                        or ('source_url' in entry and not valid_license_source_url(entry['source_url']))
                        or (isinstance(entry.get('source_url'), str) and entry['source_url'].startswith('https://registry.ollama.ai/')
                            and entry['source_url'].rsplit(':', 1)[-1] != entry.get('sha256'))):
                    raise ValueError('라이선스 파일 선언이 올바르지 않습니다.')
                source = entry.get('source')
                if source is not None:
                    if (not isinstance(source, dict) or set(source) != {'repository', 'revision', 'path'}
                            or not isinstance(source['repository'], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*', source['repository'])
                            or not isinstance(source['revision'], str) or not re.fullmatch(r'[0-9a-f]{40}', source['revision'])
                            or not isinstance(source['path'], str) or not source['path'] or '\\' in source['path'] or '\x00' in source['path']
                            or PurePosixPath(source['path']).is_absolute() or PurePosixPath(source['path']).as_posix() != source['path']
                            or any(part in ('', '.', '..') for part in source['path'].split('/'))):
                        raise ValueError('라이선스 파일 공급처가 올바르지 않습니다.')
                elif 'source_url' not in entry and (not component.get('source') or not re.fullmatch(r'[0-9a-f]{40}', component.get('revision') or '')):
                    raise ValueError('라이선스 파일의 공급처 또는 리비전이 없습니다.')
                name = entry['path']
                if (not isinstance(name, str) or not name or '\\' in name or '\x00' in name
                        or PurePosixPath(name).is_absolute() or PurePosixPath(name).as_posix() != name
                        or any(part in ('', '.', '..') for part in name.split('/')) or name in names
                        or type(entry['size']) is not int or not 0 < entry['size'] <= 1024 * 1024
                        or not isinstance(entry['sha256'], str) or not re.fullmatch(r'[0-9a-f]{64}', entry['sha256'])):
                    raise ValueError('라이선스 파일 경로 또는 해시가 올바르지 않습니다.')
                names.add(name)
        ids.add(identifier)
        paths.add(path)
    return value


def read_catalog(path=CATALOG):
    with Path(path).open(encoding='utf-8') as stream:
        return validate_catalog(json.load(stream))


def declared_version(component):
    """Expose only explicitly declared revisions; presence is not verification."""
    if not component.get('source') or not component.get('revision'):
        return None
    return {'id': f"{component['id']}@{component['source']}@{component['revision']}",
            'source': component['source'], 'revision': component['revision'],
            'origin': 'catalog_declaration', 'installation_match': 'unknown'}


def read_retained_copy_record(directory, component_id):
    """복사 당시 기록만 읽는다. DINO의 단일 파일 기록과 디렉터리 복사 기록은 검증 항목이 다르다."""
    from workflow.domains.trellis_experiment.offline_loader import DINO_FILENAME

    path = Path(directory) / RETENTION_TRANSACTION
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
            return None
        record = json.loads(path.read_text(encoding='utf-8'))
        source = f'.model/{component_id}'
        active = f'.model/{MODELS_DIRECTORY}/{component_id}'
        retained = retained_original_path(component_id)
        if (component_id == TRELLIS_DINO_COMPONENT
                and record.get('source') == source
                and record.get('retained') == retained
                and record.get('active') == f"{active}/{DINO_FILENAME}"
                and isinstance(record.get('sha256'), str) and re.fullmatch(r'[a-f0-9]{64}', record['sha256'])):
            return {'kind': 'recorded_fixed_sha256', 'sha256': record['sha256']}
        if (record.get('verification') != SOURCE_COPY_VERIFICATION
                or record.get('source') != source
                or record.get('active') != active
                or record.get('retained') != retained
                or type(record.get('file_count')) is not int or record['file_count'] <= 0):
            return None
        return {'kind': 'recorded_source_copy_sha256', 'file_count': record['file_count']}
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def _observed_link_status(status: object, target: str, resolved: str) -> str:
    """관측 기록만 읽으며 절대 경로나 루트 밖을 가리키는 링크의 존재를 보증하지 않는다."""
    if status not in LINK_STATES:
        return LINK_UNKNOWN
    outside = target.startswith('/') or resolved == '..' or resolved.startswith('../')
    if outside and status == LINK_PRESENT:
        return LINK_UNKNOWN
    return status


def read_survey_report(path=None, root=DEFAULT_MODEL_ROOT):
    """Read an optional previous inventory; never infer current disk usage."""
    try:
        if path is None:
            candidates = sorted(SURVEY_DIR.glob('????-??-??-*.json'), key=lambda value: value.stat().st_mtime_ns)
            if not candidates:
                return None
            path = candidates[-1]
        with Path(path).open(encoding='utf-8') as stream:
            report = json.load(stream)
        if (report.get('version') != 1 or Path(report.get('root', '')) != Path(root)
                or not isinstance(report.get('entries'), list)):
            return None
        entries = {}
        for entry in report['entries']:
            if not (isinstance(entry, dict) and isinstance(entry.get('path'), str)
                    and entry['path'] and entry['path'] not in entries
                    and all(type(entry.get(k)) is int and entry[k] >= 0
                            for k in ('files', 'logical_bytes', 'allocated_bytes', 'links', 'errors'))):
                return None
            entries[entry['path']] = {k: entry[k] for k in
                                      ('files', 'logical_bytes', 'allocated_bytes', 'links', 'errors')}
            partial_keys = ('partial_files', 'partial_allocated_bytes')
            if any(k in entry for k in partial_keys) and not all(type(entry.get(k)) is int and entry[k] >= 0 for k in partial_keys):
                return None
            if all(k in entry for k in partial_keys):
                entries[entry['path']].update({k: entry[k] for k in ('partial_files', 'partial_allocated_bytes')})
        changed_paths = report.get('changed_paths', [])
        if not isinstance(changed_paths, list) or any(not isinstance(path, str) or not path for path in changed_paths):
            return None
        for path, observation in entries.items():
            observation['changed'] = any(changed == path or changed.startswith(path + '/') for changed in changed_paths)
        links = []
        for link in report.get('links', []):
            if not isinstance(link, dict) or not isinstance(link.get('path'), str) or not isinstance(link.get('target'), str):
                continue
            link_path, target = link['path'], link['target']
            if target.startswith('/'):
                resolved = target
            else:
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(link_path), target))
            status = _observed_link_status(link.get('status'), target, resolved)
            links.append({'path': link_path, 'target': target, 'resolved': resolved, 'status': status})
        surveyed_roots = report.get('surveyed_roots', [])
        if not isinstance(surveyed_roots, list):
            surveyed_roots = []
        return {'finished_at': report.get('finished_at'), 'entries': entries, 'links': links,
                'surveyed_roots': [path for path in surveyed_roots if isinstance(path, str)],
                'changed': bool(report.get('changed_paths')), 'errors': bool(report.get('errors'))}
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def read_duplicate_survey(path=DUPLICATE_SURVEY, root=DEFAULT_MODEL_ROOT):
    """Expose a bounded historical report without turning it into a deletion decision."""
    try:
        path = Path(path)
        if path.is_symlink() or path.stat().st_size > 2 * 1024 * 1024:
            return None
        record = json.loads(path.read_text(encoding='utf-8'))
        if (not isinstance(record, dict) or record.get('version') != 1 or record.get('root') != str(root)
                or not isinstance(record.get('observed_at'), str) or not isinstance(record.get('groups'), list)
                or not isinstance(record.get('errors'), list)):
            return None
        groups = []
        for group in record['groups']:
            if (not isinstance(group, dict) or type(group.get('size')) is not int or group['size'] < 0
                    or not isinstance(group.get('paths'), list) or len(group['paths']) < 2):
                return None
            paths = []
            inodes = set()
            seen_paths = set()
            can_estimate = True
            for item in group['paths']:
                if (not isinstance(item, dict) or not isinstance(item.get('path'), str) or not item['path']
                        or item['path'].startswith('/') or '\\' in item['path'] or '\x00' in item['path']
                        or any(part in ('', '.', '..') for part in item['path'].split('/'))
                        or item['path'] in seen_paths
                        or item.get('state') not in CONTENT_STATES
                        or (item.get('via_link') is not None and type(item['via_link']) is not bool)):
                    return None
                seen_paths.add(item['path'])
                paths.append({'path': item['path'], 'state': item['state'], 'via_link': item.get('via_link')})
                if item['state'] != CONTENT_MATCHES or type(item.get('device')) is not int or type(item.get('inode')) is not int:
                    can_estimate = False
                else:
                    inodes.add((item['device'], item['inode']))
            groups.append({'size': group['size'], 'paths': paths,
                           'distinct_files': len(inodes) if can_estimate else None,
                           'duplicate_logical_bytes': group['size'] * max(0, len(inodes) - 1) if can_estimate else None})
        return {'observed_at': record['observed_at'], 'groups': groups, 'error_count': len(record['errors'])}
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def reconcile_catalog(catalog, survey):
    """Join top-level observations without inferring verification or deletion safety."""
    validate_catalog(catalog)
    if not isinstance(survey, dict) or survey.get('version') != 1 or not isinstance(survey.get('entries'), list):
        raise ValueError('조사 결과 형식이 올바르지 않습니다.')
    observed = {entry['path']: entry for entry in survey['entries'] if isinstance(entry, dict) and isinstance(entry.get('path'), str)}
    declared_paths = {PurePosixPath(item['path']).parts[0] for item in catalog['components']}
    return {'schema_version': 1, 'observed_at': survey.get('finished_at'),
            'components': [{'declaration': item, 'observation': observed.get(item['path'])}
                           for item in catalog['components']],
            'unclassified': [entry for name, entry in observed.items() if name not in declared_paths],
            'survey_errors': survey.get('errors', []),
            'note': '관측은 파일 검증이나 서비스 의존성 전체 확인을 뜻하지 않습니다.'}



from workflow.common.model_external_survey import EXTERNAL_GROUPS
EXTERNAL_SURVEY_DIR = DEFAULT_MODEL_ROOT.parent / '.local/model-catalog'


def read_external_weight_survey(path=None):
    """Read a bounded historical external-path survey without checking live files."""
    try:
        if path is None:
            candidates = sorted(EXTERNAL_SURVEY_DIR.glob('external-weight-observations-*.json'),
                                key=lambda item: item.stat().st_mtime_ns)
            if not candidates:
                return None
            path = candidates[-1]
        path = Path(path)
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 2 * 1024 * 1024:
            return None
        record = json.loads(path.read_text(encoding='utf-8'))
        if (not isinstance(record, dict) or not isinstance(record.get('observed_at'), str)
                or not isinstance(record.get('roots'), list) or record['roots'] != list(EXTERNAL_GROUPS)
                or not isinstance(record.get('errors'), list) or not isinstance(record.get('files'), list)
                or type(record.get('minimum_bytes_exclusive')) is not int or record['minimum_bytes_exclusive'] != 100 * 1024**2
                or len(record['files']) > 10000):
            return None
        groups = {root: {'path': root, 'files': 0, 'logical_bytes': 0, 'allocated_bytes': 0, 'changed': 0, 'error_count': 0}
                  for root in EXTERNAL_GROUPS}
        for error in record['errors']:
            if not isinstance(error, dict) or not isinstance(error.get('path'), str):
                return None
            matching = next((group for group in EXTERNAL_GROUPS
                             if error['path'] == group or error['path'].startswith(group + '/')), None)
            if matching is None:
                return None
            groups[matching]['error_count'] += 1
        seen = set()
        for item in record['files']:
            if not isinstance(item, dict):
                return None
            group, name = item.get('group'), item.get('path')
            if (group not in groups or not isinstance(name, str) or not name.startswith(group + '/')
                    or '\\' in name or '\x00' in name or any(part in ('', '.', '..') for part in name.split('/'))
                    or name in seen or any(type(item.get(key)) is not int or not 0 <= item[key] <= 2**53 - 1
                                           for key in ('size', 'allocated_bytes'))
                    or type(item.get('changed')) is not bool):
                return None
            seen.add(name)
            result = groups[group]
            result['files'] += 1
            result['logical_bytes'] += item['size']
            result['allocated_bytes'] += item['allocated_bytes']
            result['changed'] += item['changed']
            if result['logical_bytes'] > 2**53 - 1 or result['allocated_bytes'] > 2**53 - 1:
                return None
        return {'observed_at': record['observed_at'], 'minimum_bytes_exclusive': record.get('minimum_bytes_exclusive'),
                'error_count': len(record['errors']), 'groups': list(groups.values())}
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def read_partial_prefix_survey(path=None, *, model_root=DEFAULT_MODEL_ROOT):
    """Read an explicit prior comparison; do not infer current file state."""
    from workflow.common.model_partial_prefix_survey import CANDIDATES
    allowed = {model: (f'{model}/{relative}', size) for model, relative, size, _etag, _cache in CANDIDATES}
    path = Path(path if path is not None else EXTERNAL_SURVEY_DIR / 'partial-prefix-observations.json')
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
            return None
        record = json.loads(path.read_text(encoding='utf-8'))
        if (not isinstance(record, dict) or record.get('version') != 1 or not isinstance(record.get('observed_at'), str)
                or not isinstance(record.get('records'), list) or len(record['records']) != len(allowed)):
            return None
        seen = set()
        results = []
        for item in record['records']:
            if not isinstance(item, dict): return None
            name, status = item.get('model'), item.get('status')
            if (
                name not in allowed
                or name in seen
                or item.get('final_path') != allowed[name][0]
                or status not in CONTENT_STATES
            ):
                return None
            seen.add(name)
            if status == CONTENT_UNAVAILABLE:
                if any(item.get(key) is not None for key in ('partial_path', 'prefix_bytes', 'final_bytes')):
                    return None
                results.append({**item, 'current_identity': IDENTITY_UNAVAILABLE})
                continue
            part = item.get('partial_path')
            if (not isinstance(part, str) or not part.startswith(name + '/.cache/huggingface/download/')
                    or not part.endswith('.incomplete') or '\\' in part or '\x00' in part
                    or any(piece in ('', '.', '..') for piece in part.split('/'))
                    or type(item.get('prefix_bytes')) is not int or not 0 < item['prefix_bytes'] < allowed[name][1]
                    or type(item.get('final_bytes')) is not int or item['final_bytes'] != allowed[name][1]):
                return None
            identities = (item.get('partial_identity'), item.get('final_identity'))
            current = IDENTITY_UNAVAILABLE
            if any(value is not None for value in identities):
                if any(not isinstance(value, list) or len(value) != 5 or any(type(n) is not int or n < 0 for n in value)
                       for value in identities): return None
                if identities[0][2] != item['prefix_bytes'] or identities[1][2] != item['final_bytes']: return None
                try:
                    root = Path(model_root).resolve(strict=True)
                    paths = (root / part, root / item['final_path'])
                    for candidate in paths:
                        for parent in (candidate, *candidate.parents):
                            if parent == root: break
                            if parent.is_symlink(): raise ValueError('링크 경로')
                        candidate.resolve(strict=True).relative_to(root)
                    stats = [candidate.lstat() for candidate in paths]
                    if any(not stat.S_ISREG(info.st_mode) for info in stats): raise ValueError('일반 파일 아님')
                    actual = [[info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns] for info in stats]
                    current = IDENTITY_MATCHES if actual == list(identities) else IDENTITY_CHANGED
                except (OSError, ValueError):
                    current = IDENTITY_UNAVAILABLE
            results.append({**{key: item.get(key) for key in ('model','final_path','partial_path','status','prefix_bytes','final_bytes')},
                            'current_identity': current})
        return {'version':1, 'observed_at':record['observed_at'], 'records':results}
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def read_minimax_complete_observation(path=None):
    """Expose explicit past whole-file hashes, separate from present backup state."""
    from workflow.common.model_partial_prefix_survey import CANDIDATES
    allowed = {model: (relative, size, digest) for model, relative, size, digest, _cache in CANDIDATES}
    path = Path(path if path is not None else EXTERNAL_SURVEY_DIR / 'minimax-complete-observation.json')
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
            return None
        record = json.loads(path.read_text(encoding='utf-8'))
        if (not isinstance(record, dict) or not isinstance(record.get('observed_at'), str)
                or not isinstance(record.get('files'), list) or len(record['files']) != len(allowed)):
            return None
        seen = set()
        for item in record['files']:
            if not isinstance(item, dict): return None
            model = item.get('model')
            if model not in allowed or model in seen: return None
            seen.add(model)
            relative, size, digest = allowed[model]
            observed = item.get('sha256')
            if (item.get('path') != relative or type(item.get('size')) is not int or item['size'] != size
                    or not isinstance(observed, str) or not re.fullmatch(r'[0-9a-f]{64}', observed)
                    or type(item.get('matches_pinned')) is not bool or item['matches_pinned'] != (observed == digest)
                    or type(item.get('matches_recorded_snapshot_hash')) is not bool
                    or not isinstance(item.get('snapshot_id'), str) or not re.fullmatch(r'[0-9a-f]{32}', item['snapshot_id'])):
                return None
        return record
    except (OSError, ValueError, TypeError, AttributeError):
        return None

def catalog_overview(catalog=None, listing=None, *, include_manifests=True):
    """Read declarations and top-level presence; no weight reads or writes."""
    if catalog is None:
        catalog = read_catalog()
    validate_catalog(catalog)
    survey_root = None
    if listing is None:
        from workflow.common.model_backup_service import list_backup_models, read_model_source
        try:
            listing = list_backup_models()
            survey_root, _ = read_model_source()
        except ValueError:
            # A missing or invalid local backup configuration must not hide the
            # catalog. Never infer backup absence from this fallback.
            try:
                models = [{'name': path.name, 'local_present': True,
                           'backup_present': None, 'snapshot_present': None}
                          for path in DEFAULT_MODEL_ROOT.iterdir()
                          if path.is_dir() and not path.is_symlink()]
                from workflow.common.model_backup_targets import CATALOG_TARGETS, target_path
                for name in CATALOG_TARGETS:
                    try:
                        if target_path(DEFAULT_MODEL_ROOT, name).is_dir():
                            models.append({'name': name, 'local_present': True,
                                           'backup_present': None, 'snapshot_present': None})
                    except (OSError, ValueError):
                        continue
            except OSError as error:
                raise ValueError('기본 모델 경로를 읽을 수 없습니다.') from error
            listing = {'models': models, 'backup_error': '백업 설정 또는 경로를 확인할 수 없습니다. 기본 모델 경로를 표시합니다.'}
            survey_root = DEFAULT_MODEL_ROOT
    if not isinstance(listing, dict) or not isinstance(listing.get('models'), list):
        raise ValueError('모델 목록 형식이 올바르지 않습니다.')
    observed = {item['name']: item for item in listing['models']
                if isinstance(item, dict) and isinstance(item.get('name'), str)}
    declared_paths = {item['path'] for item in catalog['components']}
    survey = read_survey_report(root=survey_root) if survey_root is not None else None
    components = []
    partial_roots = set()
    from workflow.common.model_restore_history import read_restore_record
    restore_cache = {}

    def observed_restore(name):
        if survey_root != DEFAULT_MODEL_ROOT:
            return None
        if name in restore_cache:
            return restore_cache[name]
        record = read_restore_record(name)
        if record is not None:
            match = None
            if observed.get(name, {}).get('snapshot_present') is True:
                try:
                    from workflow.common.model_backup_service import latest_model_snapshot, read_backup_roots
                    _, backup_root, _ = read_backup_roots()
                    latest = latest_model_snapshot(backup_root, name)
                    if latest is not None:
                        match = latest.name == record['snapshot_id']
                except (OSError, ValueError):
                    pass
            record = {**record, 'latest_snapshot_match': match}
        restore_cache[name] = record
        return record
    for item in catalog['components']:
        state = observed.get(item['path'])
        if state is None and survey_root is not None and item['path'].startswith('audio/'):
            from workflow.common.model_backup_targets import target_path
            try:
                nested_path = target_path(survey_root, tuple(item['path'].split('/')))
                try:
                    local_present = stat.S_ISDIR(nested_path.lstat().st_mode)
                except FileNotFoundError:
                    local_present = False
                state = {'name': item['path'], 'local_present': local_present,
                         'backup_present': None, 'snapshot_present': None}
            except (OSError, ValueError):
                state = {'name': item['path'], 'local_present': None,
                         'backup_present': None, 'snapshot_present': None}
        install = None
        if include_manifests and state and state.get('local_present') is True and '/' not in item['path']:
            try:
                from workflow.common.model_backup_metadata import model_metadata
                metadata = model_metadata(item['path'], service_paths={})
                install = {'origin': metadata['origin'], 'manifest_state': metadata['manifest_state'],
                           'declared_sources': metadata['declared_sources'],
                           'declared_file_count': len(metadata['declared_files'])}
            except (OSError, ValueError, TypeError, KeyError):
                install = {'origin': 'local', 'manifest_state': 'unavailable',
                           'declared_sources': [], 'declared_file_count': None}
        alternate = []
        from workflow.common.model_backup_targets import CATALOG_TARGETS
        target_name = 'catalog-' + item['id']
        if target_name in CATALOG_TARGETS:
            target_state = observed.get(target_name)
            if target_state is not None:
                path = target_state.get('relative_path') or '/'.join(CATALOG_TARGETS[target_name])
                if target_state.get('local_present') is True:
                    partial_roots.add(path.split('/')[0])
                alternate_metadata = None
                if include_manifests and target_state.get('local_present') is True:
                    try:
                        from workflow.common.model_backup_metadata import model_metadata
                        metadata = model_metadata(target_name, service_paths={})
                        alternate_metadata = {'origin': metadata['origin'], 'manifest_state': metadata['manifest_state'],
                                              'declared_sources': metadata['declared_sources'],
                                              'declared_file_count': len(metadata['declared_files'])}
                    except (OSError, ValueError, TypeError, KeyError):
                        alternate_metadata = {'origin': 'local', 'manifest_state': 'unavailable',
                                              'declared_sources': [], 'declared_file_count': None}
                alternate.append({'path': path, 'backup_target': target_name,
                                  'local_present': target_state.get('local_present'),
                                  'backup_present': target_state.get('backup_present'),
                                  'legacy_backup_present': target_state.get('legacy_backup_present'),
                                  'snapshot_present': target_state.get('snapshot_present'),
                                  'snapshot_target': target_state.get('snapshot_target'),
                                  'installation_metadata': alternate_metadata,
                                  'restore_record': observed_restore(target_name),
                                  'storage_observation': survey['entries'].get(path) if survey else None})
                # The direct directory and catalog alias keep separate snapshot
                # histories even when they point to the same installation.
                direct = observed.get(path) if '/' not in path and path != item['path'] else None
                if direct is not None:
                    alternate.append({'path': path, 'backup_target': path,
                                      'local_present': direct.get('local_present'),
                                      'backup_present': direct.get('backup_present'),
                                      'snapshot_present': direct.get('snapshot_present'),
                                      'installation_metadata': alternate_metadata,
                                      'restore_record': observed_restore(path),
                                      'storage_observation': survey['entries'].get(path) if survey else None})
        if item['id'] in (TRELLIS_DINO_COMPONENT, TRELLIS_IMAGE_COMPONENT) and survey_root == DEFAULT_MODEL_ROOT:
            retained_path = retained_original_path(item['id'])
            retained = DEFAULT_MODEL_ROOT.parent / retained_path
            if retained.is_dir() and not retained.is_symlink():
                retained_observation = None
                try:
                    from workflow.common.model_catalog_survey import survey_model_root
                    report = survey_model_root(retained.parent)
                    retained_observation = next((entry for entry in report['entries'] if entry['path'] == ORIGINAL_DIRECTORY), None)
                    if retained_observation is not None:
                        retained_observation = {**retained_observation, 'observed_at': report['finished_at'],
                                                'changed': bool(report['changed_paths']),
                                                'errors': len(report['errors'])}
                except (OSError, ValueError):
                    pass
                alternate.append({'path': retained_path,
                                  'local_present': True, 'backup_present': None, 'snapshot_present': None,
                                  'retained_original': True, 'storage_observation': retained_observation,
                                  'copy_record': read_retained_copy_record(retained.parent, item['id'])})
        if item['id'] == MINIMAX_CACHE_COMPONENT and survey_root == DEFAULT_MODEL_ROOT:
            external = DEFAULT_MODEL_ROOT.parent / '.cache/huggingface'
            if external.is_dir() and not external.is_symlink() and not external.parent.is_symlink():
                alternate.append({'path': '.cache/huggingface', 'local_present': True,
                                  'backup_present': None, 'snapshot_present': None,
                                  'external_cache': True})
        link_roots = [item['path'], *(entry['path'] for entry in alternate if not entry.get('retained_original'))]
        from workflow.common.model_licenses import inspect_component_licenses
        components.append({'declaration': item, 'declared_version': declared_version(item),
                           'license_status': inspect_component_licenses(item),
                           'presence': state, 'installation_metadata': install,
                           'restore_record': observed_restore(item['path']) if '/' not in item['path'] else None,
                           'storage_observation': survey['entries'].get(item['path']) if survey else None,
                           'observed_links': [link for link in survey['links']
                                              if any(link['path'] == path or link['path'].startswith(path + '/')
                                                     or link['resolved'] == path or link['resolved'].startswith(path + '/')
                                                     for path in link_roots)]
                                             if survey else [],
                           'alternate_installations': alternate})
    from workflow.common.model_backup_targets import CATALOG_TARGETS
    nested_unclassified = []
    if survey:
        registered = {item['path'] for item in catalog['components']}
        registered.update('/'.join(parts) for parts in CATALOG_TARGETS.values())
        for path, observation in survey['entries'].items():
            if not path.startswith(NESTED_MODEL_PREFIX):
                continue
            if any(path == known or path.startswith(known + '/') or known.startswith(path + '/') for known in registered):
                continue
            nested_unclassified.append({'path': path, 'storage_observation': observation})
    activity = None
    if survey_root == DEFAULT_MODEL_ROOT:
        try:
            from workflow.domains.hermes_agent.management_observer import read_hermes_queue_snapshot, read_hermes_gpu_reservation_snapshot
            activity = {'queue': read_hermes_queue_snapshot(), 'reservations': read_hermes_gpu_reservation_snapshot()}
        except (OSError, ValueError, TypeError, RuntimeError):
            activity = {'queue': {'status': 'unavailable'}, 'reservations': {'status': 'unavailable'}}
    installed_top_level = {state.get('relative_path') for name, state in observed.items()
                           if name in CATALOG_TARGETS and state.get('local_present') is True
                           and isinstance(state.get('relative_path'), str) and '/' not in state['relative_path']}
    duplicates = read_duplicate_survey(root=survey_root) if survey_root is not None else None
    if duplicates:
        for group in duplicates['groups']:
            for path in group['paths']:
                root = path['path'].split('/')[0]
                services = set()
                for component in components:
                    declaration = component['declaration']
                    locations = [declaration['path'], *(alt['path'] for alt in component['alternate_installations']
                                                       if not alt.get('retained_original') and not alt.get('external_cache'))]
                    if root in locations:
                        services.update(declaration['services'])
                path['services'] = sorted(services)
                path['snapshot_present'] = observed.get(root, {}).get('snapshot_present')
                path['restore_record'] = observed_restore(root)
    return {'schema_version': 1,
            'components': components,
            'surveyed_model_children': [{'path': path, 'storage_observation': observation}
                                        for path, observation in sorted((survey or {}).get('entries', {}).items())
                                        if '/' in path and path.split('/')[0] in (survey or {}).get('surveyed_roots', [])
                                        and path.split('/')[0] != MODELS_DIRECTORY],
            'surveyed_model_roots': [path for path in (survey or {}).get('surveyed_roots', [])
                                     if '/' not in path and path != MODELS_DIRECTORY],
            'unclassified': [{**item, 'partially_classified': name in partial_roots}
                             for name, item in observed.items()
                             if name not in declared_paths and name not in CATALOG_TARGETS and name not in installed_top_level],
            'unclassified_nested': nested_unclassified,
            'nested_survey_available': bool(survey and (MODELS_DIRECTORY in survey.get('surveyed_roots', [])
                                                       or any(path.startswith(NESTED_MODEL_PREFIX) for path in survey['entries']))),
            'backup_error': listing.get('backup_error'),
            'activity': activity,
            'duplicate_survey': duplicates,
            'external_weight_survey': read_external_weight_survey() if survey_root == DEFAULT_MODEL_ROOT else None,
            'partial_prefix_survey': read_partial_prefix_survey() if survey_root == DEFAULT_MODEL_ROOT else None,
            'minimax_complete_observation': read_minimax_complete_observation() if survey_root == DEFAULT_MODEL_ROOT else None,
            'storage_survey': {key: survey[key] for key in ('finished_at', 'changed', 'errors')} if survey else None,
            'note': '카탈로그와 설치 매니페스트는 각각의 선언값입니다. 존재 여부는 파일 검증이나 모든 서비스 의존성의 확인을 뜻하지 않습니다.'}

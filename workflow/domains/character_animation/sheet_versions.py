"""sheet-register의 후보 회차와 확정본. 호출자는 저장소 갱신 잠금을 보유한다."""
from .sprite_motion import RETIRED_SPRITE_STATUS
from hashlib import sha256
import json

import yaml

from workflow.common.actor_ledger import encode_animation_record, read_actor_source, read_asset_bytes
from workflow.common.asset_registrations import RegistrationEdit, RegistrationLoader, physical_files
from workflow.common.generation_records import write_record_atomically
from workflow.common.animation_revisions import (
    CANDIDATE_VERSION_PATTERN as REVISION, allocate_animation_revision, validate_animation_identifier,
)

OPTIONS = {'candidateVersion', 'expectedMetadataSha256'}


def check_version(request):
    version = request['version']
    if not isinstance(version, str) or (version not in ('main', 'v1', 'test') and not REVISION.fullmatch(version)):
        raise ValueError('확정은 main, 테스트는 test 또는 다음 rYY.N으로 지정하세요.')
    if 'candidateVersion' in request and (version not in ('main', 'v1') or not isinstance(request['candidateVersion'], str)
                                          or not REVISION.fullmatch(request['candidateVersion'])):
        raise ValueError('채택할 테스트 회차를 확인하세요.')


def directory(path):
    if path.resolve() != path.absolute():
        raise ValueError('등록 경로에 심볼릭 링크를 사용할 수 없습니다.')
    path.mkdir(parents=True, exist_ok=True)
    return path


def digest(raw):
    return sha256(raw).hexdigest()


def revision(root, job, request, animation, image, source, previous_hash):
    """후보 파일은 작업 폴더에 두고 회차 영수증은 임시 파일 정리 후에도 유지한다."""
    selected = request.get('candidateVersion')
    if request['version'] in ('main', 'v1') and not selected:
        return
    validate_animation_identifier(animation['animationId'])
    folder = directory(root/'.local/sprite-revisions'/animation['animationId'])
    if selected:
        return store_sheet_revision(folder, job, selected, animation, image, source, previous_hash, True)
    with allocate_animation_revision(animation['animationId'], request['version'], asset_repository_root=root) as version:
        return store_sheet_revision(folder, job, version, animation, image, source, previous_hash, False)


def store_sheet_revision(folder, job, version, animation, image, source, previous_hash, selected):
    receipt = folder/(version + '.json')
    if receipt.is_symlink():
        raise ValueError('테스트 회차 링크 오류')
    metadata = encode_animation_record(dict(animation, version=version))
    identity = dict(image=digest(image), metadata=digest(metadata), source=source, before=previous_hash)
    if selected:
        if not receipt.is_file() or json.loads(receipt.read_bytes())['identity'] != identity:
            raise ValueError('선택한 테스트본과 이미지·좌표·출처 또는 기존 확정본이 다릅니다.')
        return
    target = directory(job/version)
    png = target/'sheet.png'
    meta = target/'sheet.animation.json'
    for path, raw in ((png, image), (meta, metadata)):
        with path.open('xb') as stream:
            stream.write(raw)
    write_record_atomically(receipt, dict(identity=identity, job=job.name))
    return dict(id=job.name, version=version, confirmed=False, path=str(png), metadata=str(meta),
                expectedMetadataSha256=previous_hash)


def validate_sheet_label(root, identifier: str, source: dict) -> None:
    """시트와 발행 요청을 쓰기 전에 검수 화면과 같은 표시명 규칙을 확인한다."""
    from workflow.build_frontend_review import load_animation_labels, resolve_review_label
    from workflow.common.animation_labels import (
        ACTIONS, CHARACTER_NAMESPACE, NEW_PROFILE_NAME, UI_DIRECTORY, valid_profile_name,
    )

    labels = load_animation_labels(root / UI_DIRECTORY, pending_id=identifier)
    if NEW_PROFILE_NAME in source:
        name = source[NEW_PROFILE_NAME]
        if not valid_profile_name(name):
            raise ValueError('새 프로필에는 한국어 정식명이 필요합니다.')
        parts = identifier.split('.')
        if len(parts) == 3 and parts[0] == CHARACTER_NAMESPACE and parts[1] and parts[2] in ACTIONS:
            labels.setdefault(identifier, f'{name} · {ACTIONS[parts[2]]}')
    resolve_review_label(identifier, labels)


def register_sheet(root, job, request, animation, image, source, paths, logical, ids):
    from .sprite_sheet_editor import (validate_sprite_frame_markers, write_new_sprite_transaction,
                                      write_sprite_asset_transaction)

    validate_sheet_label(root, animation['animationId'], source)
    catalog = RegistrationEdit.open(root)
    lock = root.parent/'slime-frontend/sprite-assets.lock.yaml'
    registry = yaml.load(catalog.read_text(), Loader=RegistrationLoader)
    consumer = yaml.load(lock.read_text(), Loader=RegistrationLoader)
    # 잠금 안에서 같은 동작의 기존 등록 경로를 우선한다. 새 동작에만 main을 배정한다.
    registered = {entry['path'] for entry in registry['assets']}
    def main_path(path):
        prefix, suffix = path.rsplit('-v1', 1)
        return prefix + '-main' + suffix

    main_paths = [main_path(path) for path in paths]
    if registered.intersection(paths) and registered.intersection(main_paths):
        raise ValueError('같은 동작에 v1과 main 등록이 중복됩니다.')
    if not registered.intersection(paths):
        if any((root/path).exists() or (root/path).is_symlink() for path in paths) or any(
                row['source_path'] in paths for row in consumer['files']):
            raise ValueError('기존 v1 시트 또는 잠금에 대응하는 등록이 없습니다.')
        paths = main_paths
        logical = [main_path(path) for path in logical]
        ids = ['.main.'.join(identifier.rsplit('.v1.', 1)) if 'monster' in request
               else identifier.removesuffix('.v1') + '.main' for identifier in ids]
        animation['version'] = 'main'
    originals = {e['path']: e for e in registry['assets'] if e['path'] in paths}
    previous_hash = originals.get(paths[1], {}).get('sha256')
    if 'expectedMetadataSha256' in request and request['expectedMetadataSha256'] != previous_hash:
        raise ValueError('검토 후 등록 시트가 변경됐습니다.')
    if any((root/p).is_symlink() for p in paths) or lock.is_symlink():
        raise ValueError('등록 파일 링크 오류')
    marker = root/'.local/content-ledger/sprite-update-pending.json'
    backup = job/'before-register'
    delivery = {'sourceMetadata': dict(source), 'beforeSource': None}
    # 유나 걷기는 기존 소비자가 사용하는 별도 배포 경로를 유지한다.
    if paths[0] == 'assets/characters/yuna/animations/walk/walk-v1.png':
        logical = [p.replace('/animations/walk/', '/walk-v1/') for p in paths]
    locks = [e for e in consumer['files'] if e['source_path'] in paths or e['path'] in logical]
    previous = None
    if originals:
        if any(entry['version'] != animation['version'] for entry in originals.values()):
            raise ValueError('기존 시트 등록 버전 불일치')
        if len(originals) != 2 or any(e['source'].get('lifecycle_status') == RETIRED_SPRITE_STATUS for e in originals.values()):
            raise ValueError('기존 등록 쌍이 불완전하거나 폐기된 경로입니다.')
        if request['version'] in ('main', 'v1') and 'monster' in request and not request.get('candidateVersion') and not request.get('expectedMetadataSha256'):
            raise ValueError('기존 몬스터 재등록에는 검토한 expectedMetadataSha256 또는 테스트 회차가 필요합니다.')
        previous = {p: read_asset_bytes(p) for p in (root/paths[0], root/paths[1], catalog, lock)}
        if len(locks) != 2 or {(e['source_path'], e['path']) for e in locks} != set(zip(paths, logical)):
            raise ValueError('기존 소비자 잠금 원본·논리 경로 쌍이 다릅니다.')
        for entry in locks:
            path = entry['source_path']
            if not (entry['sha256'] == originals[path]['sha256'] == digest(previous[root/path])):
                raise ValueError('원본과 등록부·잠금 해시가 다릅니다.')
        old = json.loads(previous[root/paths[1]])
        if old['version'] != animation['version'] or old['animationId'] != animation['animationId'] or [c['clipId'] for c in old['clips']] != [c['clipId'] for c in animation['clips']]:
            raise ValueError('다른 애니메이션 또는 클립을 덮어쓸 수 없습니다.')
        if 'companion' in request:
            if request.get('newProfileName'):
                raise ValueError('이미 등록된 시트에 신규 프로필을 생성할 수 없습니다.')
            delivery['reconfirmCompanion'] = True
        ledger_source = read_actor_source(root/paths[1])
        if 'markers' in old:
            validate_sprite_frame_markers(old['markers'], animation)
            animation['markers'] = old['markers']
        if ledger_source:
            delivery['beforeSource'] = ledger_source[1]
            for key in ('fieldShadow', 'battleShadow'):
                if key in ledger_source[0]:
                    delivery['sourceMetadata'][key] = ledger_source[0][key]
    elif locks or any((root/p).exists() for p in paths) or any(e['managementId'] in ids for e in registry['assets']):
        raise ValueError('이미 등록된 시트 ID 또는 경로입니다.')

    candidate = revision(root, job, request, animation, image, delivery['sourceMetadata'], previous_hash)
    if candidate:
        return candidate
    if request.get('candidateVersion'):
        delivery['sourceMetadata']['confirmedRevision'] = request['candidateVersion']
    directory((root/paths[0]).parent)
    if previous:
        animation['historyId'] = job.name
        delivery['sourceMetadata']['sheetHistoryId'] = job.name
        entries = [originals[path] for path in paths]
        backup.mkdir(parents=True, exist_ok=False)
        for index, data in enumerate(physical_files(previous).values()):
            (backup/str(index)).write_bytes(data)
        write_record_atomically(backup/'registrations.json', entries)
        # 이전 등록 ID·출처·해시는 작업 폴더가 정리되어도 발행 원장에 남긴다.
        delivery['sourceMetadata']['previousRegistrations'] = json.loads(
            (backup/'registrations.json').read_bytes())
    else:
        entries = [dict(managementId=id_, path=path) for id_, path in zip(ids, paths)]
        registry['assets'].extend(entries)
        consumer['files'].extend(dict(path=name, source_path=path) for name, path in zip(logical, paths))

    metadata = encode_animation_record(animation)
    for entry, data in zip(entries, (image, metadata)):
        entry.update(sha256=digest(data), version=animation['version'],
                     source={'repository': source['source']})
        if previous:
            entry['source']['sheetHistoryId'] = job.name
        if 'width' in entry:
            entry.update(width=animation['sheet']['width'], height=animation['sheet']['height'])
        for item in consumer['files']:
            if item['source_path'] == entry['path']:
                item['sha256'] = entry['sha256']
    pending = {root/paths[0]: image, root/paths[1]: metadata,
               catalog: yaml.safe_dump(registry, allow_unicode=True, sort_keys=False).encode(),
               lock: yaml.safe_dump(consumer, allow_unicode=True, sort_keys=False).encode()}
    if previous:
        write_sprite_asset_transaction(pending, previous, current_transaction_marker=marker,
                                       current_backup_root=backup, current_delivery_source=delivery)
    else:
        write_new_sprite_transaction(pending, marker, backup, delivery)
    return dict(id=job.name, version=animation['version'], confirmed=True, path=paths[0], metadata=paths[1],
                metadataSha256=digest(metadata))

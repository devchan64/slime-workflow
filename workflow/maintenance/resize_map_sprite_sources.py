#!/usr/bin/env python3
"""맵 빌보드·건물 원본의 크기 계약을 적용하고 등록 해시를 동기화한다."""

from __future__ import annotations

if __name__ == '__main__' and not __package__:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from workflow.common.asset_contract import MAP_LOCK_FILENAME, RETIRED_LIFECYCLE_STATUS, SPRITE_LOCK_FILENAME
from workflow.common.asset_registrations import registration_edit, RegistrationEdit
from workflow.common.registration_files import registration_files
from workflow.domains.map_assets.resize import update_consumer_hashes
from workflow.maintenance.sync_billboard_catalog import load_billboard_catalog
import argparse
import hashlib
import io
from pathlib import Path

import yaml
from PIL import Image

MAXIMUM_SOURCE_DIMENSION = 512
TREE_BILLBOARD_DIMENSION = 256
VEGETATION_BILLBOARD_DIMENSION = 128
MAP_SPRITE_PREFIXES = ('assets/billboards/', 'assets/buildings/')


def create_billboard_category_map(catalog_record: dict) -> dict[str, str]:
    family_records = catalog_record.get('families')
    billboard_records = catalog_record.get('billboards')
    if not isinstance(family_records, dict) or not isinstance(billboard_records, list):
        raise ValueError('빌보드 카탈로그 계약 오류')
    resolved_categories = {}
    for billboard_record in billboard_records:
        texture_key = billboard_record.get('texture_key')
        family_name = billboard_record.get('family')
        family_record = family_records.get(family_name)
        if not isinstance(texture_key, str) or not isinstance(family_record, dict) or not isinstance(family_record.get('category'), str):
            raise ValueError('빌보드 카탈로그 항목 계약 오류')
        resolved_categories[texture_key] = family_record['category']
    return resolved_categories


BILLBOARD_PREFIX = 'assets/billboards/'
BILLBOARD_DIMENSIONS = {
    'tree': TREE_BILLBOARD_DIMENSION,
    'vegetation': VEGETATION_BILLBOARD_DIMENSION,
}


def select_target_dimensions(asset_relative_path: str, source_width: int, source_height: int, category_by_texture: dict[str, str]) -> tuple[int, int]:
    if asset_relative_path.startswith(BILLBOARD_PREFIX):
        category = category_by_texture.get(Path(asset_relative_path).stem)
        dimension = BILLBOARD_DIMENSIONS.get(category)
        if dimension is not None:
            return dimension, dimension
    current_largest_dimension = max(source_width, source_height)
    if current_largest_dimension <= MAXIMUM_SOURCE_DIMENSION:
        return source_width, source_height
    scale_ratio = MAXIMUM_SOURCE_DIMENSION / current_largest_dimension
    return max(1, round(source_width * scale_ratio)), max(1, round(source_height * scale_ratio))


def resize_registered_sources(asset_root_path: Path, frontend_root_path: Path) -> None:
    with registration_edit(asset_root_path):
        edit = RegistrationEdit.open(asset_root_path)
        registry, immutable_images = edit.read_image_catalog()
        entries = {row['path']: row for row in registry['assets']}
        if len(entries) != len(registry['assets']):
            raise ValueError('중복된 이미지 등록 경로')
        categories = create_billboard_category_map(load_billboard_catalog(asset_root_path))
        images = sorted(path for prefix in MAP_SPRITE_PREFIXES for path in (asset_root_path/prefix).glob('*.png'))
        files, hashes = {}, {}
        versioned = []
        for path in images:
            relative = path.relative_to(asset_root_path).as_posix()
            if path.resolve() != path.absolute() or relative not in entries:
                raise ValueError('등록 원본 경로 오류: ' + relative)
            row = entries[relative]
            if row['source'].get('lifecycle_status') == RETIRED_LIFECYCLE_STATUS:
                continue
            original = path.read_bytes()
            if hashlib.sha256(original).hexdigest() != row['sha256']:
                raise ValueError('등록 원본 SHA-256 불일치: ' + relative)
            with Image.open(io.BytesIO(original)) as image:
                target = select_target_dimensions(relative, image.width, image.height, categories)
                if image.size == target:
                    continue
                if relative in immutable_images:
                    versioned.append(relative)
                    continue
                output = io.BytesIO()
                image.resize(target, Image.Resampling.LANCZOS).save(output, format='PNG')
            updated = output.getvalue()
            digest = hashlib.sha256(updated).hexdigest()
            hashes[relative] = (row['sha256'], digest)
            row.update(width=target[0], height=target[1], sha256=digest)
            files[path] = (original, updated)
        if files:
            for name in (SPRITE_LOCK_FILENAME, MAP_LOCK_FILENAME):
                lock = frontend_root_path/name
                if lock.is_symlink():
                    raise ValueError('소비자 잠금 링크 거절')
                if name == MAP_LOCK_FILENAME and not lock.exists():
                    continue
                before = lock.read_bytes()
                after = update_consumer_hashes(before.decode(), hashes).encode()
                if after != before:
                    files[lock] = (before, after)
            document = yaml.dump(registry, Dumper=yaml.CSafeDumper, allow_unicode=True, sort_keys=False)
            with registration_files(files):
                edit.write_text(document)
        for relative in versioned:
            print('불변 이미지 유지, 새 버전 필요: ' + relative)
        print(f'원본 {len(images)}개, 크기 변경 {len(hashes)}개, 새 버전 필요 {len(versioned)}개')


def parse_command_arguments() -> argparse.Namespace:
    argument_parser = argparse.ArgumentParser(description='맵 빌보드·건물 원본을 크기 계약에 맞춰 축소합니다.')
    argument_parser.add_argument('--asset-root', type=Path, required=True)
    argument_parser.add_argument('--frontend-root', type=Path, required=True)
    return argument_parser.parse_args()


if __name__ == '__main__':
    command_arguments = parse_command_arguments()
    resize_registered_sources(command_arguments.asset_root.resolve(), command_arguments.frontend_root.resolve())

"""등록 PNG와 채택 필드 번들로 정적 빌보드의 접지 상태를 측정한다."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess

import yaml
from PIL import Image

from workflow.common.billboard_shadow_fit import SHADOW_ALPHA_THRESHOLD
from workflow.common.map_tile_assets import ASSET_ROOT_VARIABLE, DEFAULT_ASSET_REPOSITORY

from workflow.common.billboard_review_contract import (
    SHADOW_TEXTURES, SHADOW_REVIEW, SHADOW_OPTIONS, CONTACT_POINTS, REVIEWED, ROTATION, TERRAIN, FLAT,
    MAP_PLACEMENTS, PLACEMENT_REVIEW, WALL_REVIEW, COURTYARD_WALL, PREVIEW_SURFACES, validate_shadow_textures, validate_shadow_options,
)

NODE_COMMAND = 'node'
RENDER_SCRIPT = Path(__file__).with_suffix('.mjs')
BUNDLE = Path(__file__).resolve().parents[3] / 'gui/ui/map/vendor/field-renderer/field-renderer.mjs'
MANIFEST = BUNDLE.with_name('manifest.yaml')


def render_shadows(inputs):
    manifest = yaml.safe_load(MANIFEST.read_text())
    if hashlib.sha256(BUNDLE.read_bytes()).hexdigest() != manifest['files'][BUNDLE.name]:
        raise ValueError('필드 렌더러 해시가 일치하지 않습니다.')
    try:
        result = subprocess.run([NODE_COMMAND, RENDER_SCRIPT], input=json.dumps(inputs, allow_nan=False),
                                capture_output=True, text=True, check=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError('필드 엔진의 빌보드 렌더링에 실패했습니다.') from error
    return manifest['engine_version'], json.loads(result.stdout)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def review_catalog(payload, load_catalog):
    """기존 목록 요청은 그대로 전달하고 명시한 ID만 순서대로 검사한다."""
    if not isinstance(payload, dict) or SHADOW_TEXTURES not in payload:
        return load_catalog(payload)
    textures = payload[SHADOW_TEXTURES]
    validate_shadow_textures(textures)
    options = payload.get(SHADOW_OPTIONS, {})
    validate_shadow_options(textures, options)
    bundle_hash = hashlib.sha256(BUNDLE.read_bytes()).hexdigest()
    catalog = load_catalog({key: value for key, value in payload.items() if key not in (SHADOW_TEXTURES, SHADOW_OPTIONS)})
    rows = {row['texture']: row for row in catalog['assets']}
    if set(textures) - rows.keys():
        raise ValueError('등록 목록에 없는 빌보드가 있습니다.')
    root = Path(os.environ.get(ASSET_ROOT_VARIABLE, DEFAULT_ASSET_REPOSITORY)).resolve()
    revision_hash = hashlib.sha256(catalog['revision'].encode()).hexdigest()
    map_cache = {}
    inputs, bounds, hashes = [], [], []
    for key in textures:
        row = rows[key]
        path = Path(row['image']).resolve()
        if not path.is_relative_to(root) or row.get('metadata') or not row.get('properties'):
            raise ValueError(f'{key}의 정적 PNG와 표시 속성을 확인하세요.')
        data = path.read_bytes()
        with Image.open(io.BytesIO(data), formats=['PNG']) as image:
            alpha = image.convert('RGBA').getchannel('A')
            box = alpha.point(lambda value: 255 if value > SHADOW_ALPHA_THRESHOLD else 0).getbbox()
            if not box:
                raise ValueError(f'{key}에 불투명한 영역이 없습니다.')
            settings = {k: v for k, v in options.get(key, {}).items() if k not in (REVIEWED, PREVIEW_SURFACES)}
            settings.setdefault(ROTATION, 0)
            for point in settings.get(CONTACT_POINTS, []):
                x, y = int(point['x']), int(point['y'])
                if x >= image.width or y >= image.height or alpha.getpixel((x, y)) <= SHADOW_ALPHA_THRESHOLD:
                    raise ValueError(f'{key}의 접지점이 불투명 영역 밖입니다.')
            inputs.append(dict(textureKey=key, properties=row['properties'], width=image.width, height=image.height,
                               alpha=base64.b64encode(alpha.tobytes()).decode(), settings=settings))
            if settings.get(MAP_PLACEMENTS):
                from workflow.domains.map_assets.shadow_terrain import placement_surfaces
                inputs[-1]['surfaces'] = placement_surfaces(root, row, map_cache)
            bounds.append(box)
            hashes.append(hashlib.sha256(data).hexdigest())
    version, results = render_shadows(inputs)
    if hashlib.sha256(BUNDLE.read_bytes()).hexdigest() != bundle_hash:
        raise ValueError('검수 중 필드 엔진이 변경되었습니다.')
    for key, source, box, digest, result in zip(textures, inputs, bounds, hashes, results, strict=True):
        scale = result['height'] / source['height']
        visible_width = (box[2] - box[0]) * scale
        base = result['top'] + box[3] * scale
        shadow = result['shadow']
        width = shadow['right'] - shadow['left'] if shadow else 0
        settings = source['settings']
        property_hash = fingerprint(source['properties'])
        components = [key, digest, property_hash, bundle_hash, settings]
        if settings.get(MAP_PLACEMENTS):
            components.append(source['surfaces'])
        identity = fingerprint(components)
        rows[key][SHADOW_REVIEW] = dict(
            fingerprint=identity, propertiesSha256=property_hash, bundleSha256=bundle_hash,
            rotation=settings[ROTATION], surface=settings.get(TERRAIN, {}).get('kind', FLAT),
            contacts=result['contacts'], proposal=result['proposal'],
            leftOverflow=result['leftOverflow'], rightOverflow=result['rightOverflow'],
            engineVersion=version, revisionSha256=revision_hash, pngSha256=digest, visibleWidth=visible_width,
            shadowWidth=width, widthRatio=width / visible_width, shadowBounds=shadow,
            visibleBottom=base, bottomInShadowRange=bool(shadow and shadow['top'] <= base <= shadow['bottom']),
            visualReviewRequired=(options.get(key, {}).get(REVIEWED) != identity
                                  or any(point.get('distance') is None for point in result['contacts'])),
        )
        if settings.get(MAP_PLACEMENTS):
            report = result[PLACEMENT_REVIEW]
            review = rows[key][SHADOW_REVIEW]
            review[PLACEMENT_REVIEW] = report
            if key == COURTYARD_WALL:
                wall = report.get(WALL_REVIEW)
                if not wall:
                    raise ValueError('돌담 연결부 검수 기능이 있는 필드 번들이 필요합니다.')
                if not wall['joins'] or wall['issueCount']:
                    review['visualReviewRequired'] = True
            if report['unmeasuredCount'] or report['lostCount'] or report['gapCount'] or not report['placements']:
                review['visualReviewRequired'] = True
            if options[key].get(PREVIEW_SURFACES):
                review[PREVIEW_SURFACES] = source['surfaces']
    unverified = [key for key in textures if rows[key][SHADOW_REVIEW]['visualReviewRequired']]
    return {**catalog, 'assets': [rows[key] for key in textures], 'unverifiedTextures': unverified}

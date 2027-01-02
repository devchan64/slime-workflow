"""스프라이트 프레임 크롭과 앵커 정렬 결과를 별도 작업으로 저장한다."""
from concurrent.futures import ThreadPoolExecutor
from workflow.common.map_tile_assets import registry_read_scope, resolve_registry_root
from .sprite_motion import (
    COMPANION_ACTIONS,
    COMPANION_SINGLE_SHOT_ACTIONS,
    companion_context,
    sprite_clip_id,
    ATTACK_ACTION,
    BATTLE_CONTEXT,
    COMPANION_PROFILE,
    DOWN_LEFT_DIRECTION,
    DOWN_RIGHT_DIRECTION,
    HIDE_ACTION,
    HURT_ACTION,
    IDLE_ACTION,
    READY_ACTION,
    RELEASE_ACTION,
    RETIRED_SPRITE_STATUS,
    STORY_CONTEXT,
    WALK_ACTION,
)
from .sheet_format import (
    HIT_MARKER,
    HURT_START_MARKER,
    PLAYBACK_FPS_FIELD,
    SHEET_PNG_FORMAT,
)
from .sheet_commands import (
    ASSETS_SOURCE,
    BASELINE_SOURCE,
    BATTLE_COMPANIONS_SOURCE,
    BATTLE_MOTIONS_SOURCE,
    HURT_CANDIDATE_SOURCE,
    READY_CANDIDATE_SOURCE,
    SHEET_IMAGE_COMMAND,
    SHEET_SEARCH_COMMAND,
)
from workflow.domains.character_animation.sprite_backup_contract import BACKUP_PATHS_FILENAME, BEFORE_SAVE_DIRECTORY
from workflow.common.asset_registrations import MANIFEST_PATH, registration_edit, RegistrationEdit, physical_files
from workflow.common.animation_revisions import allocate_animation_revision
from . import card_preview
from functools import lru_cache
from workflow.common.animation_labels import LABEL_CATALOG, NEW_PROFILE_NAME, UI_DIRECTORY, companion_index
import base64
import json
from .sheet_update_receipts import timed_lock
from .sheet_versions import OPTIONS, check_version, register_sheet
from workflow.common.actor_ledger import read_asset_bytes, encode_animation_record, prepare_animation_index
import binascii
import math
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo
from PIL import Image
from workflow.common.baseline_ledger import baseline_digest, baseline_owner, read_baselines, save_main_baseline, snapshot_path
from workflow.common.generation_records import write_record_atomically
from workflow.common.actor_ledger import read_actor_source

SPRITE_SHEET_JOB_ROOT = Path(__file__).resolve().parents[3] / '.tmp/test/sprite-sheet-editor'
SPRITE_SHEET_IMAGE_LIMIT = 64_000_000
SPRITE_SHEET_PIXEL_LIMIT = 50_331_648
SPRITE_SHEET_FRAME_LIMIT = 128
MONSTER_LOOP_ACTIONS = (IDLE_ACTION, WALK_ACTION, READY_ACTION)
MONSTER_ATTACK_ACTION = ATTACK_ACTION
MONSTER_TIMED_ACTIONS = (MONSTER_ATTACK_ACTION, HURT_ACTION)
# 전투 애니메이션 제작 전에 시작 자세를 채택한 배역만 정지 시트를 허용한다.
STATIC_BATTLE_ACTORS = frozenset({'barden-enemy', 'dren-enemy', 'heavy-escort', 'musketeer', 'orsen-enemy', 'sabel-enemy'})
MONSTER_SPECIAL_ACTIONS = (HIDE_ACTION, RELEASE_ACTION)
REGISTERED_MONSTER_PREFIX = 'assets/sprites/monsters/registered/'
CHARACTER_PREFIX = 'assets/characters/'
MONSTER_SHEET_ACTIONS = MONSTER_LOOP_ACTIONS + MONSTER_TIMED_ACTIONS + MONSTER_SPECIAL_ACTIONS
BASELINE_LOCK_LABEL = 'baseline'
SPRITE_BASELINE_ROOT = Path(__file__).resolve().parents[3] / 'baseline'
SPRITE_GIF_ALLOWED_FPS = (4, 6, 8, 12, 16, 24, 30)
SPRITE_GIF_PIXEL_BUDGET = 64_000_000
MONSTER_HURT_REVIEW_ROOT = Path(__file__).resolve().parents[3] / '.tmp/test/monster-hurt-attack-calibration'
MONSTER_HURT_REVIEW_IDS = frozenset(('ash-fox','beast','crystal-bat','crystal-lizard','ember-hedgehog','giant','lantern-moth','mist-frog','moss-turtle','reed-crawler','ridge-boar','sand-scorpion','stone-crab'))
MONSTER_READY_REVIEW_ROOT = Path(__file__).resolve().parents[3] / '.tmp/test/monster-base-stance/2026-12-14-0917'
MONSTER_READY_REVIEW_IDS = MONSTER_HURT_REVIEW_IDS | {'slime', 'field-rabbit'}


def read_monster_ready_review_candidate(current_monster_identifier):
    """공격 기준으로 정렬한 로컬 준비 시트만 검수용으로 제공한다."""
    import json
    if current_monster_identifier not in MONSTER_READY_REVIEW_IDS:
        raise ValueError('지원하지 않는 준비 시트입니다.')
    current_root_path = MONSTER_READY_REVIEW_ROOT.resolve()
    current_directory_path = (current_root_path / current_monster_identifier / 'ready-aligned').resolve()
    if not current_directory_path.is_relative_to(current_root_path):
        raise ValueError('준비 시트 경로가 허용 범위를 벗어났습니다.')
    current_paths = [current_directory_path / name for name in ('sheet.png', 'sheet.animation.json', 'review.json')]
    if not all(path.is_file() and path.resolve().is_relative_to(current_directory_path) for path in current_paths):
        raise ValueError('정렬된 준비 후보가 없습니다.')
    current_image_bytes = current_paths[0].read_bytes()
    current_metadata_bytes = current_paths[1].read_bytes()
    current_animation = json.loads(current_metadata_bytes)
    current_review = json.loads(current_paths[2].read_text())
    if not current_image_bytes or len(current_image_bytes) > SPRITE_SHEET_IMAGE_LIMIT or sha256(current_image_bytes).hexdigest() != current_review.get('sha256'):
        raise ValueError('준비 후보 이미지의 크기 또는 해시가 올바르지 않습니다.')
    if sha256(current_metadata_bytes).hexdigest() != current_review.get('metadataSha256'):
        raise ValueError('준비 후보 앵커 메타데이터가 변경되었습니다.')
    from workflow.common.map_tile_assets import load_registered_tiles
    current_assets_root, current_registry = load_registered_tiles()
    current_attack_path = Path(current_review.get('attackReference', '')).resolve()
    if not current_attack_path.is_relative_to(current_assets_root / 'assets/sprites/monsters/registered' / current_monster_identifier):
        raise ValueError('준비 후보의 공격 기준 경로가 올바르지 않습니다.')
    for current_reference_path, current_digest in ((current_attack_path, current_review.get('attackSha256')), (current_attack_path.with_name('sheet.animation.json'), current_review.get('attackMetadataSha256'))):
        current_relative_path = current_reference_path.relative_to(current_assets_root).as_posix()
        if current_relative_path not in current_registry or sha256(read_asset_bytes(current_reference_path)).hexdigest() != current_digest or current_registry[current_relative_path]['sha256'] != current_digest:
            raise ValueError('공격 기준 시트 또는 앵커가 변경되었습니다. 준비 후보를 다시 정렬하세요.')
    with Image.open(BytesIO(current_image_bytes)) as current_image:
        if current_image.format != SHEET_PNG_FORMAT or current_image.width * current_image.height > SPRITE_SHEET_PIXEL_LIMIT or current_animation.get('sheet') != {'width': current_image.width, 'height': current_image.height}:
            raise ValueError('준비 후보 이미지와 좌표가 일치하지 않습니다.')
    if len(current_animation.get('frames', [])) != 8:
        raise ValueError('준비 후보는 8프레임이어야 합니다.')
    return {'path': current_monster_identifier, 'image': base64.b64encode(current_image_bytes).decode(), 'animation': current_animation, 'candidate': True, 'review': current_review}


def read_monster_hurt_review_candidate(current_monster_identifier):
    """명시된 로컬 검수 후보만 읽으며 등록 에셋과 혼동하지 않는다."""
    import json
    import re
    if current_monster_identifier not in MONSTER_HURT_REVIEW_IDS:
        raise ValueError('지원하지 않는 피격 후보입니다.')
    current_root_path = MONSTER_HURT_REVIEW_ROOT.resolve()
    if not current_root_path.is_dir():
        raise ValueError('피격 후보가 없습니다. 등록된 시트 또는 후보를 준비하세요.')
    current_runs = sorted((current_run for current_run in current_root_path.iterdir() if current_run.is_dir() and re.fullmatch(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}', current_run.name)), reverse=True)
    for current_run in current_runs:
        current_candidate_path = (current_run / current_monster_identifier).resolve()
        if not current_candidate_path.is_relative_to(current_root_path):
            raise ValueError('후보 경로가 허용 범위를 벗어났습니다.')
        current_paths = [current_candidate_path / current_filename for current_filename in ('sheet.png','coordinates.json','reference.json')]
        if not all(current_path.is_file() and current_path.resolve().is_relative_to(current_candidate_path) for current_path in current_paths):
            continue
        current_image_bytes = current_paths[0].read_bytes()
        if not current_image_bytes or len(current_image_bytes) > SPRITE_SHEET_IMAGE_LIMIT:
            raise ValueError('후보 PNG 크기를 확인하세요.')
        candidate_coordinate_bytes = current_paths[1].read_bytes()
        candidate_reference_bytes = current_paths[2].read_bytes()
        current_coordinates = json.loads(candidate_coordinate_bytes)
        current_reference = json.loads(candidate_reference_bytes)
        if sha256(current_image_bytes).hexdigest() != current_reference.get('sheet_sha256'):
            raise ValueError('후보 이미지 해시가 검수 기록과 다릅니다.')
        with Image.open(BytesIO(current_image_bytes)) as current_image:
            if current_image.format != SHEET_PNG_FORMAT or current_image.width * current_image.height > SPRITE_SHEET_PIXEL_LIMIT:
                raise ValueError('후보 이미지 형식 또는 크기가 올바르지 않습니다.')
            current_sheet = {'width':current_image.width, 'height':current_image.height}
        if current_coordinates.get('sheet') != current_sheet or len(current_coordinates.get('frames', [])) != 8:
            raise ValueError('후보 시트와 프레임 좌표가 일치하지 않습니다.')
        current_frames = [{'frameId':frame['frameId'], 'rect':frame['rect'], 'anchor':frame['anchor']} for frame in current_coordinates['frames']]
        current_durations = [167,166,167,167,166,167,167,166]
        current_clip = {'clipId':sprite_clip_id(HURT_ACTION, DOWN_LEFT_DIRECTION),'action':HURT_ACTION,'direction':DOWN_LEFT_DIRECTION,'frames':[{'frameId':frame['frameId'],'durationMs':duration} for frame,duration in zip(current_frames,current_durations)],'loop':False,'nextClipId':None}
        candidate_animation_identifier = 'monster.' + current_monster_identifier + '.hurt'
        candidate_source_key = 'hurt/' + current_run.name + '/' + '/'.join(
            sha256(content).hexdigest() for content in (current_image_bytes, candidate_coordinate_bytes, candidate_reference_bytes))
        with allocate_animation_revision(candidate_animation_identifier, candidate_source_key=candidate_source_key) as candidate_version_label:
            return {'image':base64.b64encode(current_image_bytes).decode(),
                    'animation':{'animationId':candidate_animation_identifier,'version':candidate_version_label,
                                 'sheet':current_sheet,'frames':current_frames,'clips':[current_clip]},
                    'path':current_monster_identifier,'candidate':True,'runtimeDimensions':{},
                    'review':{'run':current_run.name, 'version':candidate_version_label,
                              'head_basis':current_reference.get('head_basis'),'head_reference':current_reference.get('head_reference'),
                              'head_requires_review':current_reference.get('head_requires_review',True)}}
    raise ValueError('이 몬스터의 피격 후보가 없습니다.')


def execute_sprite_gif_export(command_payload_value):
    """편집 좌표를 검증하고 공통 앵커에 정렬된 검수용 GIF를 만든다."""
    if not isinstance(command_payload_value, dict) or set(command_payload_value) not in ({'image','frames','columns',PLAYBACK_FPS_FIELD}, {'image','frames','columns',PLAYBACK_FPS_FIELD,'sourceFrames'}):
        raise ValueError('GIF 입력 필드가 올바르지 않습니다.')
    current_fps_value = command_payload_value[PLAYBACK_FPS_FIELD]
    if type(current_fps_value) is not int or current_fps_value not in SPRITE_GIF_ALLOWED_FPS:
        raise ValueError('지원하지 않는 검수 FPS입니다.')
    current_sheet_request = {current_field_name: current_field_value for current_field_name,current_field_value in command_payload_value.items() if current_field_name != PLAYBACK_FPS_FIELD}
    current_sheet_result = execute_sprite_sheet_export(current_sheet_request)
    current_frame_records = current_sheet_result['coordinates']['frames']
    current_anchor_left = math.ceil(max(0, *(current_frame_record['anchor']['x'] for current_frame_record in current_frame_records)))
    current_anchor_top = math.ceil(max(0, *(current_frame_record['anchor']['y'] for current_frame_record in current_frame_records)))
    current_canvas_width = current_anchor_left + math.ceil(max(0, *(current_frame_record['rect']['width'] - current_frame_record['anchor']['x'] for current_frame_record in current_frame_records)))
    current_canvas_height = current_anchor_top + math.ceil(max(0, *(current_frame_record['rect']['height'] - current_frame_record['anchor']['y'] for current_frame_record in current_frame_records)))
    if current_canvas_width * current_canvas_height * len(current_frame_records) > SPRITE_GIF_PIXEL_BUDGET:
        raise ValueError('GIF 전체 프레임 크기가 허용 범위를 초과합니다.')
    current_sheet_image = Image.open(BytesIO(base64.b64decode(current_sheet_result['image']))).convert('RGBA')
    current_output_frames = []
    for current_frame_record in current_frame_records:
        current_frame_rect = current_frame_record['rect']
        current_frame_image = current_sheet_image.crop((current_frame_rect['x'], current_frame_rect['y'], current_frame_rect['x'] + current_frame_rect['width'], current_frame_rect['y'] + current_frame_rect['height']))
        current_canvas_image = Image.new('RGBA', (current_canvas_width, current_canvas_height), 'white')
        current_canvas_image.alpha_composite(current_frame_image, (round(current_anchor_left-current_frame_record['anchor']['x']), round(current_anchor_top-current_frame_record['anchor']['y'])))
        current_output_frames.append(current_canvas_image.convert('RGB'))
    current_duration_ms = max(10, round(100 / current_fps_value) * 10)
    current_output_stream = BytesIO()
    current_output_frames[0].save(current_output_stream, format='GIF', save_all=True, append_images=current_output_frames[1:], duration=current_duration_ms, loop=0, disposal=2)
    current_gif_bytes = current_output_stream.getvalue()
    current_job_path = SPRITE_SHEET_JOB_ROOT / current_sheet_result['id'][:19] / current_sheet_result['id']
    (current_job_path/'preview.gif').write_bytes(current_gif_bytes)
    return {'id': current_sheet_result['id'], 'gif': base64.b64encode(current_gif_bytes).decode(), 'durationMs': current_duration_ms, 'frameCount': len(current_output_frames)}


RESIZE_BY_WIDTH = 'width'
RESIZE_BY_HEIGHT = 'height'
RESIZE_BY_LONGEST_SIDE = 'longest'


def optimize_sprite_sheet(sheet, frames, columns, options):
    """공통 영역과 배율을 이용해 투명 시트를 별도 후보로 축소한다."""
    if (not isinstance(options, dict) or set(options) != {'basis', 'size', 'padding'}
            or options['basis'] not in (RESIZE_BY_WIDTH, RESIZE_BY_HEIGHT, RESIZE_BY_LONGEST_SIDE)
            or type(options['size']) is not int or options['size'] not in (128, 256, 384, 512)
            or type(options['padding']) is not int or not 0 <= options['padding'] <= 20):
        raise ValueError('최적화 기준·크기·여백을 확인하세요.')
    dimensions = {(f['rect']['width'], f['rect']['height']) for f in frames}
    if len(dimensions) != 1:
        raise ValueError('최적화하려면 모든 프레임 크기가 같아야 합니다.')
    if sheet.getchannel('A').getextrema()[0] == 255:
        raise ValueError('최적화에는 투명 배경 시트가 필요합니다.')
    pieces = []
    bounds = []
    for frame in frames:
        rect = frame['rect']
        image = sheet.crop((rect['x'], rect['y'], rect['x'] + rect['width'], rect['y'] + rect['height']))
        bbox = image.getchannel('A').getbbox()
        if bbox:
            bounds.append(bbox)
        pieces.append(image)
    if not bounds:
        raise ValueError('불투명한 스프라이트가 없어 최적화할 수 없습니다.')
    left = min(b[0] for b in bounds); top = min(b[1] for b in bounds)
    right = max(b[2] for b in bounds); bottom = max(b[3] for b in bounds)
    width, height = right-left, bottom-top
    size = options['size']
    padding = options['padding']
    source_dimension = {
        RESIZE_BY_WIDTH: width,
        RESIZE_BY_HEIGHT: height,
        RESIZE_BY_LONGEST_SIDE: max(width, height),
    }[options['basis']]
    scale = min(1.0, (size-2*padding)/source_dimension)
    out_width = max(1, math.ceil(width*scale-1e-9)); out_height = max(1, math.ceil(height*scale-1e-9))
    cell_width, cell_height = out_width+2*padding, out_height+2*padding
    count_rows = math.ceil(len(frames)/columns)
    if cell_width*columns*cell_height*count_rows > SPRITE_SHEET_PIXEL_LIMIT:
        raise ValueError('최적화 출력 시트가 허용 크기를 초과합니다.')
    output = Image.new('RGBA',(cell_width*columns,cell_height*count_rows))
    for index, (frame, image) in enumerate(zip(frames, pieces)):
        x, y = (index%columns)*cell_width, (index//columns)*cell_height
        reduced = image.crop((left,top,right,bottom)).resize((out_width,out_height),Image.Resampling.LANCZOS)
        output.paste(reduced,(x+padding,y+padding))
        old_anchor = frame['anchor']
        frame['anchor'] = {'x':padding+(old_anchor['x']-left)*out_width/width,'y':padding+(old_anchor['y']-top)*out_height/height}
        frame['rect'] = {'x':x,'y':y,'width':cell_width,'height':cell_height}
    return output, frames, {'left':left,'top':top,'padding':padding,'scaleX':out_width/width,'scaleY':out_height/height}


def execute_sprite_sheet_export(command_payload_value, *, mirror_frames=False):
    if not isinstance(command_payload_value, dict) or not {'image','frames','columns'} <= set(command_payload_value) or set(command_payload_value)-{'image','frames','columns','sourceFrames','alignAnchors',PLAYBACK_FPS_FIELD,'optimize'}:
        raise ValueError('시트 내보내기 입력 필드가 올바르지 않습니다.')
    current_playback_fps = command_payload_value.get(PLAYBACK_FPS_FIELD, 6)
    if type(current_playback_fps) is not int or current_playback_fps not in SPRITE_GIF_ALLOWED_FPS:
        raise ValueError('지원하지 않는 FPS입니다.')
    current_align_anchors = command_payload_value.get('alignAnchors', False)
    if type(current_align_anchors) is not bool:
        raise ValueError('앵커 정렬 옵션은 불리언이어야 합니다.')
    try:
        current_image_bytes = base64.b64decode(command_payload_value['image'], validate=True)
    except (ValueError, TypeError, binascii.Error) as current_decode_error:
        raise ValueError('PNG 이미지의 base64 형식이 올바르지 않습니다.') from current_decode_error
    if not current_image_bytes or len(current_image_bytes) > SPRITE_SHEET_IMAGE_LIMIT:
        raise ValueError('PNG 이미지는 64MB 이하여야 합니다.')
    with Image.open(BytesIO(current_image_bytes)) as current_source_image:
        if current_source_image.format != SHEET_PNG_FORMAT or current_source_image.width * current_source_image.height > SPRITE_SHEET_PIXEL_LIMIT or getattr(current_source_image, 'n_frames', 1) != 1:
            raise ValueError('단일 프레임 PNG와 50,331,648픽셀 이하 이미지만 지원합니다.')
        current_source_image.load()
        current_source_image = current_source_image.convert('RGBA')
    current_frame_records = command_payload_value['frames']
    if not isinstance(current_frame_records, list) or not 1 <= len(current_frame_records) <= SPRITE_SHEET_FRAME_LIMIT:
        raise ValueError('프레임은 1~128개여야 합니다.')
    current_column_count=command_payload_value['columns']
    if type(current_column_count) is not int or not 1<=current_column_count<=SPRITE_SHEET_FRAME_LIMIT:raise ValueError('출력 열 수 범위 오류')
    current_source_bounds = command_payload_value.get('sourceFrames')
    if current_source_bounds is not None:
        if not isinstance(current_source_bounds,list) or len(current_source_bounds)!=len(current_frame_records):
            raise ValueError('원본 셀 경계 수가 프레임 수와 다릅니다.')
        for current_source_bound in current_source_bounds:
            if not isinstance(current_source_bound,list) or len(current_source_bound)!=4 or any(type(current_bound_value) is not int for current_bound_value in current_source_bound):
                raise ValueError('원본 셀 경계는 정수 4개여야 합니다.')
            current_bound_left,current_bound_top,current_bound_width,current_bound_height=current_source_bound
            if not (current_bound_left>=0 and current_bound_top>=0 and current_bound_width>0 and current_bound_height>0 and current_bound_left+current_bound_width<=current_source_image.width and current_bound_top+current_bound_height<=current_source_image.height):
                raise ValueError('원본 셀 경계가 이미지 범위를 벗어났습니다.')
    current_output_frames = []
    for current_frame_index, current_frame_record in enumerate(current_frame_records):
        if not isinstance(current_frame_record,dict) or set(current_frame_record) != {'x','y','width','height','anchorX','anchorY'} or any(type(current_frame_record[current_field_name]) is not int for current_field_name in ('x','y','width','height')) or any(type(current_frame_record[current_field_name]) not in (int,float) or not math.isfinite(current_frame_record[current_field_name]) for current_field_name in ('anchorX','anchorY')):
            raise ValueError(f'{current_frame_index+1}번 프레임 크롭은 정수, 앵커는 유한한 숫자여야 합니다.')
        current_left, current_top = current_frame_record['x'], current_frame_record['y']
        current_width, current_height = current_frame_record['width'], current_frame_record['height']
        current_frame_anchor_x, current_frame_anchor_y = current_frame_record['anchorX'], current_frame_record['anchorY']
        if not (current_width > 0 and current_height > 0 and abs(current_left)<=SPRITE_SHEET_PIXEL_LIMIT and abs(current_top)<=SPRITE_SHEET_PIXEL_LIMIT and abs(current_frame_anchor_x)<=SPRITE_SHEET_PIXEL_LIMIT and abs(current_frame_anchor_y)<=SPRITE_SHEET_PIXEL_LIMIT):
            raise ValueError(f'{current_frame_index+1}번 프레임 크롭 또는 앵커가 원본 범위를 벗어났습니다.')
        current_output_frames.append({'frameId':f'frame.{current_frame_index}','rect':{'x':0,'y':0,'width':current_width,'height':current_height},'anchor':{'x':current_frame_anchor_x,'y':current_frame_anchor_y},'source':current_frame_record})
    if current_align_anchors:
        if any(not float(current_frame_record['anchor'][current_axis_name]).is_integer() for current_frame_record in current_output_frames for current_axis_name in ('x','y')):
            raise ValueError('앵커 정렬 저장은 정수 픽셀 앵커만 지원합니다.')
        current_common_anchor_x = max(0, *(int(current_frame_record['anchor']['x']) for current_frame_record in current_output_frames))
        current_common_anchor_y = max(0, *(int(current_frame_record['anchor']['y']) for current_frame_record in current_output_frames))
        current_cell_width = current_common_anchor_x + max(0, *(current_frame_record['rect']['width']-int(current_frame_record['anchor']['x']) for current_frame_record in current_output_frames))
        current_cell_height = current_common_anchor_y + max(0, *(current_frame_record['rect']['height']-int(current_frame_record['anchor']['y']) for current_frame_record in current_output_frames))
        for current_frame_record in current_output_frames:
            current_frame_record['offset'] = (current_common_anchor_x-int(current_frame_record['anchor']['x']), current_common_anchor_y-int(current_frame_record['anchor']['y']))
            current_frame_record['rect']['width'] = current_cell_width
            current_frame_record['rect']['height'] = current_cell_height
            current_frame_record['anchor'] = {'x':current_common_anchor_x,'y':current_common_anchor_y}
    current_sheet_width=0
    current_sheet_height=0
    for current_row_start in range(0,len(current_output_frames),current_column_count):
        current_row_frames=current_output_frames[current_row_start:current_row_start+current_column_count]
        current_row_width=0
        for current_frame_record in current_row_frames:
            current_frame_record['rect']['x']=current_row_width
            current_frame_record['rect']['y']=current_sheet_height
            current_row_width+=current_frame_record['rect']['width']
        current_sheet_width=max(current_sheet_width,current_row_width)
        current_sheet_height+=max(current_frame_record['rect']['height'] for current_frame_record in current_row_frames)
    if current_sheet_width*current_sheet_height>SPRITE_SHEET_PIXEL_LIMIT:raise ValueError('출력 시트는 50,331,648픽셀 이하여야 합니다.')
    current_output_image=Image.new('RGBA',(current_sheet_width,current_sheet_height))
    for current_frame_index,current_frame_record in enumerate(current_output_frames):
        current_source_rect=current_frame_record['source']
        current_bound_left,current_bound_top,current_bound_width,current_bound_height=current_source_bounds[current_frame_index] if current_source_bounds is not None else (0,0,current_source_image.width,current_source_image.height)
        current_clip_left=max(current_source_rect['x'],current_bound_left)
        current_clip_top=max(current_source_rect['y'],current_bound_top)
        current_clip_right=min(current_source_rect['x']+current_source_rect['width'],current_bound_left+current_bound_width)
        current_clip_bottom=min(current_source_rect['y']+current_source_rect['height'],current_bound_top+current_bound_height)
        if current_clip_right>current_clip_left and current_clip_bottom>current_clip_top:
            current_offset_x,current_offset_y=current_frame_record.pop('offset',(0,0))
            current_output_image.paste(current_source_image.crop((current_clip_left,current_clip_top,current_clip_right,current_clip_bottom)),(current_frame_record['rect']['x']+current_offset_x+current_clip_left-current_source_rect['x'],current_frame_record['rect']['y']+current_offset_y+current_clip_top-current_source_rect['y']))
        else:
            current_frame_record.pop('offset',None)
    current_transform = None
    current_optimization = command_payload_value.get('optimize')
    if current_optimization is not None:
        current_output_image, current_output_frames, current_transform = optimize_sprite_sheet(current_output_image, current_output_frames, current_column_count, current_optimization)
    current_output_stream = BytesIO()
    if mirror_frames:
        for frame in current_output_frames:
            rect = frame['rect']
            x, y, width, height = (rect[k] for k in ('x', 'y', 'width', 'height'))
            box = (x, y, x + width, y + height)
            current_output_image.paste(current_output_image.crop(box).transpose(Image.Transpose.FLIP_LEFT_RIGHT), box)
            frame['anchor']['x'] = width - frame['anchor']['x']
    current_output_image.save(current_output_stream,format=SHEET_PNG_FORMAT)
    current_output_bytes = current_output_stream.getvalue()
    current_identifier = datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y-%m-%d_%H-%M-%S')+'-'+uuid4().hex[:8]
    current_job_directory = SPRITE_SHEET_JOB_ROOT / current_identifier[:19] / current_identifier
    current_job_directory.mkdir(parents=True,exist_ok=False)
    current_coordinate_map = {'schemaVersion':1,PLAYBACK_FPS_FIELD:current_playback_fps,'image':'sprite-sheet.png','sheet':{'width':current_output_image.width,'height':current_output_image.height},'sourceSha256':sha256(current_image_bytes).hexdigest(),'sha256':sha256(current_output_bytes).hexdigest(),'frames':current_output_frames}
    if mirror_frames:
        current_coordinate_map['mirroredFrames'] = True
    if current_transform is not None: current_coordinate_map['optimization'] = current_transform
    (current_job_directory/'source.png').write_bytes(current_image_bytes)
    (current_job_directory/'sprite-sheet.png').write_bytes(current_output_bytes)
    write_record_atomically(current_job_directory/'coordinates.json',current_coordinate_map)
    write_record_atomically(current_job_directory/'request.json',{**command_payload_value,'image':None,'sourceSha256':current_coordinate_map['sourceSha256']})
    return {'id':current_identifier,'image':base64.b64encode(current_output_bytes).decode(),'coordinates':current_coordinate_map}


def registered_baseline_sheets():
    return read_baselines(SPRITE_BASELINE_ROOT.resolve())



def sprite_source_paths(metadata_path):
    stem = metadata_path.name.removesuffix('.animation.json')
    for name in (stem + '.source', 'source'):
        paths = [metadata_path.with_name(name + ext) for ext in ('.yaml', '.json')]
        existing = [path for path in paths if path.exists()]
        if existing:
            return existing
    return []


def validate_field_shadow(profile):
    limits = {'width': (.05, 3), 'height': (.025, 1.5)}
    if (not isinstance(profile, dict) or set(profile) != set(limits) | {'kind'}
            or profile['kind'] not in ('ground', 'air')):
        raise ValueError('몬스터 그림자 유형과 크기가 필요합니다.')
    for key, (low, high) in limits.items():
        value = profile[key]
        if type(value) not in (int, float) or not low <= value <= high:
            raise ValueError('몬스터 그림자 범위 오류 · ' + key)
    if profile['height'] != profile['width'] / 2:
        raise ValueError('몬스터 그림자의 너비와 높이는 2:1이어야 합니다.')


def validate_battle_sprite_shadow(profile):
    limits = {'width': (0.05, 3), 'height': (0.01, 1.5), 'opacity': (0, 1)}
    if not isinstance(profile, dict) or set(profile) != set(limits):
        raise ValueError('전투 그림자의 너비·높이·불투명도가 필요합니다.')
    for key, (low, high) in limits.items():
        value = profile[key]
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError('전투 그림자 범위 오류 · ' + key)


def validate_body_reference(reference, frames):
    """저장한 머리 기준이 한 프레임의 앵커 위에 있는지 검사한다."""
    if (not isinstance(reference, dict) or set(reference) != {'frameId', 'headY'}
            or not isinstance(reference['frameId'], str)
            or type(reference['headY']) not in (int, float) or not math.isfinite(reference['headY'])):
        raise ValueError('머리 기준 메타데이터 형식 오류')
    matches = [frame for frame in frames if frame['frameId'] == reference['frameId']]
    if len(matches) != 1 or not (0 <= reference['headY'] < matches[0]['rect']['height'] and reference['headY'] < matches[0]['anchor']['y']):
        raise ValueError('머리 기준은 배치 앵커보다 위의 프레임 내부여야 합니다.')


def update_body_reference(metadata, request, frames, previous_frames, exported_frames, optimization=None):
    """화면의 1부터 시작하는 프레임 번호를 영구 프레임 ID에 연결한다."""
    if optimization is not None and 'bodyReference' in request:
        value = request['bodyReference']
        if (not isinstance(value, dict) or set(value) != {'frame', 'headY'}
                or type(value['frame']) is not int or not 1 <= value['frame'] <= len(frames)
                or type(value['headY']) not in (int, float) or not math.isfinite(value['headY'])):
            raise ValueError('머리 기준 프레임 또는 Y가 올바르지 않습니다.')
        reference = {'frameId':frames[value['frame']-1]['frameId'], 'headY':optimization['padding']+(value['headY']-optimization['top'])*optimization['scaleY']}
        validate_body_reference(reference, frames)
        metadata['bodyReference'] = reference
        return True
    if optimization is not None and 'bodyReference' in metadata:
        reference = metadata['bodyReference']
        validate_body_reference(reference, previous_frames)
        index = next(i for i, frame in enumerate(previous_frames) if frame['frameId'] == reference['frameId'])
        old = previous_frames[index]; source = exported_frames[index]['source']
        y = old['rect']['y'] + reference['headY'] - source['y']
        reference = {'frameId': frames[index]['frameId'], 'headY': optimization['padding'] + (y-optimization['top'])*optimization['scaleY']}
        validate_body_reference(reference, frames)
        metadata['bodyReference'] = reference
        return True
    if 'bodyReference' in request:
        value = request['bodyReference']
        if (not isinstance(value, dict) or set(value) != {'frame', 'headY'}
                or type(value['frame']) is not int or not 1 <= value['frame'] <= len(frames)):
            raise ValueError('머리 기준 프레임 또는 Y가 올바르지 않습니다.')
        reference = {'frameId': frames[value['frame'] - 1]['frameId'], 'headY': value['headY']}
        validate_body_reference(reference, frames)
        metadata['bodyReference'] = reference
        return True
    if 'bodyReference' in metadata:
        reference = metadata['bodyReference']
        validate_body_reference(reference, previous_frames)
        index = next(i for i, frame in enumerate(previous_frames) if frame['frameId'] == reference['frameId'])
        old, source = previous_frames[index], exported_frames[index]['source']
        if (any(old['rect'][k] != source[k] for k in ('x', 'y', 'width', 'height'))
                or old['anchor']['y'] != source['anchorY']):
            raise ValueError('머리 기준 프레임의 크롭·앵커를 변경했습니다. 머리 기준을 다시 지정하세요.')
    return False


def sheet_result_label(path: str, names: list[str], fallback: str) -> str:
    """카탈로그에 이름이 없는 시트는 기존 경로 표시를 유지한다. 사용자 별칭은 별도 필드로 전달한다."""
    if names and path.startswith(REGISTERED_MONSTER_PREFIX):
        return ' / '.join(names)
    if names and path.startswith(CHARACTER_PREFIX):
        return ' / '.join(names) + ' · ' + Path(path).stem
    return fallback


def sheet_frame_sizes(animation, image_name):
    """시트 전체 크기 대신 좌표맵의 실제 프레임 크기를 순서대로 한 번씩 반환한다."""
    sizes = {}
    if not animation or not animation.get('frames'):
        return []
    if 'sheets' in animation and not any(sheet['image'] == image_name for sheet in animation['sheets']):
        return []
    for frame in select_sprite_texture_frames(animation, image_name):
        rect = frame.get('rect') or {}
        size = rect.get('width'), rect.get('height')
        if all(type(value) is int and value > 0 for value in size):
            sizes[size] = None
    return [list(size) for size in sizes]


def execute_baseline_sheet_command(current_command_name,current_payload_record):
    import json
    current_root_path = SPRITE_BASELINE_ROOT.resolve()
    current_sheet_records = registered_baseline_sheets()
    if current_command_name==SHEET_SEARCH_COMMAND:
        current_search_tokens=current_payload_record['query'].casefold().split()
        from .sheet_labels import labels_for
        aliases = labels_for(BASELINE_SOURCE)
        items = []
        for path, (image, sidecar, coordinates) in current_sheet_records.items():
            label = str(sidecar.get('description', image.stem))
            terms = ' '.join([path, label, aliases.get(path, '')]).casefold()
            if all(token in terms for token in current_search_tokens):
                item = {'path':path, 'label':label, 'frameSizes':sheet_frame_sizes(coordinates, image.name), 'sha256':sha256(image.read_bytes()).hexdigest()}
                item['previewKey'] = card_preview.describe(current_root_path, path, item['sha256'], coordinates)
                if path in aliases:
                    item['displayLabel'] = aliases[path]
                items.append(item)
        return {'items':items}
    if current_payload_record['path'] not in current_sheet_records:
        raise ValueError('목록에 있는 베이스라인 시트를 선택하세요.')
    current_image_path,current_sidecar_record,current_coordinate_record=current_sheet_records[current_payload_record['path']]
    if current_image_path.stat().st_size>SPRITE_SHEET_IMAGE_LIMIT:
        raise ValueError('편집기는 64MB 이하 PNG만 지원합니다.')
    current_image_bytes=current_image_path.read_bytes()
    current_layout_record=current_sidecar_record['layout']
    if any(type(current_layout_record.get(current_field_name)) is not int or current_layout_record[current_field_name]<1 for current_field_name in ('columns','rows')):
        raise ValueError('베이스라인 행·열은 양의 정수여야 합니다.')
    if current_coordinate_record['sha256'] != sha256(current_image_bytes).hexdigest():
        raise ValueError('베이스라인 이미지와 좌표맵 해시 불일치')
    dimensions = {key:current_sidecar_record[key] for key in ('gameBodyHeight','referenceBodyHeight','bodyReference') if key in current_sidecar_record}
    if 'bodyReference' in dimensions:
        validate_body_reference(dimensions['bodyReference'], (current_coordinate_record or {}).get('frames', []))
    return {'previewKey':card_preview.describe(current_root_path,current_payload_record['path'],current_coordinate_record['sha256'],current_coordinate_record),'runtimeDimensions':dimensions,'imageSha256':sha256(current_image_bytes).hexdigest(),'path':current_payload_record['path'],'image':base64.b64encode(current_image_bytes).decode(),'animation':current_coordinate_record,'layout':current_layout_record,'metadataSha256':baseline_digest(current_sidecar_record,current_coordinate_record)}


def sprite_sheet_thumbnail(source, path):
    """검색에 등록된 시트만 읽고 카드에 맞는 PNG를 반환한다."""
    from workflow.common.map_tile_assets import load_registered_tiles, resolve_registered_asset
    if source == BASELINE_SOURCE:
        sheet = registered_baseline_sheets().get(path)
        if sheet is None:
            raise ValueError('목록에 있는 베이스라인 시트를 선택하세요.')
        image_path = sheet[0]
    elif source == ASSETS_SOURCE:
        root, records = load_registered_tiles()
        if path not in records or not is_sprite_sheet(path, records[path]):
            raise ValueError('등록된 스프라이트 PNG를 선택하세요.')
        prefix = 'assets/sprites' if path.startswith('assets/sprites/') else 'assets/characters'
        image_path, _ = resolve_registered_asset(path, root, records, prefix)
    else:
        raise ValueError('지원하지 않는 스프라이트 원본입니다.')
    with Image.open(image_path) as image:
        if image.width * image.height > SPRITE_SHEET_PIXEL_LIMIT:
            raise ValueError('시트 미리보기 픽셀 한도를 초과했습니다.')
        image.thumbnail((160, 160))
        output = BytesIO()
        image.save(output, format=SHEET_PNG_FORMAT)
        return output.getvalue()


def select_sprite_texture_frames(current_animation_record,current_image_name):
    """패킹 시트는 선택 이미지에 속한 프레임만 편집한다."""
    current_frame_records=current_animation_record['frames']
    if 'sheets' not in current_animation_record:return current_frame_records
    current_matching_sheets=[current_sheet_record for current_sheet_record in current_animation_record['sheets'] if current_sheet_record['image']==current_image_name]
    if len(current_matching_sheets)!=1:raise ValueError('선택 이미지의 패킹 시트 등록이 정확히 하나여야 합니다.')
    current_selected_frames=[current_frame_record for current_frame_record in current_frame_records if current_frame_record.get('texture')==current_image_name]
    if not current_selected_frames:raise ValueError('선택 이미지에 등록된 프레임이 없습니다.')
    return current_selected_frames


def is_retired_sprite(record):
    source = record.get('source', {})
    return source.get('lifecycle_status') == RETIRED_SPRITE_STATUS or bool(source.get('retirement_reason'))


def sprite_metadata_by_directory(registry):
    directories = {}
    for path, record in registry.items():
        if path.endswith('.animation.json') and not is_retired_sprite(record):
            directories.setdefault(Path(path).parent, []).append(path)
    return directories


def registered_sprite_metadata_paths(asset_path, directories):
    """여러 좌표맵이 함께 있으면 같은 파일명의 시트와 연결한다."""
    image = Path(asset_path)
    candidates = directories.get(image.parent, [])
    if len(candidates) <= 1:
        return candidates
    own_metadata = image.with_suffix('.animation.json').as_posix()
    return [own_metadata] if own_metadata in candidates else []


def is_sprite_sheet(path, record):
    return (path.endswith('.png') and not is_retired_sprite(record)
            and (path.startswith('assets/sprites/') or (path.startswith('assets/characters/') and '/animations/' in path)))


def validate_sprite_frame_markers(markers, animation):
    if not isinstance(markers, list): raise ValueError('프레임 마커는 목록이어야 합니다.')
    clips = {clip['clipId']: clip for clip in animation.get('clips', [])}
    seen, hurt_clips = set(), set()
    for marker in markers:
        if not isinstance(marker, dict) or set(marker) != {'clipId', 'frameIndex', 'type'}:
            raise ValueError('프레임 마커 형식 오류')
        clip_id, index, kind = marker['clipId'], marker['frameIndex'], marker['type']
        if not isinstance(clip_id, str) or clip_id not in clips or type(index) is not int or index < 0 or index >= len(clips[clip_id]['frames']):
            raise ValueError('마커가 존재하지 않는 클립 프레임을 참조합니다.')
        if kind not in (HIT_MARKER, HURT_START_MARKER):
            raise ValueError('지원하지 않는 프레임 마커입니다.')
        key = (clip_id, index, kind)
        if key in seen:
            raise ValueError('프레임 마커가 중복되었습니다.')
        if kind == HURT_START_MARKER:
            if clip_id in hurt_clips:
                raise ValueError('피격 시작 마커는 클립당 하나만 허용합니다.')
            hurt_clips.add(clip_id)
        seen.add(key)


COMPANION_ID_PATTERN = r'[a-z][a-z0-9_-]{0,63}'


def battle_companions(root):
    import re
    import yaml
    from workflow.common.strict_yaml import UniqueConfigLoader

    ledger = root / 'ledger'
    manifest = yaml.load(read_asset_bytes(ledger / 'manifest.yaml'), Loader=UniqueConfigLoader)
    items = []
    for name, digest in sorted(manifest['actors'].items()):
        match = re.fullmatch(r'actors/companion-(' + COMPANION_ID_PATTERN + r')\.yaml', name)
        if not match:
            continue
        actor = match[1]
        if (ledger / name).is_symlink():
            raise ValueError('동료 원장 링크 오류 ' + actor)
        raw = read_asset_bytes(ledger / name)
        if sha256(raw).hexdigest() != digest:
            raise ValueError('동료 원장 해시 불일치 ' + actor)
        doc = companion_index(raw)
        profile, = doc['sprite_profiles']['rows']
        if profile[:2] != [actor, COMPANION_PROFILE]:
            raise ValueError('동료 프로필 불일치 ' + actor)
        if profile[4]:
            continue
        bindings = doc['sprite_action_bindings']['rows']
        if not any(row[:3] == [actor, BATTLE_CONTEXT, ATTACK_ACTION] for row in bindings):
            continue
        item = dict(id=actor, name=profile[2], direction=profile[3])
        for context, action in [(STORY_CONTEXT, IDLE_ACTION), (BATTLE_CONTEXT, ATTACK_ACTION)]:
            matches = [row for row in bindings if row[:3] == [actor, context, action]]
            if len(matches) != 1:
                raise ValueError('동료 동작 등록 오류 ' + actor + '/' + action)
            animation, version, clip = matches[0][3:6]
            sheets = [row for row in doc['sprite_sheet_versions']['rows'] if row[:2] == [animation, version]]
            paths = [row[4] for row in sheets]
            if (len(paths) != 1 or not paths[0].startswith(f'assets/characters/{actor}/animations/')
                    or '..' in Path(paths[0]).parts or not paths[0].endswith('.animation.json')):
                raise ValueError('동료 시트 경로 오류 ' + actor)
            history = sheets[0][5].get('sheetHistoryId') if len(sheets[0]) > 5 else None
            if history and version not in ('v1.edit-' + history, 'main.edit-' + history):
                raise ValueError('동료 시트 이력 불일치')
            item[action] = dict(animationId=animation, version=version.split('.edit-')[0] if history else version, clipId=clip,
                                path=paths[0].removesuffix('.animation.json') + '.png')
        items.append(item)
    return {'items': items}


@lru_cache(maxsize=512)
def _animation_index(raw):
    """검색 전용 데이터. 편집 명령에는 공유 객체를 넘기지 않는다."""
    animation = json.loads(raw)
    identifier = animation.get('animationId')
    if not isinstance(identifier, str) or not identifier:
        raise ValueError('애니메이션 식별자 누락')
    return identifier, animation


def load_sheet_catalog(folder):
    """전체 목록에서만 독립적인 원장 복원을 겹쳐 실행한다. 두 결과는 같은 발행 세대여야 한다."""
    from workflow.common.map_tile_assets import load_registered_tiles

    root = resolve_registry_root()
    manifest = root / MANIFEST_PATH
    if folder or not manifest.is_file():
        return load_registered_tiles(folder_prefix=folder)
    generation = sha256(manifest.read_bytes()).digest()
    with ThreadPoolExecutor(max_workers=1) as pool:
        index = pool.submit(prepare_animation_index, root, generation)
        catalog = load_registered_tiles(root)
        index.result()
    if sha256(manifest.read_bytes()).digest() != generation:
        raise ValueError('시트 목록 조회 중 원장 세대 변경')
    return catalog


@registry_read_scope()
def execute_sprite_asset_command(current_command_name,current_payload_record):
    import json
    searching = current_command_name == SHEET_SEARCH_COMMAND
    if searching and current_payload_record == {'source': BATTLE_COMPANIONS_SOURCE, 'query': ''}:
        with hold_sprite_asset_update_lock() as root:
            return battle_companions(root)

    expected = {'query'} if searching else {'path'}
    if (
        not isinstance(current_payload_record, dict)
        or set(current_payload_record) not in (expected, expected | {'source'})
        or any(not isinstance(value, str) for value in current_payload_record.values())
    ):
        raise ValueError('스프라이트 검색 입력 형식 오류')
    current_source_kind = current_payload_record.get('source', ASSETS_SOURCE)
    if current_command_name == SHEET_IMAGE_COMMAND:
        if current_source_kind == READY_CANDIDATE_SOURCE:
            return read_monster_ready_review_candidate(current_payload_record['path'])
        if current_source_kind == HURT_CANDIDATE_SOURCE:
            return read_monster_hurt_review_candidate(current_payload_record['path'])
    folder = None
    if searching and current_source_kind == BATTLE_MOTIONS_SOURCE:
        import re
        folder = current_payload_record['query']
        if not re.fullmatch(r'assets/(?:characters/[a-z0-9_-]+/animations/(?:light-leather/)?|sprites/monsters/registered/[a-z0-9_-]+/)', folder):
            raise ValueError('전투 모션 폴더가 올바르지 않습니다.')
        current_source_kind = ASSETS_SOURCE
    if current_source_kind not in (ASSETS_SOURCE,BASELINE_SOURCE):raise ValueError('지원하지 않는 스프라이트 원본입니다.')
    if current_source_kind==BASELINE_SOURCE:return execute_baseline_sheet_command(current_command_name,current_payload_record)
    # 개별 시트의 좌표맵과 출처는 이미지와 같은 폴더에서만 찾는다.
    if not searching:
        folder = current_payload_record['path'].rpartition('/')[0] + '/'
    current_repository_path,current_registry_records=load_sheet_catalog(folder)
    current_sprite_records={current_asset_path:current_asset_record for current_asset_path,current_asset_record in current_registry_records.items() if is_sprite_sheet(current_asset_path, current_asset_record)}
    directories = sprite_metadata_by_directory(current_registry_records)
    if searching:
        current_search_tokens=current_payload_record['query'].casefold().split()
        from .sheet_labels import labels_for
        aliases = labels_for(ASSETS_SOURCE)
        current_animation_lookup={}
        animations_by_path = {}
        metadata_by_image = {path: registered_sprite_metadata_paths(path, directories) for path in current_sprite_records}
        for current_metadata_path in {path for matches in metadata_by_image.values() for path in matches}:
            current_metadata_record = current_registry_records[current_metadata_path]
            current_metadata_file=(current_repository_path/current_metadata_path).resolve()
            if not current_metadata_file.is_relative_to(current_repository_path):raise ValueError('애니메이션 메타데이터 경로 이탈')
            current_metadata_bytes=read_asset_bytes(current_metadata_file, current_metadata_record['sha256'])
            if sha256(current_metadata_bytes).hexdigest()!=current_metadata_record['sha256']:raise ValueError('애니메이션 메타데이터 해시 불일치')
            current_animation_lookup[current_metadata_path], animations_by_path[current_metadata_path] = _animation_index(current_metadata_bytes)
        image_ids = {image: [current_animation_lookup[path] for path in paths] for image, paths in metadata_by_image.items()}
        from workflow.common.animation_labels import add_character_labels, find_animation_label
        from workflow.common.strict_yaml import UniqueConfigLoader
        import yaml
        label_path = current_repository_path / UI_DIRECTORY / LABEL_CATALOG
        labels = {}
        if label_path.is_file() and label_path.resolve().is_relative_to(current_repository_path):
            catalog = yaml.load(label_path.read_text(), Loader=UniqueConfigLoader)
            labels = {row['animationId']: row['displayNameKo'] for row in catalog['animations']}
        items = []
        if not folder or folder.startswith('assets/characters/') and not folder.startswith('assets/characters/garam/'):
            add_character_labels(labels, current_repository_path)
        for path, record in current_sprite_records.items():
            ids = image_ids[path]
            names = [name for key in ids if (name := find_animation_label(key, labels))]
            label = record.get('name') or ' · '.join([*Path(path).parts[2:-1], Path(path).stem])
            terms = ' '.join([path, label, record['managementId'], *ids, *names, aliases.get(path, '')]).casefold()
            if all(token in terms for token in current_search_tokens):
                label = sheet_result_label(path, names, label)
                metadata = metadata_by_image[path]
                sizes = sheet_frame_sizes(animations_by_path[metadata[0]], Path(path).name) if metadata else []
                items.append({'path': path, 'label': label, 'sha256': record['sha256'],
                              'previewKey': card_preview.describe(current_repository_path, path, record['sha256'],
                                                                  animations_by_path[metadata[0]] if metadata else None),
                              'animationIds': ids, 'frameSizes': sizes})
                if path in aliases:
                    items[-1]['displayLabel'] = aliases[path]
        return {'items': items}
    current_asset_path=current_payload_record['path']
    if current_asset_path not in current_sprite_records:raise ValueError('등록된 스프라이트 PNG를 선택하세요.')
    current_image_path=(current_repository_path/current_asset_path).resolve()
    if not current_image_path.is_relative_to(current_repository_path):raise ValueError('에셋 경로가 저장소 밖을 가리킵니다.')
    if current_image_path.stat().st_size>SPRITE_SHEET_IMAGE_LIMIT:raise ValueError('편집기는 64MB 이하 PNG만 지원합니다.')
    current_image_bytes=current_image_path.read_bytes()
    if sha256(current_image_bytes).hexdigest()!=current_sprite_records[current_asset_path]['sha256']:raise ValueError(f'등록부와 스프라이트 해시가 다릅니다. {current_asset_path} · 원본 저장 직후라면 원장 발행이 끝난 뒤 다시 불러오세요. 계속되면 에셋 서버의 발행 오류를 확인하세요.')
    current_metadata_matches=[current_registry_records[path] for path in registered_sprite_metadata_paths(current_asset_path,directories)]
    current_animation_record=None
    if len(current_metadata_matches)==1:
        current_metadata_file=(current_repository_path/current_metadata_matches[0]['path']).resolve()
        if not current_metadata_file.is_relative_to(current_repository_path):raise ValueError('좌표맵 경로 이탈')
        current_metadata_bytes=read_asset_bytes(current_metadata_file, current_metadata_matches[0]['sha256'])
        if sha256(current_metadata_bytes).hexdigest()!=current_metadata_matches[0]['sha256']:raise ValueError('좌표맵 해시 불일치')
        current_animation_record=json.loads(current_metadata_bytes)
        if 'sheets' in current_animation_record:
            current_selected_frames=select_sprite_texture_frames(current_animation_record,current_image_path.name)
            current_selected_identifiers={current_frame_record['frameId'] for current_frame_record in current_selected_frames}
            current_selected_clips=[current_clip_record for current_clip_record in current_animation_record['clips'] if all(current_clip_frame['frameId'] in current_selected_identifiers for current_clip_frame in current_clip_record['frames'])]
            current_animation_record={**current_animation_record,'frames':current_selected_frames,'clips':current_selected_clips}
            if 'markers' in current_animation_record:
                selected_ids={clip['clipId'] for clip in current_selected_clips}
                current_animation_record['markers']=[marker for marker in current_animation_record['markers'] if marker['clipId'] in selected_ids]

    current_runtime_dimensions={}
    if current_animation_record:
        current_runtime_dimensions={current_field_name:current_animation_record[current_field_name] for current_field_name in ('referenceBodyHeight','gameBodyHeight','frontDistance') if current_field_name in current_animation_record}
        current_ledger_source=read_actor_source(current_metadata_file, include_actor_height=True)
        current_manifest_paths=[] if current_ledger_source else sprite_source_paths(current_metadata_file)
        if current_ledger_source:
            current_manifest_record,current_source_hash,current_image_record,actor_height_percent=current_ledger_source
            if current_image_record[3]!=current_sprite_records[current_asset_path]['sha256']:
                raise ValueError('캐릭터 원장 이미지 해시 불일치')
            current_runtime_dimensions['sourceSha256']=current_source_hash
        if len(current_manifest_paths)>1:raise ValueError('source.yaml과 source.json이 중복되었습니다.')
        if current_manifest_paths:
            import yaml
            from workflow.common.map_tile_assets import UniqueAssetYamlLoader
            current_manifest_path=current_manifest_paths[0].resolve()
            if not current_manifest_path.is_relative_to(current_repository_path):raise ValueError('출처 메타데이터 경로 이탈')
            current_manifest_record=yaml.load(current_manifest_path.read_text(),Loader=UniqueAssetYamlLoader) if current_manifest_path.suffix=='.yaml' else json.loads(current_manifest_path.read_text())
            current_manifest_registration=current_registry_records.get(current_manifest_path.relative_to(current_repository_path).as_posix())
            if current_manifest_registration:
                current_runtime_dimensions['sourceSha256']=current_manifest_registration['sha256']
        if current_ledger_source or current_manifest_paths:
            if not isinstance(current_manifest_record,dict):raise ValueError('출처 메타데이터는 객체여야 합니다.')
            current_runtime_dimensions.update({current_field_name:current_manifest_record[current_field_name] for current_field_name in ('referenceBodyHeight','gameBodyHeight','frontDistance') if current_field_name in current_manifest_record})
            if 'fieldShadow' in current_manifest_record and current_asset_path.startswith('assets/sprites/monsters/'):
                validate_field_shadow(current_manifest_record['fieldShadow'])
                current_runtime_dimensions['fieldShadow']=current_manifest_record['fieldShadow']
                if not current_runtime_dimensions.get('sourceSha256'):raise ValueError('등록 출처 해시 누락')
            if current_asset_path.startswith('assets/sprites/monsters/registered/'):
                current_battle_shadow=current_manifest_record.get('battleShadow', {'width':0.48,'height':0.1,'opacity':0.45})
                validate_battle_sprite_shadow(current_battle_shadow)
                current_runtime_dimensions['battleShadow']=current_battle_shadow
                if not current_runtime_dimensions.get('sourceSha256'):raise ValueError('등록 출처 해시 누락')
            current_body_reference=current_manifest_record.get('bodyReference')
            if current_body_reference is not None:
                validate_body_reference(current_body_reference, current_animation_record['frames'])
                current_runtime_dimensions['bodyReference']=current_body_reference
        if current_ledger_source and actor_height_percent is not None:
            current_runtime_dimensions['profileHeightPercent'] = actor_height_percent
            current_runtime_dimensions['gameBodyHeight'] = 80 * actor_height_percent / 100
        for current_dimension_value in (current_runtime_dimensions[current_dimension_name] for current_dimension_name in ('referenceBodyHeight','gameBodyHeight') if current_dimension_name in current_runtime_dimensions):
            if type(current_dimension_value) not in (int,float) or not math.isfinite(current_dimension_value) or current_dimension_value<=0:raise ValueError('게임 신체 높이는 유한한 양수여야 합니다.')
    return {'previewKey':card_preview.describe(current_repository_path,current_asset_path,current_sprite_records[current_asset_path]['sha256'],current_animation_record),'imageSha256':current_sprite_records[current_asset_path]['sha256'],'image':base64.b64encode(current_image_bytes).decode(),'path':current_asset_path,'metadataSha256':current_metadata_matches[0]['sha256'] if len(current_metadata_matches)==1 else None,'animation':current_animation_record,'runtimeDimensions':current_runtime_dimensions}


def baseline_coordinate_update(payload, loaded):
    """원본 셀 배치가 같으면 PNG 재생성 없이 좌표만 갱신한다."""
    from copy import deepcopy
    coordinates = deepcopy(loaded['animation'])
    frames = coordinates.get('frames')
    if (not frames or set(payload) != {'image','frames','columns','sourceFrames',PLAYBACK_FPS_FIELD}
            or type(payload['columns']) is not int or payload['columns'] != loaded['layout']['columns']
            or type(payload[PLAYBACK_FPS_FIELD]) is not int or payload[PLAYBACK_FPS_FIELD] not in SPRITE_GIF_ALLOWED_FPS
            or not isinstance(payload['frames'], list) or len(payload['frames']) != len(frames)):
        return None
    keys = ('x','y','width','height')
    if payload['sourceFrames'] != [[frame['rect'][k] for k in keys] for frame in frames]:
        return None
    for frame, row in zip(frames, payload['frames']):
        if (not isinstance(row, dict) or set(row) != {*keys,'anchorX','anchorY'}
                or any(type(row[k]) is not int or row[k] != frame['rect'][k] for k in keys)):
            return None
        if any(type(row[k]) not in (int,float) or not abs(row[k]) <= SPRITE_SHEET_PIXEL_LIMIT
               for k in ('anchorX','anchorY')):
            raise ValueError('앵커 좌표가 허용 범위를 벗어났습니다.')
        frame['anchor'] = {'x':row['anchorX'], 'y':row['anchorY']}
        frame['source'] = row.copy()
    coordinates[PLAYBACK_FPS_FIELD] = payload[PLAYBACK_FPS_FIELD]
    coordinates['sourceSha256'] = coordinates['sha256']
    return coordinates


def update_baseline_sprite_sheet(current_request_record):
    """베이스라인 이미지와 원장을 함께 갱신한다."""
    if set(current_request_record)-{'gameBodyHeight','bodyReference'}!={'path','source','metadataSha256','payload','confirm'} or current_request_record['confirm'] is not True:
        raise ValueError('베이스라인 대상·해시·편집 입력·확인이 필요합니다.')
    if current_request_record.get('payload', {}).get('optimize') is not None:
        raise ValueError('베이스라인은 프레임 크기를 변경할 수 없습니다. 최적화 후보만 내보내세요.')
    with timed_lock(BASELINE_LOCK_LABEL, SPRITE_SHEET_UPDATE_LOCK):
        current_loaded_record=execute_sprite_asset_command(SHEET_IMAGE_COMMAND,{'path':current_request_record['path'],'source':BASELINE_SOURCE})
        if current_loaded_record['metadataSha256']!=current_request_record['metadataSha256'] or current_loaded_record['image']!=current_request_record['payload']['image']:
            raise ValueError('베이스라인 원본이 변경되었습니다. 다시 불러오세요.')
        current_image_path=SPRITE_BASELINE_ROOT/current_request_record['path']
        current_metadata_record=registered_baseline_sheets()[current_request_record['path']][1]
        current_previous_frames=(current_loaded_record['animation'] or {}).get('frames')
        current_frame_count=len(current_previous_frames) if current_previous_frames else current_metadata_record['layout'].get('frame_count',current_metadata_record['layout']['columns']*current_metadata_record['layout']['rows'])
        if len(current_request_record['payload']['frames'])!=current_frame_count:
            raise ValueError('기존 베이스라인 프레임 수를 유지해야 합니다.')

        coordinates = baseline_coordinate_update(current_request_record['payload'], current_loaded_record)
        if coordinates is not None:
            if 'gameBodyHeight' in current_request_record:
                current_metadata_record['gameBodyHeight'] = current_request_record['gameBodyHeight']
            if isinstance(current_metadata_record.get('animation'), dict):
                current_metadata_record['animation'][PLAYBACK_FPS_FIELD] = coordinates[PLAYBACK_FPS_FIELD]
            update_body_reference(current_metadata_record, current_request_record, coordinates['frames'],
                                  current_previous_frames, coordinates['frames'])
            identifier = datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y-%m-%d_%H-%M-%S')+'-'+uuid4().hex[:8]
            backup = SPRITE_SHEET_JOB_ROOT / identifier[:19] / identifier / BEFORE_SAVE_DIRECTORY
            backup.mkdir(parents=True)
            write_record_atomically(backup/'coordinates.json', current_loaded_record['animation'])
            saved_path = save_main_baseline(SPRITE_BASELINE_ROOT, current_request_record['path'], current_metadata_record,
                          coordinates, current_request_record['metadataSha256'])
            return {'id':identifier, 'path':saved_path,
                    'metadata':snapshot_path(SPRITE_BASELINE_ROOT,baseline_owner(current_request_record['path'])).name}

        current_export_record=execute_sprite_sheet_export(current_request_record['payload'])
        if 'gameBodyHeight' in current_request_record:
            current_metadata_record['gameBodyHeight']=current_request_record['gameBodyHeight']
        current_coordinate_record=current_export_record['coordinates']
        current_coordinate_record['image']=current_image_path.name
        if isinstance(current_metadata_record.get('animation'), dict):
            current_metadata_record['animation'][PLAYBACK_FPS_FIELD]=current_coordinate_record[PLAYBACK_FPS_FIELD]
        if current_previous_frames:
            for current_old_frame,current_new_frame in zip(current_previous_frames,current_coordinate_record['frames']):
                current_new_frame['frameId']=current_old_frame['frameId']
        current_column_count=current_request_record['payload']['columns']
        current_frame_records=current_coordinate_record['frames']
        update_body_reference(current_metadata_record, current_request_record, current_frame_records,
                              current_previous_frames or [], current_frame_records)
        current_metadata_record.update(image=current_image_path.name,sha256=current_coordinate_record['sha256'],**current_coordinate_record['sheet'])
        current_layout_record=current_metadata_record['layout']
        for current_field_name in ('frame_width','frame_height','row_heights'):
            current_layout_record.pop(current_field_name,None)
        current_layout_record.update(columns=current_column_count,rows=(current_frame_count+current_column_count-1)//current_column_count,frame_count=current_frame_count,row_heights=[max(current_frame['rect']['height'] for current_frame in current_frame_records[current_row_start:current_row_start+current_column_count]) for current_row_start in range(0,current_frame_count,current_column_count)])
        if len({current_frame['rect']['width'] for current_frame in current_frame_records})==1:
            current_layout_record['frame_width']=current_frame_records[0]['rect']['width']
        current_pending_files={current_image_path:base64.b64decode(current_export_record['image'])}
        current_previous_files={current_file_path:current_file_path.read_bytes() if current_file_path.exists() else None for current_file_path in current_pending_files}
        current_backup_root=SPRITE_SHEET_JOB_ROOT/current_export_record['id'][:19]/current_export_record['id']/BEFORE_SAVE_DIRECTORY
        current_backup_root.mkdir()
        for current_file_index,(current_file_path,current_file_bytes) in enumerate(current_previous_files.items()):
            if current_file_bytes is not None:(current_backup_root/str(current_file_index)).write_bytes(current_file_bytes)
        write_record_atomically(current_backup_root/BACKUP_PATHS_FILENAME,[str(current_file_path) for current_file_path in current_previous_files if not isinstance(current_file_path, RegistrationEdit)])
        try:
            for current_file_path,current_file_bytes in current_pending_files.items():current_file_path.write_bytes(current_file_bytes)
            saved_path = save_main_baseline(SPRITE_BASELINE_ROOT,current_request_record['path'],current_metadata_record,current_coordinate_record,current_request_record['metadataSha256'])
        except Exception:
            for current_file_path,current_file_bytes in current_previous_files.items():
                if current_file_bytes is None:current_file_path.unlink(missing_ok=True)
                else:current_file_path.write_bytes(current_file_bytes)
            raise
        card_preview.describe(SPRITE_BASELINE_ROOT, saved_path, current_coordinate_record['sha256'], current_coordinate_record, warm=True)
        return {'id':current_export_record['id'],'path':saved_path,'metadata':snapshot_path(SPRITE_BASELINE_ROOT,baseline_owner(saved_path)).name}


def update_front_distance(source, request, optimization):
    """전면 거리는 시트 원본 픽셀 단위이며 키가 없으면 자동 계산한다."""
    if 'frontDistance' in request:
        value = request['frontDistance']
        if value is None:
            source.pop('frontDistance', None)
        elif type(value) in (int, float) and 0 <= value <= 3840:
            source['frontDistance'] = value
        else:
            raise ValueError('전면 거리는 0~3840px 범위로 입력하세요.')
    if optimization and 'frontDistance' in source:
        source['frontDistance'] *= optimization['scaleX']


def compact_ready_loop(animation, removed_ids):
    """단일 6fps 준비 루프에서 검토한 프레임 ID만 제외하고 누적 시간을 반올림한다."""
    clips = animation['clips']
    if (animation.get(PLAYBACK_FPS_FIELD) != 6 or 'sheets' in animation or animation.get('markers')
            or len(clips) != 1 or clips[0]['action'] != READY_ACTION or not clips[0]['loop']
            or clips[0].get('nextClipId')):
        raise ValueError('마커가 없는 단일 6fps 전투 준비 루프만 압축할 수 있습니다.')
    clip = clips[0]
    ids = [frame['frameId'] for frame in animation['frames']]
    if (ids != [frame['frameId'] for frame in clip['frames']] or len(set(ids)) != len(ids)
            or not removed_ids or not set(removed_ids) < set(ids)):
        raise ValueError('삭제할 준비 프레임 ID 또는 재생 순서를 확인하세요.')
    animation['frames'] = [frame for frame in animation['frames'] if frame['frameId'] not in removed_ids]
    clip['frames'] = [frame for frame in clip['frames'] if frame['frameId'] not in removed_ids]
    for i, frame in enumerate(clip['frames']):
        frame['durationMs'] = round((i + 1) * 1000 / 6) - round(i * 1000 / 6)


def validate_animation_lock_pair(consumer_lock_entries, metadata_source_path):
    """논리 경로가 원본 경로와 달라도 시트와 좌표맵은 같은 쌍이어야 한다."""
    image_source_path = metadata_source_path.removesuffix('.animation.json') + '.png'
    selected_pair_entries = [entry for entry in consumer_lock_entries
                             if entry['source_path'] in (image_source_path, metadata_source_path)]
    logical_path_lookup = {entry['source_path']: entry.get('path') for entry in selected_pair_entries}
    logical_metadata_path = logical_path_lookup.get(metadata_source_path)
    if (len(selected_pair_entries) != 2 or not isinstance(logical_metadata_path, str)
            or not logical_metadata_path.endswith('.animation.json')
            or logical_path_lookup.get(image_source_path) != logical_metadata_path.removesuffix('.animation.json') + '.png'
            or sum(entry.get('path') in logical_path_lookup.values() for entry in consumer_lock_entries) != 2):
        raise ValueError('시트와 좌표맵의 소비자 잠금 경로가 일치하지 않습니다.')


def update_registered_sprite_sheet(current_request_record, *, remove_ready_ids=None):
    """등록 시트와 기존 애니메이션 좌표를 보존 계약에 따라 함께 갱신한다."""
    if isinstance(current_request_record,dict) and 'gameBodyHeight' in current_request_record:
        height = current_request_record['gameBodyHeight']
        if type(height) not in (int,float) or not math.isfinite(height) or height <= 0:
            raise ValueError('게임 출력 신체 높이는 양의 유한 숫자여야 합니다.')
    if isinstance(current_request_record,dict) and current_request_record.get('source')==BASELINE_SOURCE:
        return update_baseline_sprite_sheet(current_request_record)
    import json
    import threading
    import yaml
    from workflow.common.strict_yaml import UniqueConfigLoader
    from workflow.common.map_tile_assets import load_registered_tiles, UniqueAssetYamlLoader
    if not isinstance(current_request_record,dict) or set(current_request_record)-{'faceEnemyLeft','gameBodyHeight','fieldShadow','battleShadow','frontDistance','sourceSha256','markers','expectedOptimizedSha256'} not in ({'path','metadataSha256','payload','confirm'},{'path','metadataSha256','payload','confirm','bodyReference'}) or current_request_record['confirm'] is not True:
        raise ValueError('대상·좌표맵 해시·편집 입력·확인이 필요합니다.')
    with timed_lock("sprite", hold_sprite_asset_update_lock()) as current_asset_root, timed_lock("registration", registration_edit(current_asset_root)):
        current_asset_root,current_asset_records=load_registered_tiles(current_asset_root)
        current_asset_path=current_request_record['path']
        current_verified_image=execute_sprite_asset_command(SHEET_IMAGE_COMMAND,{'path':current_asset_path})
        if 'gameBodyHeight' in current_request_record and 'profileHeightPercent' in current_verified_image['runtimeDimensions']:
            raise ValueError('인물의 게임 출력 높이는 캐릭터 원장의 키 비율에서 변경하세요.')
        if 'frontDistance' in current_request_record and not current_request_record.get('sourceSha256'):
            raise ValueError('전면 기준선을 저장할 시트 출처를 확인하세요.')
        if 'fieldShadow' in current_request_record or 'battleShadow' in current_request_record or 'sourceSha256' in current_request_record:
            dimensions=current_verified_image['runtimeDimensions']
            if not dimensions.get('sourceSha256') or current_request_record.get('sourceSha256')!=dimensions['sourceSha256']:
                raise ValueError('몬스터 출처가 변경되었거나 그림자가 없는 시트입니다. 다시 불러오세요.')
            if 'fieldShadow' in current_request_record:
                if 'fieldShadow' not in dimensions and not (
                        current_asset_path.startswith('assets/sprites/monsters/registered/')
                        and Path(current_asset_path).parent.name.startswith(('idle-v', 'idle-battle-v', 'walk-v'))
                        and 'bodyReference' in current_request_record and ('gameBodyHeight' in current_request_record or 'profileHeightPercent' in dimensions)):
                    raise ValueError('야외필드 그림자가 없는 시트입니다.')
                validate_field_shadow(current_request_record['fieldShadow'])
            if 'battleShadow' in current_request_record:
                if 'battleShadow' not in dimensions:raise ValueError('전투 그림자를 저장할 몬스터 시트가 아닙니다.')
                validate_battle_sprite_shadow(current_request_record['battleShadow'])
        if current_verified_image['image']!=current_request_record['payload']['image']:raise ValueError('원본이 변경되었거나 선택한 에셋과 편집 이미지가 다릅니다. 다시 불러오세요.')
        current_metadata_paths=registered_sprite_metadata_paths(current_asset_path,sprite_metadata_by_directory(current_asset_records))
        if len(current_metadata_paths)!=1:raise ValueError('선택한 시트에 연결된 애니메이션 좌표맵이 정확히 하나여야 합니다.')
        current_metadata_path=current_asset_root/current_metadata_paths[0]
        if not current_metadata_path.resolve().is_relative_to(current_asset_root):raise ValueError('좌표맵 경로 이탈')
        current_metadata_bytes=read_asset_bytes(current_metadata_path)
        if sha256(current_metadata_bytes).hexdigest()!=current_request_record['metadataSha256'] or current_request_record['metadataSha256']!=current_asset_records[current_metadata_paths[0]]['sha256']:raise ValueError('좌표맵이 변경되었습니다. 다시 확인하세요.')
        current_metadata_record=json.loads(current_metadata_bytes)
        if 'markers' in current_request_record:
            if not isinstance(current_request_record['markers'],list):
                raise ValueError('프레임 마커는 목록이어야 합니다.')
            current_selected_ids={clip['clipId'] for clip in (current_verified_image['animation'] or {}).get('clips', [])}
            if any(not isinstance(marker,dict) or marker.get('clipId') not in current_selected_ids for marker in current_request_record['markers']):
                raise ValueError('선택한 시트의 클립에만 마커를 지정할 수 있습니다.')
            other_markers=[marker for marker in current_metadata_record.get('markers',[]) if marker['clipId'] not in current_selected_ids]
            current_metadata_record['markers']=other_markers+current_request_record['markers']
            validate_sprite_frame_markers(current_metadata_record['markers'], current_metadata_record)
        if remove_ready_ids is not None:
            if (not current_asset_path.startswith('assets/sprites/monsters/registered/')
                    or 'markers' in current_request_record or 'sourceSha256' not in current_request_record):
                raise ValueError('출처를 검증한 등록 몬스터 시트만 압축할 수 있습니다.')
            compact_ready_loop(current_metadata_record, remove_ready_ids)
            current_request_record = {**current_request_record, 'payload': {
                'image': current_verified_image['image'], 'columns': current_request_record['payload']['columns'],
                PLAYBACK_FPS_FIELD: 6, 'frames': [dict(**f['rect'], anchorX=f['anchor']['x'], anchorY=f['anchor']['y'])
                                     for f in current_metadata_record['frames']]}}
        current_target_frames=select_sprite_texture_frames(current_metadata_record,Path(current_asset_path).name)
        current_previous_frames=json.loads(json.dumps(current_target_frames))
        if len(current_target_frames)!=len(current_request_record['payload']['frames']):raise ValueError('기존 프레임 수를 유지해야 합니다.')
        optimization_requested=current_request_record['payload'].get('optimize') is not None
        if optimization_requested and len(current_metadata_record.get('sheets', [])) > 1:
            raise ValueError('여러 시트가 신체 높이를 공유하는 에셋은 최적화 교체를 지원하지 않습니다.')
        current_ledger_source=read_actor_source(current_metadata_path)
        current_source_candidates=[] if current_ledger_source else sprite_source_paths(current_metadata_path)
        if optimization_requested and (current_ledger_source or current_source_candidates) and 'sourceSha256' not in current_request_record:
            raise ValueError('최적화 교체에는 출처 해시가 필요합니다. 다시 불러오세요.')
        mirror_ready = current_request_record.get('faceEnemyLeft', False)
        if type(mirror_ready) is not bool:
            raise ValueError('적 방향 보정은 불리언이어야 합니다.')
        if mirror_ready:
            clips = current_metadata_record['clips']
            if (not current_asset_path.startswith('assets/sprites/monsters/registered/')
                    or not current_ledger_source or len(clips) != 1 or clips[0]['action'] != READY_ACTION
                    or clips[0]['direction'] != DOWN_RIGHT_DIRECTION or clips[0]['clipId'] != sprite_clip_id(READY_ACTION, DOWN_RIGHT_DIRECTION)
                    or current_metadata_record.get('markers') or clips[0].get('nextClipId')):
                raise ValueError('오른쪽을 향한 단일 적 준비 시트만 보정할 수 있습니다.')
            clips[0].update(direction=DOWN_LEFT_DIRECTION, clipId=sprite_clip_id(READY_ACTION, DOWN_LEFT_DIRECTION))
        current_export_record=execute_sprite_sheet_export(current_request_record['payload'], mirror_frames=mirror_ready)
        optimization=current_export_record['coordinates'].get('optimization')
        if optimization and current_request_record.get('expectedOptimizedSha256') != current_export_record['coordinates']['sha256']:
            raise ValueError('검토한 최적화 결과와 일치하지 않습니다. 후보를 다시 만드세요.')
        if optimization and 'referenceBodyHeight' in current_metadata_record:
            current_metadata_record['referenceBodyHeight'] *= optimization['scaleY']
        if 'sheets' in current_metadata_record:
            for current_sheet_record in current_metadata_record['sheets']:
                if current_sheet_record['image']==Path(current_asset_path).name:
                    current_sheet_record.update(current_export_record['coordinates']['sheet'])
                    current_sheet_record['sha256']=current_export_record['coordinates']['sha256']
        else:
            current_metadata_record['sheet']=current_export_record['coordinates']['sheet']
        for current_original_frame,current_new_frame in zip(current_target_frames,current_export_record['coordinates']['frames']):
            current_original_frame['rect']=current_new_frame['rect'];current_original_frame['anchor']=current_new_frame['anchor']
        if 'gameBodyHeight' in current_request_record and ('gameBodyHeight' in current_metadata_record or not (current_ledger_source or current_source_candidates)):
            current_metadata_record['gameBodyHeight']=current_request_record['gameBodyHeight']
        # 확정 버전은 고정하고 원장의 불변 키만 작업별로 분리한다.
        if current_metadata_record.get('version') not in ('main', 'v1'):
            raise ValueError('등록 시트 버전 오류')
        if current_ledger_source:
            current_metadata_record['historyId'] = current_export_record['id']
        current_pending_files={current_asset_root/current_asset_path:base64.b64decode(current_export_record['image']),current_metadata_path:((json.dumps(current_metadata_record,ensure_ascii=False,indent=2)+'\n').encode() if 'effects' in current_metadata_path.parts else encode_animation_record(current_metadata_record))}
        if len(current_source_candidates)>1:raise ValueError('source.yaml과 source.json이 중복되었습니다.')
        if 'bodyReference' in current_request_record and not (current_ledger_source or current_source_candidates):raise ValueError('머리 기준을 저장할 등록 출처 메타데이터가 없습니다.')
        current_delivery_source=None
        for current_source_path in ([None] if current_ledger_source else current_source_candidates):
            if current_ledger_source:
                current_source_document,current_source_hash,_=current_ledger_source
                current_source_document['sheetHistoryId'] = current_export_record['id']
                current_delivery_source={'sourceMetadata':current_source_document,'beforeSource':current_source_hash}
                if mirror_ready:
                    current_delivery_source['faceEnemyLeft'] = True
                    current_source_document['mirroredFrames'] = True
            else:
                current_source_relative=current_source_path.relative_to(current_asset_root).as_posix()
                if current_source_relative not in current_asset_records:raise ValueError('출처 메타데이터가 등록부에 없습니다.')
                if not current_source_path.resolve().is_relative_to(current_asset_root):raise ValueError('출처 파일 경로 이탈')
                current_source_bytes=current_source_path.read_bytes()
                if sha256(current_source_bytes).hexdigest()!=current_asset_records[current_source_relative]['sha256']:raise ValueError('출처 메타데이터 해시 불일치')
                current_source_document=yaml.load(current_source_bytes,Loader=UniqueAssetYamlLoader) if current_source_path.suffix=='.yaml' else json.loads(current_source_bytes)
                current_source_hash=sha256(current_source_bytes).hexdigest()
            current_source_changed=False
            if 'frontDistance' in current_request_record or (optimization and 'frontDistance' in current_source_document):
                update_front_distance(current_source_document, current_request_record, optimization)
                current_source_changed=True
            if 'fieldShadow' in current_request_record:
                if current_source_hash!=current_request_record['sourceSha256']:
                    raise ValueError('몬스터 출처가 변경되었습니다. 다시 불러오세요.')
                current_source_document['fieldShadow']=current_request_record['fieldShadow']
                current_source_changed=True
            if 'battleShadow' in current_request_record:
                if current_source_hash!=current_request_record['sourceSha256']:
                    raise ValueError('몬스터 출처가 변경되었습니다. 다시 불러오세요.')
                current_source_document['battleShadow']=current_request_record['battleShadow']
                current_source_changed=True
            if 'gameBodyHeight' in current_request_record:
                current_source_document['gameBodyHeight']=current_request_record['gameBodyHeight']
                current_source_changed=True
            if optimization and 'referenceBodyHeight' in current_source_document:
                current_source_document['referenceBodyHeight'] *= optimization['scaleY']
                current_source_changed=True
            if update_body_reference(current_source_document, current_request_record, current_target_frames,
                                     current_previous_frames, current_export_record['coordinates']['frames'], optimization):
                current_source_changed=True
                if current_asset_path.startswith('assets/sprites/monsters/registered/') and Path(current_asset_path).parent.name.startswith(('idle-v', 'idle-battle-v', 'walk-v')) and 'referenceBodyHeight' not in current_source_document:
                    reference = current_source_document['bodyReference']
                    frame = next(item for item in current_target_frames if item['frameId'] == reference['frameId'])
                    current_source_document['referenceBodyHeight'] = frame['anchor']['y'] - reference['headY']
                if current_asset_path.startswith('assets/characters/') and 'referenceBodyHeight' in current_source_document:
                    reference=current_source_document['bodyReference']
                    reference_frame=next(frame for frame in current_target_frames if frame['frameId']==reference['frameId'])
                    current_source_document['referenceBodyHeight']=reference_frame['anchor']['y']-reference['headY']
                    if 'referenceBodyHeight' in current_metadata_record:
                        current_metadata_record['referenceBodyHeight']=current_source_document['referenceBodyHeight']
                        current_pending_files[current_metadata_path]=((json.dumps(current_metadata_record,ensure_ascii=False,indent=2)+'\n').encode() if 'effects' in current_metadata_path.parts else encode_animation_record(current_metadata_record))
            if current_source_document.get('image')==Path(current_asset_path).name:
                for current_dimension_name in ('width','height'):
                    if current_dimension_name in current_source_document:current_source_document[current_dimension_name]=current_export_record['coordinates']['sheet'][current_dimension_name]
                if 'sha256' in current_source_document:current_source_document['sha256']=current_export_record['coordinates']['sha256']
                current_source_changed=True
            for current_source_sheet in current_source_document.get('sheets',[]):
                if current_source_sheet.get('image')==Path(current_asset_path).name:
                    current_source_sheet['sha256']=current_export_record['coordinates']['sha256']
                    current_source_changed=True
            if current_source_changed and not current_ledger_source:
                current_pending_files[current_source_path]=(yaml.safe_dump(current_source_document,allow_unicode=True,sort_keys=False) if current_source_path.suffix=='.yaml' else json.dumps(current_source_document,ensure_ascii=False,indent=2)+'\n').encode()
        current_registry_path=RegistrationEdit.open(current_asset_root)
        current_registry_document=yaml.load(current_registry_path.read_text(),Loader=UniqueAssetYamlLoader)
        current_lock_path=current_asset_root.parent/'slime-frontend/sprite-assets.lock.yaml'
        current_lock_document=yaml.load(current_lock_path.read_text(),Loader=UniqueAssetYamlLoader)
        for current_file_path,current_file_bytes in current_pending_files.items():
            current_relative_path=current_file_path.relative_to(current_asset_root).as_posix()
            current_new_hash=sha256(current_file_bytes).hexdigest()
            current_matching_registry=[current_entry for current_entry in current_registry_document['assets'] if current_entry['path']==current_relative_path]
            current_matching_locks=[current_entry for current_entry in current_lock_document['files'] if current_entry['source_path']==current_relative_path]
            if len(current_matching_registry)!=1 or len(current_matching_locks)>1:
                raise ValueError('변경할 에셋의 등록부와 소비자 잠금 항목이 각각 하나여야 합니다.')
            current_registry_entry=current_matching_registry[0]
            if not current_matching_locks:
                # 캐릭터 시트를 등록했으나 소비자 잠금이 빠진 경우 원본 경로를
                # 배포 경로로 사용한다. 다른 항목과의 충돌은 자동으로 해결하지 않는다.
                if not current_relative_path.startswith('assets/characters/') or '/animations/' not in current_relative_path:
                    raise ValueError('변경할 에셋의 등록부와 소비자 잠금 항목이 각각 하나여야 합니다.')
                if any(entry.get('path')==current_relative_path for entry in current_lock_document['files']):
                    raise ValueError('누락된 소비자 잠금의 배포 경로가 다른 에셋과 충돌합니다.')
                current_lock_entry={'path':current_relative_path,'source_path':current_relative_path,'sha256':current_registry_entry['sha256']}
                current_lock_document['files'].append(current_lock_entry)
            else:
                current_lock_entry=current_matching_locks[0]
            if current_registry_entry['sha256']!=current_asset_records[current_relative_path]['sha256'] or current_lock_entry['sha256']!=current_asset_records[current_relative_path]['sha256']:
                raise ValueError('소비자 잠금 해시가 등록부와 다릅니다.')
            current_registry_entry['sha256']=current_new_hash
            current_registry_entry['version'] = current_metadata_record['version']
            if current_ledger_source:
                current_registry_entry['source']['sheetHistoryId'] = current_export_record['id']
            elif current_relative_path.startswith('assets/sprites/effects/') and current_file_path == current_metadata_path:
                preserve_effect_edit_history(current_registry_entry, current_asset_records, current_metadata_bytes, current_export_record['id'])
            if 'width' in current_registry_entry:current_registry_entry['width']=current_export_record['coordinates']['sheet']['width']
            if 'height' in current_registry_entry:current_registry_entry['height']=current_export_record['coordinates']['sheet']['height']
            current_lock_entry['sha256']=current_new_hash
        if (current_asset_root/'ledger/manifest.yaml').is_file():
            validate_animation_lock_pair(current_lock_document['files'], current_metadata_paths[0])
        current_pending_files[current_registry_path]=yaml.safe_dump(current_registry_document,allow_unicode=True,sort_keys=False).encode()
        current_pending_files[current_lock_path]=yaml.safe_dump(current_lock_document,allow_unicode=True,sort_keys=False).encode()
        current_previous_files={current_file_path:read_asset_bytes(current_file_path) for current_file_path in current_pending_files}
        current_backup_root=SPRITE_SHEET_JOB_ROOT/current_export_record['id'][:19]/current_export_record['id']/BEFORE_SAVE_DIRECTORY
        current_backup_root.mkdir()
        for current_file_index,(current_file_path,current_file_bytes) in enumerate(physical_files(current_previous_files).items()):(current_backup_root/str(current_file_index)).write_bytes(current_file_bytes)
        write_record_atomically(current_backup_root/BACKUP_PATHS_FILENAME,[str(current_file_path) for current_file_path in current_previous_files if not isinstance(current_file_path, RegistrationEdit)])
        write_sprite_asset_transaction(current_pending_files,current_previous_files,current_transaction_marker=current_asset_root/'.local/content-ledger/sprite-update-pending.json',current_backup_root=current_backup_root,current_delivery_source=current_delivery_source)
        card_preview.describe(current_asset_root, current_asset_path, sha256(current_pending_files[current_asset_root/current_asset_path]).hexdigest(), current_metadata_record, warm=True)
        return {'id':current_export_record['id'],'path':current_asset_path,'metadata':current_metadata_paths[0],
                'metadataSha256':sha256(current_pending_files[current_metadata_path]).hexdigest()}


import threading
SPRITE_SHEET_UPDATE_LOCK = threading.RLock()


def check_sprite_transaction_presence(current_path_value):
    """실제 부재만 False로 처리하고 접근 오류는 전달한다."""
    try:
        current_path_value.lstat()
    except FileNotFoundError:
        return False
    return True


def preserve_effect_edit_history(metadata_registration_entry, registered_asset_records, previous_metadata_bytes, current_history_identifier):
    """이펙트는 시트 버전 테이블이 없으므로 이전 본문과 등록 쌍을 평탄하게 보존한다."""
    previous_metadata_path = metadata_registration_entry['path']
    previous_image_path = previous_metadata_path.removesuffix('.animation.json') + '.png'
    previous_metadata_entry = registered_asset_records[previous_metadata_path].copy()
    previous_metadata_entry['source'] = previous_metadata_entry['source'].copy()
    previous_metadata_entry['source'].pop('editHistory', None)
    metadata_registration_entry['source'].setdefault('editHistory', []).append({
        'historyId': current_history_identifier,
        'animationData': json.loads(previous_metadata_bytes),
        'previousRegistrations': [registered_asset_records[previous_image_path], previous_metadata_entry],
    })


def sprite_registration_delivery(pending, previous, source):
    import yaml
    for edit in pending:
        if isinstance(edit, RegistrationEdit):
            metadata, = [path.relative_to(edit.root).as_posix() for path in physical_files(pending)
                         if path.name.endswith('.animation.json')]
            paths = {metadata, metadata.removesuffix('.animation.json') + '.png'}
            def select(raw):
                return [entry for entry in yaml.load(raw, Loader=yaml.CSafeLoader)['assets'] if entry['path'] in paths]
            previous_registration_pair = select(previous[edit])
            current_delivery_record = {**(source or {}), 'previousRegistrations': previous_registration_pair,
                                       'registrations': select(pending[edit])}
            if ((current_delivery_record.get('sourceMetadata') or {}).get('sheetHistoryId')
                    and previous_registration_pair):
                current_delivery_record['sourceMetadata']['previousRegistrations'] = previous_registration_pair
            return current_delivery_record
    return source


def publish_sprite_delivery(current_transaction_marker, current_pending_files, current_previous_files, current_delivery_source):
    """DB 워커가 중단된 동안에도 성공한 저장의 이전 버전과 전달 기록을 보존한다."""
    current_asset_root = current_transaction_marker.parents[2]
    if not (current_asset_root/'ledger/manifest.yaml').is_file():
        return
    current_metadata_paths = [current_file_path for current_file_path in current_pending_files
        if current_file_path.name.endswith('.animation.json') and current_file_path.is_relative_to(current_asset_root)
        and current_file_path.relative_to(current_asset_root).as_posix().startswith(('assets/characters/', 'assets/sprites/monsters/registered/', 'assets/sprites/monsters/standing-v1/', 'assets/sprites/effects/'))]
    if not current_metadata_paths:
        return
    current_metadata_path, = current_metadata_paths
    current_version_root = current_asset_root/'assets/versions'
    if current_version_root.resolve()!=current_version_root:
        raise ValueError('스프라이트 버전 경로 이탈')
    for current_file_path, current_file_bytes in current_previous_files.items():
        if current_file_path.name.endswith('.animation.json'):
            continue
        if current_file_bytes is None or not current_file_path.is_relative_to(current_asset_root/'assets'):
            continue
        current_version_root.mkdir(exist_ok=True)
        current_version_path = current_version_root/(sha256(current_file_bytes).hexdigest()+current_file_path.suffix)
        if current_version_path.is_symlink():
            raise ValueError('스프라이트 버전 링크 거절')
        if not current_version_path.exists():
            with current_version_path.open('xb') as current_version_file:
                current_version_file.write(current_file_bytes)
        if current_version_path.read_bytes()!=current_file_bytes:
            raise ValueError('스프라이트 이전 버전 손상')
    current_previous_bytes = current_previous_files[current_metadata_path]
    write_record_atomically(current_transaction_marker.with_name('sprite-ready.json'), {
        **(current_delivery_source or {}),
        'metadata':current_metadata_path.relative_to(current_asset_root).as_posix(),
        'animationText':current_pending_files[current_metadata_path].decode(),
        'before':sha256(current_previous_bytes).hexdigest() if current_previous_bytes is not None else None,
        'after':sha256(current_pending_files[current_metadata_path]).hexdigest()})


def write_sprite_asset_transaction(current_pending_files,current_previous_files,*,current_transaction_marker=None,current_backup_root=None,current_delivery_source=None):
    """각 파일을 교체하고 실패하면 이미 교체한 모든 파일의 복원을 시도한다."""
    import os
    current_delivery_source = sprite_registration_delivery(current_pending_files,current_previous_files,current_delivery_source)
    current_pending_files, current_previous_files = physical_files(current_pending_files), physical_files(current_previous_files)
    if set(current_pending_files)!=set(current_previous_files):raise ValueError('에셋 갱신 백업 대상 오류')
    current_updated_paths=[]
    if current_transaction_marker is not None:
        if current_backup_root is None or check_sprite_transaction_presence(current_transaction_marker):
            raise ValueError('이전 스프라이트 저장 상태를 확인해야 합니다.')
        current_marker_record={'version':1,'backup_root':str(current_backup_root),'files':[{'path':str(current_file_path),'before_sha256':sha256(current_previous_files[current_file_path]).hexdigest(),'after_sha256':sha256(current_file_bytes).hexdigest(),'backup_index':current_file_index} for current_file_index,(current_file_path,current_file_bytes) in enumerate(current_pending_files.items())]}
        write_record_atomically(current_transaction_marker,current_marker_record)
    def replace_sprite_asset_file(current_file_path,current_file_bytes):
        current_temporary_path=current_file_path.with_name('.'+current_file_path.name+'.sprite-'+uuid4().hex+'.tmp')
        try:
            with current_temporary_path.open('xb') as current_temporary_handle:
                os.fchmod(current_temporary_handle.fileno(),current_file_path.stat().st_mode & 0o7777)
                current_temporary_handle.write(current_file_bytes)
            os.replace(current_temporary_path,current_file_path)
        finally:
            current_temporary_path.unlink(missing_ok=True)
    try:
        for current_file_path,current_file_bytes in current_pending_files.items():
            if current_transaction_marker and current_file_path.name.endswith('.animation.json') and (current_transaction_marker.parents[2]/'ledger/manifest.yaml').exists():
                continue
            replace_sprite_asset_file(current_file_path,current_file_bytes)
            current_updated_paths.append(current_file_path)
        if current_transaction_marker is not None:
            publish_sprite_delivery(current_transaction_marker, current_pending_files, current_previous_files, current_delivery_source)
    except Exception as current_write_error:
        current_rollback_failures=[]
        for current_file_path in reversed(current_updated_paths):
            try:replace_sprite_asset_file(current_file_path,current_previous_files[current_file_path])
            except Exception:current_rollback_failures.append(current_file_path.name)
        if current_rollback_failures:
            raise RuntimeError('스프라이트 저장 실패 후 일부 파일 복원 실패: '+', '.join(current_rollback_failures)) from current_write_error
        if current_transaction_marker is not None:current_transaction_marker.unlink()
        raise
    if current_transaction_marker is not None:current_transaction_marker.unlink()


def write_new_sprite_transaction(current_pending_files, current_transaction_marker, current_backup_root, current_delivery_source=None):
    """신규 파일과 기존 목록을 함께 기록하고 실패 시 이전 상태를 복원한다."""
    import os
    current_previous_files = {}
    for current_file_path in current_pending_files:
        if current_file_path.is_symlink():
            raise ValueError('심볼릭 링크에는 스프라이트를 등록할 수 없습니다.')
        current_previous_files[current_file_path] = current_file_path.read_bytes() if current_file_path.exists() else None
    if check_sprite_transaction_presence(current_transaction_marker):
        raise ValueError('완료되지 않은 스프라이트 저장이 있습니다.')
    current_delivery_source = sprite_registration_delivery(current_pending_files,current_previous_files,current_delivery_source)
    current_pending_files, current_previous_files = physical_files(current_pending_files), physical_files(current_previous_files)
    current_backup_root.mkdir(parents=True, exist_ok=False)
    current_marker_files = []
    for current_file_index, (current_file_path, current_file_bytes) in enumerate(current_pending_files.items()):
        current_previous_bytes = current_previous_files[current_file_path]
        if current_previous_bytes is not None:
            (current_backup_root / str(current_file_index)).write_bytes(current_previous_bytes)
        current_marker_files.append({'path': str(current_file_path), 'before_sha256': sha256(current_previous_bytes).hexdigest() if current_previous_bytes is not None else None, 'after_sha256': sha256(current_file_bytes).hexdigest(), 'backup_index': current_file_index})
    write_record_atomically(current_transaction_marker, {'version': 2, 'backup_root': str(current_backup_root), 'files': current_marker_files})
    current_updated_paths = []
    def replace_new_sprite_file(current_file_path, current_file_bytes):
        current_temp_path = current_file_path.with_name('.' + current_file_path.name + '.sprite-' + uuid4().hex + '.tmp')
        try:
            with current_temp_path.open('xb') as current_temp_handle:
                if current_previous_files[current_file_path] is not None:
                    os.fchmod(current_temp_handle.fileno(), current_file_path.stat().st_mode & 0o7777)
                current_temp_handle.write(current_file_bytes)
            os.replace(current_temp_path, current_file_path)
        finally:
            current_temp_path.unlink(missing_ok=True)
    try:
        for current_file_path, current_file_bytes in current_pending_files.items():
            if current_transaction_marker and current_file_path.name.endswith('.animation.json') and (current_transaction_marker.parents[2]/'ledger/manifest.yaml').exists():
                continue
            replace_new_sprite_file(current_file_path, current_file_bytes)
            current_updated_paths.append(current_file_path)
        if current_transaction_marker is not None:
            publish_sprite_delivery(current_transaction_marker, current_pending_files, current_previous_files, current_delivery_source)
    except Exception as current_write_error:
        current_rollback_failures = []
        for current_file_path in reversed(current_updated_paths):
            try:
                current_previous_bytes = current_previous_files[current_file_path]
                if current_previous_bytes is None:
                    current_file_path.unlink()
                else:
                    replace_new_sprite_file(current_file_path, current_previous_bytes)
            except Exception:
                current_rollback_failures.append(current_file_path.name)
        if current_rollback_failures:
            raise RuntimeError('신규 스프라이트 저장 실패 후 복원 실패: ' + ', '.join(current_rollback_failures)) from current_write_error
        current_transaction_marker.unlink()
        raise
    current_transaction_marker.unlink()


def hold_sprite_asset_update_lock():
    """등록 스프라이트 변경을 같은 에셋 저장소의 프로세스 사이에서 직렬화한다."""
    from contextlib import contextmanager
    import fcntl
    import os
    from workflow.common.map_tile_assets import DEFAULT_ASSET_REPOSITORY
    @contextmanager
    def acquire_sprite_update_lock():
        current_asset_root=Path(os.environ.get('SLIME_ASSETS_ROOT',str(DEFAULT_ASSET_REPOSITORY))).resolve()
        if not current_asset_root.is_dir():raise ValueError('에셋 저장소가 없습니다.')
        current_local_root=current_asset_root/'.local'
        current_ledger_root=current_local_root/'content-ledger'
        with SPRITE_SHEET_UPDATE_LOCK:
            for current_directory_path in (current_local_root,current_ledger_root):
                if current_directory_path.is_symlink():raise ValueError('에셋 잠금 경로가 심볼릭 링크입니다.')
                current_directory_path.mkdir(exist_ok=True)
                if not current_directory_path.is_dir() or current_directory_path.is_symlink():raise ValueError('에셋 잠금 경로 오류')
            current_lock_path=current_ledger_root/'sprite-asset-update.lock'
            current_lock_descriptor=os.open(current_lock_path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
            try:
                import time
                deadline = time.monotonic() + 10
                while True:
                    fcntl.flock(current_lock_descriptor, fcntl.LOCK_EX)
                    if check_sprite_transaction_presence(current_ledger_root/'sprite-update-pending.json'):
                        raise ValueError('완료되지 않은 스프라이트 저장이 있습니다. 원본·등록부·잠금과 백업을 확인하세요.')
                    if not check_sprite_transaction_presence(current_ledger_root/'sprite-ready.json'):
                        break
                    # 워커가 같은 잠금으로 접수하고 발행할 수 있도록 대기 중에는 놓는다.
                    fcntl.flock(current_lock_descriptor, fcntl.LOCK_UN)
                    if time.monotonic() >= deadline:
                        raise ValueError('이전 시트를 DB에 반영 중입니다. 에셋 API 실행과 원장 상태를 확인하세요.')
                    time.sleep(0.2)
                yield current_asset_root
            finally:
                os.close(current_lock_descriptor)
    return acquire_sprite_update_lock()


def preview_monster_sprite(request):
    import re
    import yaml
    from workflow.common.asset_registrations import RegistrationLoader
    actor, action = request.get('monsterPreview'), request.get('action')
    if (set(request) != {'monsterPreview', 'action'} or not isinstance(actor, str)
            or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', actor)
            or action not in MONSTER_SHEET_ACTIONS):
        raise ValueError('몬스터 시트 조회 입력 오류')
    path = f'assets/sprites/monsters/registered/{actor}/{action}-v1/sheet.animation.json'
    with hold_sprite_asset_update_lock() as root, registration_edit(root):
        catalog = yaml.load(RegistrationEdit.open(root).read_text(), Loader=RegistrationLoader)
        entry = next((e for e in catalog['assets'] if e['path'] in (path, path.replace(f'/{action}-v1/sheet.', f'/{action}-main/sheet.'))), None)
        return {'metadataSha256': entry['sha256'] if entry else None}


def preview_companion_sprite_binding(request):
    import re
    if not isinstance(request, dict) or set(request) != {'companionPreview', 'action'}:
        raise ValueError('동료 바인딩 조회 입력 오류')
    actor, action = request['companionPreview'], request['action']
    if not isinstance(actor, str) or not re.fullmatch(COMPANION_ID_PATTERN, actor) or action not in COMPANION_ACTIONS:
        raise ValueError('동료 ID 또는 동작 오류')
    with hold_sprite_asset_update_lock() as asset_root:
        return active_companion_binding(asset_root, actor, action)


def active_companion_binding(asset_root, actor, action):
    import yaml
    from workflow.common.strict_yaml import UniqueConfigLoader
    manifest_path = asset_root/'ledger/manifest.yaml'
    manifest = yaml.load(manifest_path.read_bytes(), Loader=UniqueConfigLoader)
    name = f'actors/companion-{actor}.yaml'
    path = asset_root/'ledger'/name
    if (action == IDLE_ACTION and not path.is_symlink() and not path.exists()
            and name not in manifest['actors']):
        return {'binding': None, 'requiresNewProfile': True}
    if path.is_symlink() or not path.is_file():
        raise ValueError('동료 원장의 프로필을 확인할 수 없습니다.')
    raw = path.read_bytes()
    if manifest.get('actors', {}).get(name) != sha256(raw).hexdigest():
        raise ValueError('동료 원장의 프로필을 확인할 수 없습니다.')
    doc = yaml.load(raw, Loader=UniqueConfigLoader)
    profiles = [row for row in doc['sprite_profiles']['rows'] if row[0] == actor and row[1] == COMPANION_PROFILE]
    if len(profiles) != 1: raise ValueError('동료 프로필이 없습니다.')
    if profiles[0][4] is not False:
        raise ValueError('퇴역한 동료의 동작은 변경할 수 없습니다.')
    context = companion_context(action)
    matches = [row for row in doc['sprite_action_bindings']['rows'] if row[:3] == [actor, context, action]]
    if not doc['sprite_action_bindings']['rows'] and action != IDLE_ACTION:
        raise ValueError('동료 최초 등록은 대기 시트가 필요합니다.')
    if len(matches) > 1: raise ValueError('동료 동작 바인딩을 확인할 수 없습니다.')
    if matches:
        binding = matches[0]
        for sheet in doc['sprite_sheet_versions']['rows']:
            if sheet[:2] == binding[3:5] and len(sheet) > 5 and sheet[5].get('sheetHistoryId'):
                if binding[4] not in (label + '.edit-' + sheet[5]['sheetHistoryId'] for label in ('main', 'v1')):
                    raise ValueError('동료 시트 이력 불일치')
                return {'binding': binding, 'displayVersion': binding[4].split('.edit-')[0]}
    return {'binding': matches[0] if matches else None}


def register_new_companion_sprite(request):
    """동료 프로필의 대기·걷기·공격 시트를 신규 불변 버전으로 등록한다."""
    import re
    required = {'companion', 'action', 'version', 'source', 'payload', 'referenceBodyHeight', 'expectedBinding', 'alignmentReviewed'}
    if not isinstance(request, dict) or (set(request) - {"rightsConfirmed"} - OPTIONS) not in (required, required | {NEW_PROFILE_NAME}):
        raise ValueError('동료 신규 시트 등록 입력 오류')
    if request['alignmentReviewed'] is not True:
        raise ValueError('프레임 앵커와 신체 기준 높이 검수가 필요합니다.')
    check_version(request)
    version = 'v1'
    actor, action, source = (request[key] for key in ('companion', 'action', 'source'))
    if not isinstance(actor, str) or not re.fullmatch(COMPANION_ID_PATTERN, actor):
        raise ValueError('동료 ID 오류')
    if action not in COMPANION_ACTIONS:
        raise ValueError('동료 동작 또는 버전 오류')
    if not isinstance(source, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}', source):
        raise ValueError('출처 식별자를 확인하세요.')
    height = request['referenceBodyHeight']
    if type(height) not in (int, float) or not math.isfinite(height) or height <= 0:
        raise ValueError('신체 기준 높이 오류')
    expected = request['expectedBinding']
    context = companion_context(action)
    creating = NEW_PROFILE_NAME in request
    if creating:
        display = request[NEW_PROFILE_NAME]
        if (action != IDLE_ACTION or expected is not None or not isinstance(display, str)
                or not 1 <= len(display) <= 64 or not display.isprintable() or display.strip() != display):
            raise ValueError('최초 동료 대기 등록에는 유효한 표시 이름이 필요합니다.')
    if expected is not None and (not isinstance(expected, list) or len(expected) != 10 or expected[:3] != [actor, context, action]):
        raise ValueError('검토한 동료 바인딩 오류')
    exported = execute_sprite_sheet_export(request['payload'])
    coords = exported['coordinates']; frames = coords['frames']
    animation = {'animationId': f'character.{actor}.{action}', 'version': version, PLAYBACK_FPS_FIELD: 6,
                 'sheet': coords['sheet'], 'frames': [{k: frame[k] for k in ('frameId', 'rect', 'anchor')} for frame in frames],
                 'clips': [{'clipId': sprite_clip_id(action, DOWN_RIGHT_DIRECTION), 'action': action, 'direction': DOWN_RIGHT_DIRECTION, 'loop': action not in COMPANION_SINGLE_SHOT_ACTIONS, 'nextClipId': None,
                            'frames': [{'frameId': frame['frameId'], 'durationMs': 166 if i % 3 == 1 else 167} for i, frame in enumerate(frames)]}]}
    image_bytes = base64.b64decode(exported['image'])
    prefix = f'assets/characters/{actor}/animations/{action}/{action}-{version}'
    paths = [prefix + '.png', prefix + '.animation.json']
    with hold_sprite_asset_update_lock() as asset_root, registration_edit(asset_root):
        preview = active_companion_binding(asset_root, actor, action)
        if preview['binding'] != expected or preview.get('requiresNewProfile', False) != creating:
            raise ValueError('검토한 동료 동작 바인딩이 변경됐습니다.')
        ids = [f'sprite.{kind}.characters.{actor}.{action}.v1' for kind in ('image', 'animation')]
        job = SPRITE_SHEET_JOB_ROOT/exported['id'][:19]/exported['id']
        source_data = {'source': source, 'referenceBodyHeight': height,
                       'replaceBinding': [actor, context, action], 'expectedBinding': expected}
        if creating:
            source_data[NEW_PROFILE_NAME] = display
        return register_sheet(asset_root, job, request, animation, image_bytes, source_data, paths, paths, ids)


def register_new_monster_sprite(current_request_record):
    """몬스터 시트와 재생 메타데이터를 불변 경로에 함께 등록한다."""
    import re
    current_required_fields = {'monster', 'action', 'version', 'source', 'payload'}
    if not isinstance(current_request_record, dict) or (set(current_request_record) - {'rightsConfirmed', 'direction'} - OPTIONS) != current_required_fields:
        raise ValueError('몬스터·동작·버전·출처·시트 입력이 필요합니다.')
    current_monster_name = current_request_record['monster']
    current_action_name = current_request_record['action']
    check_version(current_request_record)
    current_version_name = 'v1'
    current_source_name = current_request_record['source']
    if not isinstance(current_monster_name, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', current_monster_name):
        raise ValueError('몬스터 ID는 영문 소문자·숫자·하이픈만 허용합니다.')
    if current_action_name not in MONSTER_SHEET_ACTIONS:
        raise ValueError('동작 또는 버전 형식이 올바르지 않습니다.')
    if not isinstance(current_source_name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}', current_source_name):
        raise ValueError('출처는 영문·숫자·점·하이픈·밑줄로 입력하세요.')
    direction = current_request_record.get('direction', DOWN_LEFT_DIRECTION)
    if direction not in (DOWN_LEFT_DIRECTION, DOWN_RIGHT_DIRECTION):
        raise ValueError('몬스터 원본 방향을 확인하세요.')
    current_export_result = execute_sprite_sheet_export(current_request_record['payload'], mirror_frames=direction == DOWN_RIGHT_DIRECTION)
    current_output_frames = current_export_result['coordinates']['frames']
    human_attack = (current_monster_name in ('guard', 'captain', 'pursuer') and current_action_name == MONSTER_ATTACK_ACTION and len(current_output_frames) == 18)
    static_pose = current_monster_name in STATIC_BATTLE_ACTORS and len(current_output_frames) == 1
    human_hurt = (current_monster_name in STATIC_BATTLE_ACTORS
                  and current_action_name == HURT_ACTION and len(current_output_frames) == 6)
    if current_action_name in MONSTER_TIMED_ACTIONS and len(current_output_frames) != 8 and not (human_attack or human_hurt or static_pose):
        raise ValueError('몬스터 공격·피격은 기본 8프레임입니다. 정지 시트 허용 배역의 피격은 6프레임, 병사·경비대장·추격자 공격은 18프레임도 허용합니다.')
    current_asset_directory = f'assets/sprites/monsters/registered/{current_monster_name}/{current_action_name}-{current_version_name}'
    current_logical_directory = f'assets/monsters/registered/{current_monster_name}/{current_action_name}-{current_version_name}'
    current_names = ('sheet.png', 'sheet.animation.json')
    current_asset_paths = [f'{current_asset_directory}/{current_name}' for current_name in current_names]
    current_logical_paths = [f'{current_logical_directory}/{current_name}' for current_name in current_names]
    current_frame_ids = [current_frame['frameId'] for current_frame in current_output_frames]
    current_frame_durations = [166 if i % 3 == 1 else 167 for i in range(len(current_frame_ids))]
    current_animation_record = {'animationId': f'monster.{current_monster_name}.{current_action_name}', 'version': current_version_name, PLAYBACK_FPS_FIELD: 6,
        'sheet': current_export_result['coordinates']['sheet'],
        'frames': [{key: value for key, value in current_frame.items() if key in ('frameId', 'rect', 'anchor')} for current_frame in current_output_frames],
        'clips': [{'clipId': sprite_clip_id(current_action_name, DOWN_LEFT_DIRECTION), 'action': current_action_name, 'direction': DOWN_LEFT_DIRECTION,
            'frames': [{'frameId': current_frame_id, 'durationMs': current_duration} for current_frame_id, current_duration in zip(current_frame_ids, current_frame_durations)],
            'loop': current_action_name in MONSTER_LOOP_ACTIONS, 'nextClipId': None}]}
    current_image_bytes = base64.b64decode(current_export_result['image'])
    with hold_sprite_asset_update_lock() as root, registration_edit(root):
        ids = [f'sprite.monster.{current_monster_name}.{current_action_name}.v1.{suffix}'
               for suffix in ('image', 'animation')]
        job = SPRITE_SHEET_JOB_ROOT / current_export_result['id'][:19] / current_export_result['id']
        source = {'source': current_source_name, 'mirroredFrames': direction == DOWN_RIGHT_DIRECTION}
        return register_sheet(root, job, current_request_record, current_animation_record, current_image_bytes,
                              source, current_asset_paths, current_logical_paths, ids)

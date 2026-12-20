"""명단의 고정 슬롯을 읽어 비교 시트와 인원표를 함께 갱신한다."""
import argparse
import os
import re
from datetime import datetime
from hashlib import sha256
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFont

sheet_output_directory = Path(__file__).resolve().parent
font_source_directory = Path('/usr/share/fonts/opentype/noto')
comparison_sheet_capacity = 5
ground_line_position = 764
garam_height_pixels = 540



def draw_sheet_label(sheet_drawing_context, label_center_position, label_text_value,
                     label_font_size=22, label_ink_color='#203548'):
    label_font_file = font_source_directory / 'NotoSansCJK-Bold.ttc'
    sheet_drawing_context.text(label_center_position, label_text_value, label_ink_color,
                               ImageFont.truetype(str(label_font_file), label_font_size, index=1), anchor='mm')


def prepare_character_panel(character_source_record):
    source_image_path = sheet_output_directory.parent / character_source_record['source']
    if sha256(source_image_path.read_bytes()).hexdigest() != character_source_record['sha256']:
        raise ValueError(source_image_path)
    character_source_image = Image.open(source_image_path).convert('RGB')
    if character_source_record['view'] == 'front':
        character_source_image = character_source_image.crop(
            (0, 0, character_source_image.width // 2, character_source_record.get('panel_bottom', character_source_image.height // 2)))
    elif character_source_record['view'] != 'field':
        raise ValueError(character_source_record['view'])
    # 옅은 배경과 패널 구분선을 빼고 머리 위부터 신발 아래까지 맞춘다.
    character_mask_bounds = character_source_image.convert('L').point(
        lambda pixel_light_level: 255 if pixel_light_level < 155 else 0).getbbox()
    character_visible_panel = character_source_image.crop(character_mask_bounds)
    # 그림 전체를 같은 비율로 확대하되 키 눈금은 추정 정수리에 맞춘다.
    source_crown_position = character_source_record['crown_y']
    source_sole_position = character_source_record['sole_y']
    source_chin_position = character_source_record['chin_y']
    if (source_sole_position != character_mask_bounds[3]
            or not character_mask_bounds[1] <= source_crown_position < source_sole_position
            or (character_source_record['view'] == 'front' and
                not source_crown_position < source_chin_position < source_sole_position)):
        raise ValueError(source_image_path)
    target_pixel_height = round(garam_height_pixels * character_source_record['percent'] / 100
                                * character_visible_panel.height / (source_sole_position - source_crown_position))
    target_pixel_width = round(character_visible_panel.width * target_pixel_height / character_visible_panel.height)
    if target_pixel_width > 298 or not 0 < target_pixel_height <= 640:
        raise ValueError(source_image_path)
    return character_visible_panel.resize((target_pixel_width, target_pixel_height), Image.Resampling.LANCZOS)


def format_character_height(comparison_roster_data, character_height_percent):
    height_in_centimeters = comparison_roster_data['garam_height_cm'] * character_height_percent / 100
    return f'{height_in_centimeters:g}cm'


class UniqueHeightLoader(yaml.SafeLoader):
    def construct_mapping(self, mapping_node_value, deep=False):
        mapping_field_values = super().construct_mapping(mapping_node_value, deep=deep)
        if len(mapping_field_values) != len(mapping_node_value.value):
            raise ValueError('키 원장에 중복 필드가 있습니다.')
        return mapping_field_values


def read_height_mapping(source_file_bytes):
    return yaml.load(source_file_bytes, Loader=UniqueHeightLoader)


def load_field_heights(comparison_roster_data):
    # 카탈로그에 등록된 버전만 읽고 원화 원장에는 환산값을 쓰지 않는다.
    asset_repository_root = Path(os.environ.get('SLIME_ASSETS_ROOT', sheet_output_directory.parents[2] / 'slime-assets'))
    registration_catalog_path = asset_repository_root / 'ledger/catalog/characters.yaml'
    registration_catalog_bytes = registration_catalog_path.read_bytes()
    asset_ledger_manifest = read_height_mapping((asset_repository_root / 'ledger/manifest.yaml').read_bytes())
    if sha256(registration_catalog_bytes).hexdigest() != asset_ledger_manifest['tables']['asset_registrations']['files']['catalog/characters.yaml']:
        raise ValueError('캐릭터 등록부 해시 불일치')
    selected_height_version = comparison_roster_data['field_height_version']
    if not re.fullmatch(r'v[1-9][0-9]*', selected_height_version):
        raise ValueError('필드 신장 버전 오류')
    selected_height_path = f'assets/characters/field-heights-{selected_height_version}.yaml'
    selected_height_records = [
        current_asset_record for current_asset_record in read_height_mapping(registration_catalog_bytes)['registrations']
        if current_asset_record['managementId'] == 'sprite.metadata.characters.field-heights'
        and current_asset_record['version'] == selected_height_version and current_asset_record['path'] == selected_height_path]
    height_asset_bytes = (asset_repository_root / selected_height_path).read_bytes()
    if len(selected_height_records) != 1 or sha256(height_asset_bytes).hexdigest() != selected_height_records[0]['sha256']:
        raise ValueError('필드 신장 등록 또는 해시 불일치')
    height_asset_data = read_height_mapping(height_asset_bytes)
    if (set(height_asset_data) != {'referenceHeightCm', 'referenceHeightPx', 'heightPercent'}
            or height_asset_data['referenceHeightCm'] != 160 or height_asset_data['referenceHeightPx'] != 80):
        raise ValueError('필드 신장 기준 오류')
    field_height_percentages = height_asset_data['heightPercent']
    if not isinstance(field_height_percentages, dict) or 'garam' in field_height_percentages:
        raise ValueError('가람은 기준 인물로 비율 목록에서 제외합니다.')
    for member_record_id, member_height_percent in field_height_percentages.items():
        if (not re.fullmatch('[a-z][a-z0-9-]*', member_record_id)
                or type(member_height_percent) not in (int, float) or not 0 < member_height_percent < float('inf')):
            raise ValueError(f'{member_record_id} 키 비율 오류')
    comparison_roster_data['garam_height_cm'] = height_asset_data['referenceHeightCm']
    comparison_roster_data['field_height_px'] = height_asset_data['referenceHeightPx']
    for member_record_id, member_source_record in comparison_roster_data['people'].items():
        if 'percent' in member_source_record:
            raise ValueError('키 비율은 에셋에서만 관리합니다.')
        member_source_record['percent'] = 100 if member_record_id == 'garam' else field_height_percentages[member_record_id]


def write_height_settings(comparison_roster_data):
    field_reference_pixels = comparison_roster_data['field_height_px']
    settings_table_lines = [
        '<!-- render.py 생성본. 키 변경은 에셋에서 관리한다. -->',
        '',
        '# 가람 대비 키 설정과 원화 재검수',
        '',
        f"가람 {format_character_height(comparison_roster_data, 100)}(100%) 기준으로 라온·도윤·하제·연수·로엔·모라·다미·부상자·저장고 포로의 지정 비율을 적용했다. 오르센과 무겸을 포함한 나머지 인물의 키는 시안이다. "
        '[도윤·하제·연수 재검수](README.md#정면-재검수) · [측정 방법과 한계](README.md) · [시트 목록](index.md)',
        '',
        '| 시트 | 원화 | 키 설정 | 환산 키 | 필드 1배(px) | 비교 시트(px) | 정수리 C | 턱끝 H | 밑창 S | 추정 등신 | 민감도 범위 | 검수 |',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|']
    sheet_member_pairs = [('전체', 'garam')]
    for sheet_number_value, sheet_slot_list in comparison_roster_data['sheets'].items():
        sheet_member_pairs.extend((f'{sheet_number_value:02}', character_record_id)
                                  for character_record_id in sheet_slot_list if character_record_id)
    for sheet_number_text, character_record_id in sheet_member_pairs:
        character_source_record = comparison_roster_data['people'][character_record_id]
        crown_source_position = character_source_record['crown_y']
        chin_source_position = character_source_record['chin_y']
        sole_source_position = character_source_record['sole_y']
        character_height_percent = character_source_record['percent']
        displayed_height_pixels = round(garam_height_pixels * character_height_percent / 100)
        if character_source_record['view'] == 'front':
            body_source_height = sole_source_position - crown_source_position
            head_source_height = chin_source_position - crown_source_position
            # 정수리 ±4px, 턱끝 ±2px를 움직였을 때의 양 끝값을 사용한다.
            minimum_head_count = (body_source_height + 4) / (head_source_height + 6)
            maximum_head_count = (body_source_height - 4) / (head_source_height - 6)
            head_count_text = f'{body_source_height / head_source_height:.1f}'
            sensitivity_range_text = f'{minimum_head_count:.1f}–{maximum_head_count:.1f}'
            review_status_text = '경계'
            if minimum_head_count >= 6.75:
                review_status_text = '상한 초과 추정'
            elif maximum_head_count < 6.25:
                review_status_text = '하한 미달 추정'
            elif minimum_head_count >= 6.25 and maximum_head_count < 6.75:
                review_status_text = '범위 내'
        else:
            head_count_text = sensitivity_range_text = '—'
            review_status_text = '사선 보류'
        settings_table_lines.append(
            f"| {sheet_number_text} | [{character_source_record['name']}](../{character_source_record['source']}) "
            f"| {character_height_percent}% | {format_character_height(comparison_roster_data, character_height_percent)} | {field_reference_pixels * character_height_percent / 100:g} | {displayed_height_pixels} | {crown_source_position} "
            f"| {chin_source_position or '—'} | {sole_source_position} | {head_count_text} "
            f"| {sensitivity_range_text} | {review_status_text} |")
    (sheet_output_directory / 'settings.md').write_text(chr(10).join(settings_table_lines) + chr(10))


def render_height_comparisons(field_output_only=False):
    print(datetime.now(), '/height/load')
    comparison_roster_data = read_height_mapping((sheet_output_directory / 'roster.yaml').read_bytes())
    load_field_heights(comparison_roster_data)
    character_source_records = comparison_roster_data['people']
    if character_source_records.keys() & comparison_roster_data.get('excluded_people', {}).keys():
        raise ValueError('비교 제외 인물이 현재 명단에도 포함됨')
    assigned_character_ids = ['garam']
    for sheet_slot_list in comparison_roster_data['sheets'].values():
        if len(sheet_slot_list) != comparison_sheet_capacity - 1:
            raise ValueError(sheet_slot_list)
        assigned_character_ids.extend(value_in_slot for value_in_slot in sheet_slot_list if value_in_slot is not None)
    if (sorted(assigned_character_ids) != sorted(character_source_records)
            or character_source_records['garam']['percent'] != 100):
        raise ValueError('명단 누락·중복 또는 가람 기준값 확인')
    write_height_settings(comparison_roster_data)
    if field_output_only:
        return
    prepared_character_images = {character_record_id: prepare_character_panel(character_source_record)
                                 for character_record_id, character_source_record in character_source_records.items()}
    sheet_index_lines = [f'# 가람 포함 {len(assigned_character_ids)}명 · 시트당 최대 5명',
                         '', '| 시트 | 인원 | 빈자리 | 왼쪽부터 | SHA-256 |', '|---|---:|---:|---|---|']
    # 별도 비교본은 정규 시트의 인원과 빈자리 집계에 포함하지 않는다.
    comparison_sheet_groups = list(comparison_roster_data['sheets'].items())
    comparison_sheet_groups.append((None, ['doyun', 'haje', 'yeonsu']))
    for sheet_number_value, sheet_slot_list in comparison_sheet_groups:
        print(datetime.now(), '/height/render', sheet_number_value)
        current_sheet_count = 5 - sheet_slot_list.count(None)
        sheet_canvas_image = Image.new('RGB', (1620, 910), 'white')
        sheet_drawing_context = ImageDraw.Draw(sheet_canvas_image)
        sheet_drawing_context.rectangle((0, 0, 1620, 98), '#172e40')
        if sheet_number_value is None:
            draw_sheet_label(sheet_drawing_context, (235, 47), '가람 기준 키 비교', 35, 'white')
            draw_sheet_label(sheet_drawing_context, (980, 47), f"정수리 추정선   ·   가람 {format_character_height(comparison_roster_data, 100)} (100%)", 23, '#cadbe1')
        else:
            sheet_display_label = comparison_roster_data.get('sheet_labels', {}).get(sheet_number_value, '시안')
            draw_sheet_label(sheet_drawing_context, (263, 47), f'{sheet_number_value:02}    가람 기준 키 비교  /  {sheet_display_label}', 32, 'white')
            draw_sheet_label(sheet_drawing_context, (1060, 48), f"정수리 추정선 기준   ·   가람 {format_character_height(comparison_roster_data, 100)} (100%)", 21, '#cadbe1')
            draw_sheet_label(sheet_drawing_context, (1450, 48), f'{current_sheet_count} / 5명    빈자리 {5-current_sheet_count}', 24, '#ffda91')
        for height_tick_percent in range(0, 116, 5):
            tick_line_position = ground_line_position-round(garam_height_pixels*height_tick_percent/100)
            tick_line_color = '#14847c' if height_tick_percent == 100 else '#e4e9eb'
            sheet_drawing_context.line((85,tick_line_position,1590,tick_line_position), tick_line_color, 2)
            if height_tick_percent % 10 == 0:
                draw_sheet_label(sheet_drawing_context,(48,tick_line_position),str(height_tick_percent),19)
        sheet_member_names = []
        for slot_index_value, character_record_id in enumerate(['garam', *sheet_slot_list]):
            slot_center_position = 240 + 300*slot_index_value
            if character_record_id is None:
                sheet_member_names.append('빈자리')
                draw_sheet_label(sheet_drawing_context,(slot_center_position,810),'빈자리')
                continue
            character_source_record = character_source_records[character_record_id]
            character_name_text = character_source_record['name']
            sheet_member_names.append(character_name_text)
            character_panel_image = prepared_character_images[character_record_id]
            panel_origin_point = (slot_center_position-character_panel_image.width//2,
                                  ground_line_position-character_panel_image.height)
            panel_canvas_region = sheet_canvas_image.crop((*panel_origin_point,
                panel_origin_point[0]+character_panel_image.width,ground_line_position))
            sheet_canvas_image.paste(Image.composite(panel_canvas_region, character_panel_image, character_panel_image.convert('L').point(lambda pixel_light_level: 255 if pixel_light_level > 242 else 0)),panel_origin_point)
            crown_line_position = ground_line_position - round(
                garam_height_pixels * character_source_record['percent'] / 100)
            for marker_side_sign in (-1, 1):
                sheet_drawing_context.line((slot_center_position + 66 * marker_side_sign, crown_line_position,
                                            slot_center_position + 97 * marker_side_sign, crown_line_position),
                                           '#12756e', 4)
            draw_sheet_label(sheet_drawing_context,(slot_center_position,806),character_name_text,30)
            posture_note_text = '라이트아머' if not slot_index_value else (
                '사선 대기' if character_source_record['view']=='field' else '정면')
            draw_sheet_label(sheet_drawing_context,(slot_center_position,853),
                             f"{character_source_record['percent']}%  ·  {format_character_height(comparison_roster_data, character_source_record['percent'])}  ·  {posture_note_text}",20,'#12756e')
        sheet_drawing_context.line((85,764,1590,764),'#203548',3)
        if sheet_number_value is None:
            sheet_canvas_image.crop((0, 0, 1320, 910)).save(sheet_output_directory / 'garam-comparison.png')
            continue
        sheet_output_path = sheet_output_directory / f'height-{sheet_number_value:02}.png'
        sheet_canvas_image.save(sheet_output_path)
        sheet_index_lines.append(f'| [{sheet_number_value:02}]({sheet_output_path.name}) | {current_sheet_count} | '
                                 f'{5-current_sheet_count} | {", ".join(sheet_member_names)} | '
                                 f'`{sha256(sheet_output_path.read_bytes()).hexdigest()}` |')
    (sheet_output_directory / 'index.md').write_text('\n'.join(sheet_index_lines)+'\n')


if __name__ == '__main__':
    height_argument_parser = argparse.ArgumentParser()
    height_argument_parser.add_argument('--field-only', action='store_true', help='원화 없이 설정표만 갱신')
    render_height_comparisons(height_argument_parser.parse_args().field_only)

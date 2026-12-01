"""Kimodo 참조 관절 편집과 다중 시점 검수에 쓰는 Python 함수."""
import hashlib


def select_multiview_review_rows(current_review_record,current_observation_number):
    """선택한 방향의 관절별 가중치와 두 종류의 오차를 표시한다."""
    if current_review_record is None:
        return []
    if type(current_observation_number) is not int or not 1 <= current_observation_number <= 8:
        raise ValueError('검수할 관측 번호를 선택하세요.')
    current_view_record=current_review_record['views'][current_observation_number-1]
    current_rows=[]
    for current_joint_record in sorted(current_view_record['joints'],key=lambda current_row:current_row['joint']):
        current_heldout_record=current_joint_record['heldout']
        current_rows.append([str(current_joint_record['joint']),f"{current_joint_record['detector_score']:.3f}",f"{current_joint_record['declared_weight']:.3f}",f"{current_joint_record['effective_weight']:.3f}",current_joint_record['weight_reason'],f"{current_joint_record['fitted_error_px']:.2f}" if current_joint_record['fitted_error_px'] is not None else '제외',f"{current_heldout_record['error_px']:.2f}" if current_heldout_record and current_heldout_record.get('error_px') is not None else '미검증'])
    return current_rows


def render_bound_review_overlay(image_bytes, skeleton, report):
    from io import BytesIO
    from PIL import Image
    from generators.kimodo.multiview_review_report import render_multiview_review_overlay
    digest = hashlib.sha256(image_bytes).hexdigest()
    if skeleton.get("reference_image_sha256") != [digest]:
        raise ValueError("3D 골격의 참조 이미지 해시가 없거나 일치하지 않습니다.")
    with Image.open(BytesIO(image_bytes)) as image:
        return render_multiview_review_overlay(image, report), digest

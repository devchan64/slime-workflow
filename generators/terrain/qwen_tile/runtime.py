"""폐기된 Qwen 타일 생성 요청을 차단한다."""


def execute_tile_set_generation(*, ticket_file_path, style_reference_path, trial_output_root, shape_reference_path=None, material_reference_path=None, map_preview_path=None):
    raise RuntimeError('Qwen Image Edit 2511 타일 생성기는 폐기되었습니다. 사용 가능한 FLUX 생성기를 확인하세요.')

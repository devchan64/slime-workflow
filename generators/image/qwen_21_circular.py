"""Qwen 2.1 디코더의 공간 경계를 순환 패딩으로 연결한다."""

CIRCULAR_SOFT_SHADING_PROMPT = 'Illustration with soft shading.'
CIRCULAR_PATTERN_VIEW_PROMPT = 'Top view. Repeat pattern. Close-up'
CIRCULAR_DEFAULT_PROMPT = '잔디와 꽃을 그린다.'
CIRCULAR_LEGACY_CONFIGURATION = {'schema_version': 1, 'axes': 'xy', 'scope': 'decoder', 'tiled_decode': False}

CIRCULAR_HALO_CONFIGURATION = {'schema_version': 2, 'axes': 'xy', 'scope': 'latent_halo', 'halo_latents': 8, 'tiled_decode': False, 'baseline_decode': True}

from generators.image.qwen_21_toroidal import TOROIDAL_ATTENTION_CONFIGURATION
CIRCULAR_COMPARISON_CONFIGURATION = {**TOROIDAL_ATTENTION_CONFIGURATION, 'schema_version': 5, 'vae': 'circular_decoder_comparison', 'baseline_decode': True}
CIRCULAR_VERTICAL_CONFIGURATION = {**CIRCULAR_COMPARISON_CONFIGURATION, 'schema_version': 6, 'vertical_boundary_radius': 4}
CIRCULAR_SINGLE_STRIP_CONFIGURATION = {**CIRCULAR_COMPARISON_CONFIGURATION, 'schema_version': 7, 'boundary_radius': 8, 'vertical_boundary_radius': 8}
CIRCULAR_DOUBLE_STRIP_CONFIGURATION = {**CIRCULAR_SINGLE_STRIP_CONFIGURATION, 'schema_version': 8, 'boundary_strip_depth': 2}
CIRCULAR_CORNER_CONFIGURATION = {**CIRCULAR_SINGLE_STRIP_CONFIGURATION, 'schema_version': 9, 'boundary_strip_depth': 1, 'corner_reference_enabled': True}
CIRCULAR_PREVIOUS_VAE_CONFIGURATION = {**CIRCULAR_SINGLE_STRIP_CONFIGURATION, 'schema_version': 10, 'boundary_radius': 12, 'vertical_boundary_radius': 12, 'boundary_strip_depth': 1, 'corner_reference_enabled': False}
CIRCULAR_TANGENT_ONE_CONFIGURATION = {**CIRCULAR_PREVIOUS_VAE_CONFIGURATION, 'schema_version': 12, 'boundary_tangent_radius': 1}
CIRCULAR_BOUNDARY_TANGENT_RADIUS = 12
CIRCULAR_SQUARE_WINDOW_CONFIGURATION = {**CIRCULAR_TANGENT_ONE_CONFIGURATION, 'schema_version': 14, 'boundary_tangent_radius': CIRCULAR_BOUNDARY_TANGENT_RADIUS}
CIRCULAR_PERIODIC_STRIP_DEPTH = 2
CIRCULAR_VAE_CONFIGURATION = {**CIRCULAR_SQUARE_WINDOW_CONFIGURATION, 'schema_version': 16, 'boundary_strip_depth': CIRCULAR_PERIODIC_STRIP_DEPTH}

CIRCULAR_RADIUS_CHOICES = (4, 8, 12, 16, 24)


def build_circular_configuration(selected_radius_value=12, baseline_decode_enabled=True, reference_input_enabled=False):
    if type(selected_radius_value) is not int or selected_radius_value not in CIRCULAR_RADIUS_CHOICES:
        raise ValueError('순환 참조 반경은 4·8·12·16·24토큰 중 선택하세요.')
    if type(baseline_decode_enabled) is not bool:
        raise ValueError('일반 VAE 비교 옵션은 ON/OFF 값이어야 합니다.')
    return {**CIRCULAR_VAE_CONFIGURATION, **({'schema_version': 17, 'references': True} if reference_input_enabled else {}), 'baseline_decode': baseline_decode_enabled, 'boundary_radius': selected_radius_value,
            'vertical_boundary_radius': selected_radius_value, 'boundary_tangent_radius': selected_radius_value}


CIRCULAR_SELECTABLE_CONFIGURATIONS = tuple(build_circular_configuration(current_radius_value, baseline_decode_enabled, reference_input_enabled) for current_radius_value in CIRCULAR_RADIUS_CHOICES for baseline_decode_enabled in (False, True) for reference_input_enabled in (False, True))
CIRCULAR_PREVIOUS_SELECTABLE_CONFIGURATIONS = tuple(
    {**CIRCULAR_PREVIOUS_VAE_CONFIGURATION, **({'schema_version': 11, 'references': True} if reference_input_enabled else {}), 'baseline_decode': baseline_decode_enabled,
     'boundary_radius': current_radius_value, 'vertical_boundary_radius': current_radius_value}
    for current_radius_value in CIRCULAR_RADIUS_CHOICES
    for baseline_decode_enabled in (False, True)
    for reference_input_enabled in (False, True)
)
CIRCULAR_TANGENT_ONE_SELECTABLE_CONFIGURATIONS = tuple(
    {**CIRCULAR_TANGENT_ONE_CONFIGURATION, **({'schema_version': 13, 'references': True} if reference_input_enabled else {}), 'baseline_decode': baseline_decode_enabled,
     'boundary_radius': current_radius_value, 'vertical_boundary_radius': current_radius_value}
    for current_radius_value in CIRCULAR_RADIUS_CHOICES
    for baseline_decode_enabled in (False, True)
    for reference_input_enabled in (False, True)
)
CIRCULAR_SQUARE_WINDOW_SELECTABLE_CONFIGURATIONS = tuple(
    {**CIRCULAR_SQUARE_WINDOW_CONFIGURATION, **({'schema_version': 15, 'references': True} if reference_input_enabled else {}), 'baseline_decode': baseline_decode_enabled,
     'boundary_radius': current_radius_value, 'vertical_boundary_radius': current_radius_value, 'boundary_tangent_radius': current_radius_value}
    for current_radius_value in CIRCULAR_RADIUS_CHOICES
    for baseline_decode_enabled in (False, True)
    for reference_input_enabled in (False, True)
)

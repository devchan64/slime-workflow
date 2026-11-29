"""Qwen 2.1 생성 토큰에만 반대편 경계 K/V와 상대 위치를 추가하는 실험."""
TOROIDAL_LEGACY_CONFIGURATION = {'schema_version': 3, 'axes': 'xy', 'scope': 'target_attention', 'vae': 'standard', 'references': False}

TOROIDAL_ATTENTION_CONFIGURATION = {'schema_version': 4, 'axes': 'xy', 'scope': 'target_attention', 'vae': 'standard', 'references': False, 'boundary_radius': 2}

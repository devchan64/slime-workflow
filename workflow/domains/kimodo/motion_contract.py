"""Kimodo 모션 원본과 키프레임 검토 도구가 공유하는 파일과 배열 규격."""

KIMODO_ATTEMPT_DIRECTORY = 'attempts'
MOTION_FILENAME = 'motion.npz'
IN_PLACE_MOTION_FILENAME = 'motion-in-place.npz'
SKELETON_FILENAME = 'skeleton.json'
ATTEMPT_RESULT_FILENAME = 'result.json'
KIMODO_SKELETON = 'somaskel77'
FOOT_CONTACTS_ARRAY = 'foot_contacts'


def valid_motion_dtype(array_name, dtype):
    """발 접지 배열만 정수와 실수 외에 불리언도 허용한다."""
    import numpy as np

    return (
        np.issubdtype(dtype, np.integer)
        or np.issubdtype(dtype, np.floating)
        or (array_name == FOOT_CONTACTS_ARRAY and np.issubdtype(dtype, np.bool_))
    )

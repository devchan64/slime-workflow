"""BODY18 관절 번호와 비율 보정 순서."""

SHOULDER_WIDTH = 'shoulder_width'
HIP_WIDTH = 'hip_width'
UPPER_ARM = 'upper_arm'
FOREARM = 'forearm'
THIGH = 'thigh'
SHIN = 'shin'

WIDTH_GROUPS = (SHOULDER_WIDTH, HIP_WIDTH)
# 부모 관절의 보정 위치를 자식이 사용하므로 몸통에서 먼 관절을 나중에 처리한다.
LIMB_GROUPS = (UPPER_ARM, FOREARM, THIGH, SHIN)
REFERENCE_SEGMENT_GROUPS = {
    SHOULDER_WIDTH: ((2, 5),),
    HIP_WIDTH: ((8, 11),),
    UPPER_ARM: ((2, 3), (5, 6)),
    FOREARM: ((3, 4), (6, 7)),
    THIGH: ((8, 9), (11, 12)),
    SHIN: ((9, 10), (12, 13)),
}

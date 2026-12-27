"""DWPose 실행과 캐시 검사가 공유하는 ONNX 세션 및 입력 파일 규격."""

ORT_CACHE_DIRECTORY_KEY = 'ORT_MIGRAPHX_CACHE_DIR'
MIGRAPHX_PROVIDER = 'MIGraphXExecutionProvider'
POSE_SESSION_FIELD = 'session_pose'
DETECTION_SESSION_FIELD = 'session_det'
DRIVING_VIDEO_FILENAME = 'driving.mp4'

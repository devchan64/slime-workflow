"""VideoX-Fun DWPose 원본과 ROCm ONNX 세션을 연결한다."""
from generators.kimodo.pose_contract import (
    DETECTION_SESSION_FIELD,
    DRIVING_VIDEO_FILENAME,
    MIGRAPHX_PROVIDER,
    ORT_CACHE_DIRECTORY_KEY,
    POSE_SESSION_FIELD,
)
from pathlib import Path
import hashlib
import json
import sys
import time
import os

DWPOSE_SOURCE_REVISION = '13bb3c625e8b1e457d7124d92207b49e00e4a6fe'
DWPOSE_MODEL_REVISION = '1a7144101628d69ee7a3768d1ee3a094070dc388'
DWPOSE_MODEL_DIRECTORY = Path(__file__).resolve().parents[2]/'.model/wan22-fun-pose'
DETECTOR_MODEL_NAME = 'yolox_l.onnx'
DWPOSE_MODEL_NAMES = (DETECTOR_MODEL_NAME, 'dw-ll_ucoco_384.onnx')


def pose_model_path(name):
    from workflow.common.model_storage_layout import resolve_pose_model_file
    return resolve_pose_model_file(DWPOSE_MODEL_DIRECTORY.parent, name, legacy_directory=DWPOSE_MODEL_DIRECTORY)


class MigraphxPoseInferenceSession:
    """MIGraphX가 반환한 SimCC 축을 입력 크기에 맞춰 확인한다."""
    def __init__(self, current_session_instance):
        self.current_session_instance = current_session_instance

    def get_inputs(self):
        return self.current_session_instance.get_inputs()

    def run(self, current_output_names, current_input_values):
        import numpy as np
        current_input_name, current_input_tensor = next(iter(current_input_values.items()))
        if current_input_tensor.shape[0] > 1:
            current_batch_outputs = [self.current_session_instance.run(current_output_names, {current_input_name: current_input_tensor[current_batch_index:current_batch_index+1]}) for current_batch_index in range(current_input_tensor.shape[0])]
            current_output_values = [np.concatenate(current_output_parts, axis=0) for current_output_parts in zip(*current_batch_outputs)]
        else:
            current_output_values = self.current_session_instance.run(current_output_names, current_input_values)
        if len(current_output_values) == 1:
            current_combined_values = current_output_values[0]
            if current_combined_values.shape[-1] != 1344:
                raise ValueError('DWPose 결합 SimCC 출력 크기가 올바르지 않습니다.')
            current_output_values = [current_combined_values[..., :576], current_combined_values[..., 576:]]
        if len(current_output_values) != 2:
            raise ValueError('DWPose SimCC 출력 개수가 올바르지 않습니다.')
        if (current_output_values[0].shape[-1], current_output_values[1].shape[-1]) == (768, 576):
            current_output_values = [current_output_values[1], current_output_values[0]]
        if (current_output_values[0].shape[-1], current_output_values[1].shape[-1]) != (576, 768):
            raise ValueError('DWPose SimCC 출력 크기가 올바르지 않습니다.')
        return current_output_values


def validate_pose_assets():
    for current_model_name in DWPOSE_MODEL_NAMES:
        current_model_path = pose_model_path(Path(current_model_name).with_suffix('.cuda.onnx').name)
        current_record_path = current_model_path.parent/'prepared.json'
        if not current_record_path.exists() and not current_record_path.is_symlink() and current_model_path.parent != DWPOSE_MODEL_DIRECTORY:
            current_record_path = DWPOSE_MODEL_DIRECTORY/'prepared.json'
        if current_record_path.is_symlink():
            raise ValueError('포즈 준비 기록에 심볼릭 링크를 사용할 수 없습니다.')
        current_prepared_record = json.loads(current_record_path.read_text())
        if current_prepared_record.get('revision') != DWPOSE_MODEL_REVISION:
            raise ValueError('VideoX-Fun 포즈 모델 리비전 불일치')
        with current_model_path.open('rb') as current_model_stream:
            current_model_hash = hashlib.file_digest(current_model_stream, 'sha256').hexdigest()
        if current_prepared_record.get('files', {}).get(current_model_path.name) != current_model_hash:
            raise ValueError(f'VideoX-Fun CUDA 모델 해시 불일치: {current_model_path}')


def render_selected_pose_parts(current_pose_records, current_image_shape, current_include_hands, current_include_face):
    """몸 18점은 유지하고 공식 렌더러에 전달할 손·얼굴 상세만 선택한다."""
    from generators.dwpose.vendor.videox_fun.dwpose_utils import draw_pose
    current_selected_records = [current_pose_record._replace(
        left_hand=current_pose_record.left_hand if current_include_hands else None,
        right_hand=current_pose_record.right_hand if current_include_hands else None,
        face=current_pose_record.face if current_include_face else None,
    ) for current_pose_record in current_pose_records]
    return draw_pose(current_selected_records, *current_image_shape)


def prepare_dwpose_combined_output(current_attempt_root):
    """순서가 정해진 단일 출력으로 SimCC 두 축을 연결한 실행용 모델을 만든다."""
    import onnx
    from onnx import TensorProto, helper
    current_source_path = pose_model_path(Path(DWPOSE_MODEL_NAMES[1]).with_suffix('.cuda.onnx').name)
    current_model_graph = onnx.load(str(current_source_path))
    if [current_output_value.name for current_output_value in current_model_graph.graph.output] != ['simcc_x', 'simcc_y']:
        raise ValueError('DWPose ONNX 출력 이름이 예상과 다릅니다.')
    current_model_graph.graph.node.append(helper.make_node('Concat', ['simcc_x', 'simcc_y'], ['simcc_xy'], axis=2, name='combine_simcc_axes'))
    del current_model_graph.graph.output[:]
    current_model_graph.graph.output.append(helper.make_tensor_value_info('simcc_xy', TensorProto.FLOAT, [1, 133, 1344]))
    onnx.checker.check_model(current_model_graph)
    current_output_path = current_attempt_root / 'dwpose-combined-output.onnx'
    onnx.save(current_model_graph, str(current_output_path))
    return current_output_path


def create_pose_detector(current_build_cache=False, current_pose_model_path=None):
    """ROCm GPU에서 VideoX-Fun 인물·관절 검출 세션을 생성한다."""
    import torch
    import onnxruntime as ort
    from generators.dwpose.vendor.videox_fun.dwpose_utils.wholebody import Wholebody
    validate_pose_assets()
    if not torch.version.hip or not torch.cuda.is_available():
        raise RuntimeError('VideoX-Fun 포즈 추출에는 AMD ROCm GPU가 필요합니다.')
    torch.zeros(1, device='cuda')
    import migraphx
    import onnxruntime_ep_migraphx as current_provider_plugin
    for current_provider_name, current_library_path in zip(current_provider_plugin.get_ep_names(), current_provider_plugin.get_library_paths()):
        if current_provider_name not in ort.get_available_providers():
            ort.register_execution_provider_library(current_provider_name, current_library_path)
    if MIGRAPHX_PROVIDER not in ort.get_available_providers():
        raise RuntimeError('ONNX Runtime MIGraphX 실행 공급자를 사용할 수 없습니다.')
    current_gpu_devices = [current_device_record for current_device_record in ort.get_ep_devices()
                           if current_device_record.ep_name == MIGRAPHX_PROVIDER
                           and current_device_record.device.type == ort.OrtHardwareDeviceType.GPU]
    if not current_gpu_devices:
        raise RuntimeError('MIGraphX에서 AMD GPU 장치를 찾지 못했습니다.')
    # 공식 Wholebody의 OpenCV CPU 초기화만 우회한다. 공식 ONNX 추론 분기를 사용한다.
    current_body_detector = Wholebody.__new__(Wholebody)
    from generators.kimodo.migraphx_build import resolve_pose_cache_directories, verify_pose_cache_files
    current_cache_directories = resolve_pose_cache_directories(torch, ort, current_provider_plugin)
    for current_session_field, current_model_name in zip((DETECTION_SESSION_FIELD, POSE_SESSION_FIELD), DWPOSE_MODEL_NAMES):
        current_session_options = ort.SessionOptions()
        current_session_options.add_session_config_entry('session.disable_cpu_ep_fallback', '1')
        current_cache_directory = current_cache_directories[current_model_name]
        current_use_cache = (current_build_cache or verify_pose_cache_files(current_cache_directory)) and not (current_session_field == POSE_SESSION_FIELD and current_pose_model_path is not None)
        current_provider_options = {'cache_dir': str(current_cache_directory)} if current_use_cache else {}
        current_previous_cache = os.environ.pop(ORT_CACHE_DIRECTORY_KEY, None)
        try:
            if current_use_cache:
                current_cache_directory.mkdir(parents=True, exist_ok=True)
                os.environ[ORT_CACHE_DIRECTORY_KEY] = str(current_cache_directory)
            current_session_options.add_provider_for_devices(current_gpu_devices[:1], current_provider_options)
            current_model_path = current_pose_model_path if current_session_field == POSE_SESSION_FIELD and current_pose_model_path is not None else pose_model_path(Path(current_model_name).with_suffix('.cuda.onnx').name)
            current_gpu_session = ort.InferenceSession(str(current_model_path), sess_options=current_session_options)
        finally:
            os.environ.pop(ORT_CACHE_DIRECTORY_KEY, None)
            if current_previous_cache is not None:
                os.environ[ORT_CACHE_DIRECTORY_KEY] = current_previous_cache
        if current_gpu_session.get_providers()[0] != MIGRAPHX_PROVIDER:
            raise RuntimeError('VideoX-Fun ONNX MIGraphX 초기화 실패')
        current_gpu_session.disable_fallback()
        if current_session_field == POSE_SESSION_FIELD:
            current_gpu_session = MigraphxPoseInferenceSession(current_gpu_session)
        setattr(current_body_detector, current_session_field, current_gpu_session)
    return current_body_detector


def extract_soma_foreground_box(current_rgb_image):
    """흰 배경의 단일 SOMA 렌더에서 가시 인물 영역을 구한다."""
    import numpy as np
    if current_rgb_image.ndim != 3 or current_rgb_image.shape[2] != 3:
        raise ValueError('SOMA 렌더의 RGB 형식이 올바르지 않습니다.')
    current_border_pixels = np.concatenate((current_rgb_image[0], current_rgb_image[-1], current_rgb_image[:, 0], current_rgb_image[:, -1]))
    if np.mean(np.all(current_border_pixels >= 245, axis=1)) < 0.995:
        raise ValueError('SOMA 렌더의 흰 배경을 확인할 수 없습니다.')
    current_foreground_mask = np.any(current_rgb_image < 235, axis=2)
    current_pixel_y, current_pixel_x = np.nonzero(current_foreground_mask)
    if current_pixel_x.size < 64:
        raise ValueError('SOMA 렌더에서 인물 영역을 찾을 수 없습니다.')
    current_min_x, current_max_x = int(current_pixel_x.min()), int(current_pixel_x.max()) + 1
    current_min_y, current_max_y = int(current_pixel_y.min()), int(current_pixel_y.max()) + 1
    if min(current_max_x-current_min_x, current_max_y-current_min_y) < 16:
        raise ValueError('SOMA 인물 영역이 너무 작습니다.')
    return [current_min_x, current_min_y, current_max_x, current_max_y]


def infer_soma_foreground_pose(current_body_detector, current_rgb_image, current_bounding_box):
    """인물 상자만 보완하고 관절은 동일한 DWPose 모델로 추론한다."""
    import numpy as np
    from generators.dwpose.vendor.videox_fun.dwpose_utils.onnxpose import inference_pose
    from generators.dwpose.vendor.videox_fun.dwpose_utils.wholebody import Wholebody
    current_keypoints, current_scores = inference_pose(current_body_detector.session_pose, np.asarray([current_bounding_box], dtype=np.float32), current_rgb_image)
    current_keypoint_data = np.concatenate((current_keypoints, current_scores[..., None]), axis=-1)
    current_neck_joint = np.mean(current_keypoint_data[:, [5, 6]], axis=1)
    current_neck_joint[:, 2:4] = np.logical_and(current_keypoint_data[:, 5, 2:4] > 0.3, current_keypoint_data[:, 6, 2:4] > 0.3).astype(int)
    current_openpose_data = np.insert(current_keypoint_data, 17, current_neck_joint, axis=1)
    current_openpose_data[:, [1, 2, 3, 4, 6, 7, 8, 9, 10, 12, 13, 14, 15, 16, 17]] = current_openpose_data[:, [17, 6, 8, 10, 7, 9, 12, 14, 16, 13, 15, 2, 1, 4, 3]]
    return Wholebody.format_result(current_openpose_data)


def prepare_pose_frames(current_job_root, current_attempt_root, current_request_record, current_pose_transform=None, current_output_fps=16, current_soma_foreground_fallback=False):
    import cv2
    import numpy as np
    import torch
    import imageio.v2 as imageio
    from PIL import Image, ImageOps
    from generators.dwpose.vendor.videox_fun.dwpose_utils.wholebody import Wholebody
    current_source_path = current_job_root/DRIVING_VIDEO_FILENAME
    if current_request_record['driving_video_file'] != DRIVING_VIDEO_FILENAME or hashlib.sha256(current_source_path.read_bytes()).hexdigest() != current_request_record['driving_video_sha256']:
        raise ValueError('SOMA 입력 영상 사본 해시 불일치')
    current_body_detector = create_pose_detector()
    # 과거 기록은 손·얼굴 포함으로 재개한다. 신규 요청은 검증 시 False를 저장한다.
    current_include_hands = current_request_record.get('pose_include_hands', True)
    current_include_face = current_request_record.get('pose_include_face', True)
    current_frame_paths = []
    current_video_capture = cv2.VideoCapture(str(current_source_path))
    current_source_fps = current_video_capture.get(cv2.CAP_PROP_FPS)
    current_output_directory = current_attempt_root/'pose-frames'
    current_output_directory.mkdir()
    current_detected_frames = []
    current_fallback_frames = []
    try:
        for current_frame_index in range(current_request_record['frames']):
            current_video_capture.set(cv2.CAP_PROP_POS_FRAMES, round(current_frame_index*current_source_fps/current_output_fps))
            current_frame_ready, current_frame_array = current_video_capture.read()
            if not current_frame_ready:
                raise ValueError('SOMA 영상 길이 부족')
            current_frame_array = cv2.cvtColor(current_frame_array, cv2.COLOR_BGR2RGB)
            current_resize_ratio = 512/min(current_frame_array.shape[:2])
            current_scaled_height, current_scaled_width = [round(current_dimension_value*current_resize_ratio) for current_dimension_value in current_frame_array.shape[:2]]
            current_scaled_image = cv2.resize(current_frame_array, (current_scaled_width, current_scaled_height), interpolation=cv2.INTER_CUBIC if current_resize_ratio>1 else cv2.INTER_AREA)
            current_padded_image = np.pad(current_scaled_image, ((0, (-current_scaled_height)%64), (0, (-current_scaled_width)%64), (0, 0)), mode='edge')
            with torch.no_grad():
                current_pose_records = Wholebody.format_result(current_body_detector(np.ascontiguousarray(current_padded_image)))
                current_needs_soma_box = (not current_pose_records or
                                          (len(current_pose_records) == 1 and any(current_pose_records[0].body.keypoints[current_index] is None for current_index in (8, 11))))
                if current_needs_soma_box and current_soma_foreground_fallback:
                    current_foreground_box = extract_soma_foreground_box(current_scaled_image)
                    current_pose_records = infer_soma_foreground_pose(current_body_detector, np.ascontiguousarray(current_padded_image), current_foreground_box)
                    current_fallback_frames.append({'frame': current_frame_index+1, 'bbox_xyxy': current_foreground_box})
            if len(current_pose_records) != 1:
                raise ValueError(f'단일 인체 검출 필요: {current_frame_index+1}프레임')
            current_detected_frames.append(current_pose_records)
            print(time.strftime('%Y-%m-%dT%H:%M:%S')+f'/kimodo/dwpose-detect {current_frame_index+1}/{current_request_record["frames"]}', flush=True)
        (current_attempt_root/'pose-keypoints-raw.json').write_text(json.dumps(current_detected_frames,default=lambda current_scalar_value:current_scalar_value.item()))
        if current_pose_transform is not None:
            current_detected_frames = current_pose_transform(current_detected_frames, current_padded_image.shape[:2])
        (current_attempt_root/'pose-keypoints-adjusted.json').write_text(json.dumps(current_detected_frames,default=lambda current_scalar_value:current_scalar_value.item()))
        with imageio.get_writer(str(current_attempt_root/'pose.mp4'), fps=current_output_fps, codec='libx264', quality=8, macro_block_size=1) as current_video_writer:
            for current_frame_index in range(current_request_record['frames']):
                current_pose_records = current_detected_frames[current_frame_index]
                current_pose_image = render_selected_pose_parts(current_pose_records, current_padded_image.shape[:2], current_include_hands, current_include_face)[:current_scaled_height, :current_scaled_width]
                if not np.any(current_pose_image):
                    raise ValueError(f'VideoX-Fun 인체 검출 실패: {current_frame_index+1}프레임. 단일 SOMA 인체가 보이는 영상을 입력하세요.')
                current_output_image = ImageOps.pad(Image.fromarray(current_pose_image), (832, 480), color='black')
                current_frame_path = current_output_directory/f'pose-{current_frame_index:03d}.png'
                current_output_image.save(current_frame_path)
                current_frame_paths.append(str(current_frame_path))
                current_video_writer.append_data(np.asarray(current_output_image))
                print(time.strftime('%Y-%m-%dT%H:%M:%S')+f'/fun/pose {current_frame_index+1}/{current_request_record["frames"]}', flush=True)
    finally:
        current_video_capture.release()
    (current_attempt_root/'pose-preprocess.json').write_text(json.dumps({'source': 'VideoX-Fun VideoToPose / DWposeDetector', 'revision': DWPOSE_SOURCE_REVISION, 'model_revision': DWPOSE_MODEL_REVISION, 'backend': 'ONNX Runtime MIGraphX; CPU fallback disabled', 'source_fps': current_source_fps, 'output_fps': current_output_fps, 'pose_include_hands': current_include_hands, 'pose_include_face': current_include_face, 'body_head_points': True, 'frames': current_frame_paths, 'soma_foreground_fallback_frames': current_fallback_frames}, ensure_ascii=False))
    return current_frame_paths


if __name__ == '__main__':
    import threading
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    current_stop_event = threading.Event()
    def report_pose_heartbeat():
        while not current_stop_event.wait(5):
            print(time.strftime('%Y-%m-%dT%H:%M:%S')+'/fun/pose-heartbeat VideoX-Fun ROCm 전처리 중', flush=True)
    threading.Thread(target=report_pose_heartbeat, daemon=True).start()
    try:
        current_job_directory = Path(sys.argv[1])
        prepare_pose_frames(current_job_directory, Path(sys.argv[2]), json.loads((current_job_directory/'request.json').read_text()))
    finally:
        current_stop_event.set()

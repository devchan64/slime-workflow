"""가람 8방향 원화의 상대 깊이를 독립 ROCm 프로세스에서 추정한다."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from . import appearance, contract, geometry

DEFAULT_DEPTH_MODEL = "da3-mono-large"
LEGACY_DEPTH_MODEL = "v2-small"
DEPTH_MODEL_OPTION = "--model"
DA3_RUNTIME_ROOT = contract.STUDIO_REPOSITORY_ROOT / ".local/garam-da3"
DA3_IMPORT_PATHS = (DA3_RUNTIME_ROOT / "src", DA3_RUNTIME_ROOT / "deps")
DA3_MODEL_DIRECTORY = contract.STUDIO_REPOSITORY_ROOT / ".model/garam-depth/DA3MONO-LARGE"
DA3_MODEL_REVISION = "f465978e618db8cc79c83b8bbf24964857db1875"
DA3_CONFIG_NAME = "config.json"
DA3_WEIGHTS_NAME = "model.safetensors"
DA3_STATE_PREFIX = "model."
DA3_RESIZE_HEIGHT = 518
DA3_PATCH_SIZE = 14
DA3_MODEL_FILES = {
    DA3_CONFIG_NAME: "649809acdfe99631293430bfb8bcd85620a1bba47bb4e27689bd204c645a4204",
    DA3_WEIGHTS_NAME: "7a799a7f95eb8d4c404c2ca8be3dc3276b350a417ddc4420db72ba850cc0e960",
}
DEPTH_MODEL_DIRECTORY = contract.STUDIO_REPOSITORY_ROOT / ".model/depth-anything-v2-small"
DEPTH_MODEL_REVISION = "5426e4f0f36572d16453bbda7a8389317b1bef99"
DEPTH_MODEL_FILES = {
    "config.json": "c56698d3643dde1f83ea2212759e6b31a22b8f827246a36dd007ee8a22b3ff75",
    "preprocessor_config.json": "d41175c0d889477ca8fc67191e540faef14baf6275157b3fdecf78469e6bbf84",
    "model.safetensors": "3152477ce0d8d6978d76b995120de97cb5b928701fd0f817769f59e249a16b70",
}
DEPTH_ARCHIVE_NAME = "depth.npz"
DEPTH_MANIFEST_NAME = "depth.json"
MODEL_FILE_NAME = contract.STUDIO_FILE_NAMES["model"]
REFERENCE_FILE_NAME = contract.STUDIO_FILE_NAMES["reference"]
ROCM_DEVICE_NAME = "cuda"
CPU_DEVICE_NAME = "cpu"
TORCH_ALLOCATOR_KEY = "PYTORCH_ALLOC_CONF"
HEAD_PIXEL_REGION = (slice(0, 160), slice(127, 287))
FULL_PIXEL_REGION = (slice(None), slice(None))


def prepare_mono_estimator(*, device=ROCM_DEVICE_NAME):
    import torch

    if device != CPU_DEVICE_NAME and (not torch.version.hip or not torch.cuda.is_available()):
        raise RuntimeError("AMD ROCm GPU가 필요합니다.")
    for model_file_name, expected_file_hash in DA3_MODEL_FILES.items():
        model_file_path = DA3_MODEL_DIRECTORY / model_file_name
        with model_file_path.open("rb") as model_file_stream:
            if hashlib.file_digest(model_file_stream, "sha256").hexdigest() != expected_file_hash:
                raise ValueError(f"모델 해시가 일치하지 않습니다. {model_file_path}")
    # 독립 실행기에서만 로컬 공식 구현과 의존성을 불러온다.
    for runtime_import_path in DA3_IMPORT_PATHS:
        if not runtime_import_path.is_dir():
            raise FileNotFoundError(runtime_import_path)
        sys.path.insert(0, str(runtime_import_path))
    from depth_anything_3.cfg import create_object
    from omegaconf import OmegaConf
    from safetensors.torch import load_file

    if device != CPU_DEVICE_NAME:
        torch.cuda.reset_peak_memory_stats()
    model_configuration_data = OmegaConf.load(DA3_MODEL_DIRECTORY / DA3_CONFIG_NAME)
    depth_estimation_model = create_object(model_configuration_data.config)
    model_weight_table = load_file(DA3_MODEL_DIRECTORY / DA3_WEIGHTS_NAME)
    depth_estimation_model.load_state_dict(
        {
            parameter_field_name.removeprefix(DA3_STATE_PREFIX): parameter_tensor_value
            for parameter_field_name, parameter_tensor_value in model_weight_table.items()
        },
        strict=True,
    )
    return None, depth_estimation_model.eval().to(device)


def calculate_mono_size(image_height_pixels, image_width_pixels):
    horizontal_patch_count = round(
        DA3_RESIZE_HEIGHT * image_width_pixels / image_height_pixels / DA3_PATCH_SIZE
    )
    return max(1, horizontal_patch_count) * DA3_PATCH_SIZE, DA3_RESIZE_HEIGHT


def infer_mono_depth(unused_image_processor, depth_estimation_model, reference_color_image, *, device=ROCM_DEVICE_NAME):
    import cv2
    import torch

    with torch.inference_mode():
        target_image_size = calculate_mono_size(*reference_color_image.shape[:2])
        resized_image_data = cv2.resize(
            reference_color_image, target_image_size, interpolation=cv2.INTER_CUBIC
        )
        input_pixel_values = torch.from_numpy(resized_image_data).to(device) / 255.0
        normalized_pixel_data = (
            input_pixel_values - input_pixel_values.new_tensor([0.485, 0.456, 0.406])
        ) / input_pixel_values.new_tensor([0.229, 0.224, 0.225])
        model_input_values = normalized_pixel_data.permute(2, 0, 1)[None, None]
        if not torch.isfinite(model_input_values).all():
            raise ValueError("DA3 입력에 비유한 값이 있습니다.")
        model_depth_values = depth_estimation_model(model_input_values).depth
        if not torch.isfinite(model_depth_values).all():
            raise ValueError("DA3 깊이 출력에 비유한 값이 있습니다.")
        # DA3는 멀수록 값이 크다. 기존 아카이브처럼 카메라에 가까운 쪽이 커지게 한다.
        depth_pixel_values = -torch.nn.functional.interpolate(
            model_depth_values, size=reference_color_image.shape[:2], mode="bilinear", align_corners=False
        )[0, 0]
        if (
            not torch.isfinite(depth_pixel_values).all()
            or depth_pixel_values.max() <= depth_pixel_values.min()
        ):
            raise ValueError("DA3 깊이 출력 범위가 올바르지 않습니다.")
        return depth_pixel_values.cpu().numpy(), list(model_input_values.shape)


def prepare_depth_estimator():
    import torch
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation

    if not torch.version.hip or not torch.cuda.is_available():
        raise RuntimeError("AMD ROCm GPU가 필요합니다.")
    for model_file_name, expected_file_hash in DEPTH_MODEL_FILES.items():
        model_file_path = DEPTH_MODEL_DIRECTORY / model_file_name
        if hashlib.sha256(model_file_path.read_bytes()).hexdigest() != expected_file_hash:
            raise ValueError(f"모델 해시가 일치하지 않습니다. {model_file_path}")
    torch.cuda.reset_peak_memory_stats()
    image_input_processor = AutoImageProcessor.from_pretrained(DEPTH_MODEL_DIRECTORY, local_files_only=True)
    depth_estimation_model = (
        AutoModelForDepthEstimation.from_pretrained(
            DEPTH_MODEL_DIRECTORY, local_files_only=True, use_safetensors=True
        )
        .eval()
        .to(ROCM_DEVICE_NAME)
    )
    return image_input_processor, depth_estimation_model


def infer_relative_depth(image_input_processor, depth_estimation_model, reference_color_image):
    import torch

    with torch.inference_mode():
        model_input_values = image_input_processor(
            images=Image.fromarray(reference_color_image), return_tensors="pt"
        ).pixel_values.to(ROCM_DEVICE_NAME)
        if not torch.isfinite(model_input_values).all():
            raise ValueError("원화 전처리에 비유한 값이 있습니다.")
        model_output_values = depth_estimation_model(
            pixel_values=model_input_values, output_hidden_states=True
        )
        for layer_table_index, layer_output_values in enumerate(model_output_values.hidden_states):
            if not torch.isfinite(layer_output_values).all():
                raise ValueError(f"깊이 추정 {layer_table_index}층에서 비유한 값이 발생했습니다.")
        depth_pixel_values = torch.nn.functional.interpolate(
            model_output_values.predicted_depth[:, None],
            size=reference_color_image.shape[:2],
            mode="bicubic",
            align_corners=False,
        )[0, 0]
        if (
            not torch.isfinite(depth_pixel_values).all()
            or depth_pixel_values.max() <= depth_pixel_values.min()
        ):
            raise ValueError("깊이 출력 범위가 올바르지 않습니다.")
        return depth_pixel_values.cpu().numpy(), list(model_input_values.shape)


DEPTH_MODEL_PROFILES = {
    DEFAULT_DEPTH_MODEL: (prepare_mono_estimator, infer_mono_depth, DA3_MODEL_REVISION, DA3_MODEL_FILES),
    LEGACY_DEPTH_MODEL: (
        prepare_depth_estimator,
        infer_relative_depth,
        DEPTH_MODEL_REVISION,
        DEPTH_MODEL_FILES,
    ),
}


def create_depth_reference(
    revision_directory_path, output_directory_path, model_profile_name=DEFAULT_DEPTH_MODEL
):
    import torch

    if output_directory_path.exists():
        raise FileExistsError(output_directory_path)
    prepare_model_function, infer_depth_function, model_revision_hash, model_file_hashes = (
        DEPTH_MODEL_PROFILES[model_profile_name]
    )
    model_input_bytes = (revision_directory_path / MODEL_FILE_NAME).read_bytes()
    reference_input_bytes = (revision_directory_path / REFERENCE_FILE_NAME).read_bytes()
    mesh_depth_views = []
    silhouette_score_data, comparison_view_list, _ = appearance.collect_comparison_views(
        geometry.parse_binary_model(model_input_bytes),
        reference_input_bytes,
        depth_view_list=mesh_depth_views,
    )
    image_input_processor, depth_estimation_model = prepare_model_function()
    input_shape_records = []

    def estimate_region_views(region_pixel_slices):
        region_depth_views = []
        for reference_color_image, *_ in comparison_view_list:
            depth_pixel_values, input_shape_values = infer_depth_function(
                image_input_processor,
                depth_estimation_model,
                reference_color_image[region_pixel_slices],
            )
            region_depth_views.append(depth_pixel_values)
            input_shape_records.append(input_shape_values)
        return np.stack(region_depth_views)

    full_depth_views = estimate_region_views(FULL_PIXEL_REGION)
    head_depth_views = estimate_region_views(HEAD_PIXEL_REGION)
    output_directory_path.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(
        output_directory_path / DEPTH_ARCHIVE_NAME,
        full=full_depth_views,
        head=head_depth_views,
        mesh=mesh_depth_views,
        reference=[view_record[0] for view_record in comparison_view_list],
        mask=[view_record[2] for view_record in comparison_view_list],
    )
    depth_run_record = {
        "estimator": model_profile_name,
        "revision": model_revision_hash,
        "files": model_file_hashes,
        "model": hashlib.sha256(model_input_bytes).hexdigest(),
        "reference": hashlib.sha256(reference_input_bytes).hexdigest(),
        "silhouette": silhouette_score_data,
        "inputs": input_shape_records,
        "device": torch.cuda.get_device_name(),
        "hip": torch.version.hip,
        "torch": torch.__version__,
        "dtype": str(next(depth_estimation_model.parameters()).dtype),
        "allocator": os.getenv(TORCH_ALLOCATOR_KEY),
        "peakBytes": torch.cuda.max_memory_allocated(),
    }
    (output_directory_path / DEPTH_MANIFEST_NAME).write_text(
        json.dumps(depth_run_record, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    depth_argument_parser = argparse.ArgumentParser(description=__doc__)
    depth_argument_parser.add_argument("revision", type=Path)
    depth_argument_parser.add_argument("output", type=Path)
    depth_argument_parser.add_argument(
        DEPTH_MODEL_OPTION, choices=tuple(DEPTH_MODEL_PROFILES), default=DEFAULT_DEPTH_MODEL
    )
    depth_command_arguments = depth_argument_parser.parse_args()
    create_depth_reference(
        depth_command_arguments.revision, depth_command_arguments.output, depth_command_arguments.model
    )

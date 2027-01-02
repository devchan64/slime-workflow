"""GUI와 통합 CLI, MCP에서 사용하는 명령과 리비전 파일의 단일 정의."""

from pathlib import Path

STUDIO_SERVICE_NAME = "modeling-studio"
STUDIO_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
STUDIO_PROJECT_ROOT = STUDIO_REPOSITORY_ROOT / ".local/modeling-studio/projects"
LIST_STUDIO_PROJECTS = "studio-list"
COMMANDS_ONLY = "commandsOnly"
INCLUDE_CAPABILITIES = "includeCapabilities"
READ_STUDIO_REVISION = "studio-read"
READ_STUDIO_FILE = "studio-file"
READ_MOTION_TRACK = "studio-trajectory"
CREATE_STUDIO_PROJECT = "studio-create"
EDIT_STUDIO_MODEL = "studio-model"
LINK_STUDIO_MOTION = "studio-motion"
EDIT_WEAPON_TRAJECTORY = "studio-curve"
RESTORE_STUDIO_REVISION = "studio-restore"
OPTIMIZE_STUDIO_SILHOUETTE = "studio-optimize"
CHECK_STUDIO_SILHOUETTE = "studio-silhouette"
EVALUATE_STUDIO_APPEARANCE = "studio-evaluate"
REFINE_STUDIO_APPEARANCE = "studio-refine"
IMPROVE_STUDIO_APPEARANCE = "studio-improve"
IMPROVEMENT_TIMEOUT_SECONDS = 240
INSPECT_SURFACE = "studio-inspect-surface"
PREVIEW_GEOMETRY = "studio-preview-geometry"
APPLY_GEOMETRY = "studio-apply-geometry"
SURFACE_COMMANDS = (INSPECT_SURFACE, PREVIEW_GEOMETRY, APPLY_GEOMETRY)
INSPECT_MOTION = "studio-inspect-motion"
CUT_EARS = "studio-cut-ears"
MAP_CONTOURS = "studio-map-contours"
FIT_HEAD_PANELS = "studio-fit-head-panels"
FIT_HEAD_SECTIONS = "studio-fit-head-sections"
INSPECT_SECTION_STACK = "studio-inspect-section-stack"
COMPARE_CONTOUR_SHAPE = "studio-compare-contour-shape"
COMPARE_REVIEW_SURFACE = "studio-compare-review-surface"
PREVIEW_LEVEL = "studio-preview-level-brush"
PREVIEW_PATH_HEIGHT = "studio-preview-path-height"
REPLAY_HEAD = "studio-replay-head"
INSPECT_FACE = "studio-inspect-face"
MODEL_KIND = "model"
BAKED_KIND = "baked"
LONG_STUDIO_COMMANDS = (FIT_HEAD_SECTIONS, FIT_HEAD_PANELS, IMPROVE_STUDIO_APPEARANCE, INSPECT_MOTION, INSPECT_FACE, REPLAY_HEAD, CUT_EARS, *SURFACE_COMMANDS)
STUDIO_COMMAND_NAMES = (
    REPLAY_HEAD,
    CUT_EARS,
    MAP_CONTOURS,
    FIT_HEAD_PANELS,
    FIT_HEAD_SECTIONS,
    INSPECT_SECTION_STACK,
    COMPARE_CONTOUR_SHAPE,
    COMPARE_REVIEW_SURFACE,
    PREVIEW_PATH_HEIGHT,
    PREVIEW_LEVEL,
    INSPECT_FACE,
    INSPECT_MOTION,
    *SURFACE_COMMANDS,
    IMPROVE_STUDIO_APPEARANCE,
    EVALUATE_STUDIO_APPEARANCE,
    REFINE_STUDIO_APPEARANCE,
    LIST_STUDIO_PROJECTS,
    READ_STUDIO_REVISION,
    READ_STUDIO_FILE,
    READ_MOTION_TRACK,
    CREATE_STUDIO_PROJECT,
    EDIT_STUDIO_MODEL,
    LINK_STUDIO_MOTION,
    EDIT_WEAPON_TRAJECTORY,
    RESTORE_STUDIO_REVISION,
    CHECK_STUDIO_SILHOUETTE,
    OPTIMIZE_STUDIO_SILHOUETTE,
)
STUDIO_FILE_NAMES = dict(
    poseSheet="pose-comparison.png",
    cameraSheet="camera-comparison.png",
    heatmap="heatmap.png",
    comparison="comparison.png",
    model="model.glb",
    motion="joints.npy",
    tracks="tracks.json",
    baked="animation.glb",
    mask="overlap.png",
    reference="reference.png",
    report="report.json",
)
STUDIO_METADATA_FILE = "project.json"
SILHOUETTE_TARGET_IOU = 0.96
SOURCE_FRAME_RATE = 20
HUMANOID_BONE_NAMES = (
    "Hips",
    "LeftUpLeg",
    "RightUpLeg",
    "Spine",
    "LeftLeg",
    "RightLeg",
    "Spine1",
    "LeftFoot",
    "RightFoot",
    "Spine2",
    "LeftToeBase",
    "RightToeBase",
    "Neck",
    "LeftShoulder",
    "RightShoulder",
    "Head",
    "LeftArm",
    "RightArm",
    "LeftForeArm",
    "RightForeArm",
    "LeftHand",
    "RightHand",
)
HUMANOID_PARENT_INDICES = (-1, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 9, 12, 13, 14, 16, 17, 18, 19)
HAND_CENTER_NAMES = ("Left.GripCenter", "Right.GripCenter")
WEAPON_NODE_NAMES = ("Longsword", "LeftGrip", "RightGrip", "BladeTip", "Crossguard")
STUDIO_CLIP_NAMES = ("Studio.Body", "Studio.Auto", "Studio.Final")

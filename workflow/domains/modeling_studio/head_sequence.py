"""r27.88의 실제 제작 경로에서 불필요한 실험을 제외하고 결과 해시를 검증한다."""

from functools import partial
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from . import (
    contract,
    ear_graft,
    head_sheet,
    mannequin_head,
    replay_fold,
    replay_glabella,
    replay_lashes,
    work_review,
)
from . import trial_review as trial

STAGE = "standardHead"
LIP_STAGE = "standardHeadWithLips"
SEQUENCE_STAGES = (STAGE, LIP_STAGE)
LIP_RESULT = (
    "replay-lipProfile-r27.89",
    "c7f4006c827a6edb7acc4ef163308300e922f3bc8e46a0e7e71d02d8510cadee",
)
STEPS = (
    (
        "replay-lashes-r27.40",
        "f06e51c913b2174dbd738b066343b897e94eaf7e2408ba3199ee2e76487f02a7",
    ),
    (
        "replay-earGraft-r27.41",
        "5ec84a9db4de28785bc8c113bdf308a405cc88c6d1ad3941f0730f200499b22a",
    ),
    (
        "replay-aperture-r27.42",
        "f7e491b595746a51bf033bf6ef8e155a5cb009c696649f4ce8d1f391a0483936",
    ),
    (
        "replay-lidArc-r27.43",
        "e449b7fdf371b561c8e1f3ffca8f728014b2a0ec9500722e48af32e0942ca5f5",
    ),
    (
        "replay-eyeliner-r27.44",
        "7b6dbce6955e5865fcf11b59a08da76fc812444da7712f104b81116ddd92e7e4",
    ),
    (
        "replay-lidFold-r27.46",
        "00ed374674a8d56d4d8b3e9b26e31d39818c4b2fb2fd4f82034e62f2377725ee",
    ),
    (
        "replay-lidColor-r27.47",
        "c3a7895916a9a244846d2eda5926148de00e77cf285616e674c0a870c8b294fa",
    ),
    (
        "replay-brow-r27.48",
        "1f0f8e7d64bac3206d760dbac39b6e8f9e582d8c253467a852f1265518bdd759",
    ),
    (
        "replay-glabella-r27.49",
        "3e48845173a5e1b9be8e66934fa062ebf99a68756eceef7eeb289c7362e54529",
    ),
    (
        "replay-bridgeFit-r27.50",
        "c1acebf95ef1f9baef47f84d6acf12c932f2d67f5eee7615bb72e59020926489",
    ),
    (
        "replay-nasionProfile-r27.52",
        "5471178be0dc6620604b5e0de796902bf1f3446d26d18588d7f942e9a2aa3429",
    ),
    (
        "replay-nose-r27.53",
        "ffd0a6c96cf2ba1625a0bffd40dbd8a485abbf6597c663f0ae27d428475e3399",
    ),
    (
        "replay-nares-r27.54",
        "4ae858a701adf201a66e538bf5accc41f8c40c7d829a8c72eed08d36fe5df67a",
    ),
    (
        "replay-jaw-r27.55",
        "d16ed5a5e3c0a3a3ff7aebf869bd0f78034a6c54f352d05a43194af9d0476226",
    ),
    (
        "replay-auricle-r27.56",
        "b861e6da47e006016d31193b316638db63dbae558ae1490ff162a516a5e5a341",
    ),
    (
        "replay-concha-r27.57",
        "2fbba16b44e8a7f81132202577d86f9ba2d5ef87d79e3e89bb4f8b73eb7b9f01",
    ),
    (
        "replay-midline-r27.59",
        "8634dfe0dd8406173e199824271eac57d1e504df1a8766db1140fdcf0e440d82",
    ),
    (
        "replay-innerBrow-r27.60",
        "48c4604c423d1432e84106b2e592eafaa7236c1662f855d76b4e34684c772773",
    ),
    (
        "replay-orbitLight-r27.61",
        "adf371bb620905ad2f127ac6a6942ebfe54c17bff3e11731f3e8a1efdedb41cb",
    ),
    (
        "replay-socketFit-r27.62",
        "b7f406f906cd3b5be9e5a07bc6de8315a3f7f78fcb04668098190c2edc0d1d20",
    ),
    (
        "replay-canthus-r27.63",
        "98262c2a41c38888d79d6834caf2536c8cb0fc3434cb5e4efc22e31584854dc2",
    ),
    (
        "replay-browFit-r27.68",
        "b212a8095abe90b9afaea7cbb10ee9b55e9d4c09da368fd9af345f6620e42711",
    ),
    (
        "replay-lowerLid-r27.69",
        "998d0d5aeeadb631e5ef2918f0efe1ce56014135fc624a60a5859294aa008630",
    ),
    (
        "replay-lashProfile-r27.70",
        "0b3aeb9676e55712d4e90abb5a4eba457d51d507fb2f9deae6781e8cd4e8fd20",
    ),
    (
        "replay-mouthCorner-r27.72",
        "ee46c1aee3433c694a54900b20982e02da4681e94017e81b8e4f106e66813e7d",
    ),
    (
        "replay-lobule-r27.73",
        "438d95c1197afe7b81743621a9ffc8c01c708359deb3f542508603ab8b43abaf",
    ),
    (
        "replay-earJoin-r27.74",
        "ebcf86001c9779ffd1015b0b56de1155e67944e261bd07cf96bead282c08425c",
    ),
    (
        "replay-browRipple-r27.76",
        "d108f4aabb1478dbd8ea658432cddeede638980636808a878ae64d01308dde9f",
    ),
    (
        "replay-earAttachment-r27.78",
        "14615c3d94ad0dccfc47d55c4ad750a29aa873c2c7f69221af1483da5c5a0b48",
    ),
    (
        "replay-earRelief-r27.79",
        "ca21da9614fd8fabcb126e1e1891c517acbc44dafd61fd87086af5af34d02733",
    ),
    (
        "replay-upperBrow-r27.82",
        "6f74fd0f68f5e0e2dc442b163ce3f05cb940b5a1dd04986c8f6082baf101a8f2",
    ),
    (
        "replay-browSplit-r27.84",
        "1c7523939d96024def80f2ad3b973740d445c701a4d2128c33d258fea95a5a62",
    ),
    (
        "replay-eyeSpacing-r27.86",
        "90adbe93d7b1b1de78cb08dbbeaf77edba062fde123fa2b7652541533e6d9a45",
    ),
    (
        "replay-lidBalance-r27.88",
        "35eea5250a5db68ef9fc1a41f18a44e29f79f44bc76b966cf10cb16d345eebc2",
    ),
)

RESUME = "resumeReviewId"
DEPTH_HASH = "4ee94f229da679e41e077e7664e34816e57bd94d9976b0ee274201385dc12f06"
PATH_FIELD = "path"


def copy_inputs(inputs, copied, replay):
    expected = {
        replay.REFERENCE: mannequin_head.REFERENCE_HASH,
        str(Path(trial.DEPTH) / head_sheet.ARCHIVE): DEPTH_HASH,
        trial.VIEWS: replay_fold.CAMERA_HASH,
    }
    if replay._fingerprints(inputs) != expected:
        raise ValueError("r27.1 두상 원화·깊이맵·카메라가 필요합니다.")
    for name, digest in expected.items():
        data = (inputs / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("재생성 중 원화 입력이 바뀌었습니다.")
        target = copied / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def verified_input(root, key, expected):
    item = work_review.entries(root).get(key)
    if not item:
        raise ValueError(f"필수 검수본이 없습니다. {key}")
    source = work_review.read_asset(root, item, work_review.MODEL)
    if hashlib.sha256(source).hexdigest() != expected:
        raise ValueError(f"검수본이 제작 당시와 다릅니다. {key}")
    return source


def dependencies(name, previous, replay):
    """직전 결과 외에 귀 이식과 미간 정합에만 보조 원본이 필요하다."""
    if name == replay.LASHES:
        return ()
    if name == replay.GRAFT:
        return (previous, ear_graft.EAR_REVIEW)
    if name in (replay.BRIDGE_FIT, replay.NASION_PROFILE):
        return (previous, replay_glabella.SOURCE)
    return (previous,)


def build_step(isolated, assets, generate):
    """현재 단계가 읽는 임시 검수 목록만 구성한다. 원본 프로젝트에는 경로를 만들지 않는다."""
    index = {}
    for ref, raw in assets.items():
        version = ref.rsplit("-", 1)[1]
        path = (
            isolated
            / (trial.GROUP + version)
            / contract.STUDIO_FILE_NAMES[work_review.MODEL]
        )
        index[ref] = {work_review.MODEL: trial.store_file(isolated, path, raw)}
    (isolated / work_review.INDEX).write_text(json.dumps(index))
    blob, _ = generate(isolated)
    for record in index.values():
        (isolated / record[work_review.MODEL][PATH_FIELD]).unlink()
    return blob


def rebuild_with_lips(root, *, resume=None, progress=None):
    """기존 r27.88 경로를 유지하며 사용자가 마감한 입술까지 재생성한다."""
    return rebuild(root, resume=resume, progress=progress, include_lips=True)


def rebuild(root, *, resume=None, progress=None, include_lips=False):
    """원화 3개와 귀 공여본에서 복원하거나 지정한 중간 결과 직후부터 실행한다. 각 단계 해시 불일치 시 즉시 중단한다."""
    from . import replay_review as replay

    start = perf_counter()
    steps = (*STEPS, LIP_RESULT) if include_lips else STEPS
    hashes = dict(steps)
    if resume is not None and (
        not isinstance(resume, str) or resume not in hashes or resume == steps[-1][0]
    ):
        raise ValueError("표준 두상 제작 경로의 중간 검수 ID가 필요합니다.")
    offset = 0 if resume is None else list(hashes).index(resume) + 1
    hashes[ear_graft.EAR_REVIEW] = ear_graft.EAR_HASH
    stages = []
    loaded = {}
    assets = {}
    with TemporaryDirectory() as folder:
        isolated = Path(folder).resolve()
        copied = isolated / trial.INPUTS
        copy_inputs(root / trial.INPUTS, copied, replay)
        for i in range(offset, len(steps)):
            key, expected = steps[i]
            name = key.removeprefix(replay.PREFIX).rsplit("-", 1)[0]
            generate, _ = replay.RECIPES[name]
            if key == LIP_RESULT[0]:
                profile = replay.lip_profile.FINISHED_PROFILE
                generate = partial(generate, profile=profile)
            required = dependencies(name, steps[i - 1][0] if i else None, replay)
            for ref in required:
                if ref not in assets:
                    if (
                        ref != ear_graft.EAR_REVIEW
                        and list(hashes).index(ref) >= offset
                    ):
                        raise ValueError(f"생성한 중간 결과가 없습니다. {ref}")
                    assets[ref] = verified_input(root, ref, hashes[ref])
                    loaded[ref] = hashes[ref]
            if name == replay.LASHES:
                blob, _ = generate(
                    copied / replay.REFERENCE,
                    copied / trial.DEPTH / head_sheet.ARCHIVE,
                    style=replay_lashes.LashStyle(),
                )
            else:
                blob = build_step(
                    isolated, {ref: assets[ref] for ref in required}, generate
                )
            digest = hashlib.sha256(blob).hexdigest()
            if digest != expected:
                raise ValueError(f"{key} 재생성 결과가 다릅니다. {digest}")
            stages.append(
                {"reviewId": key, "sha256": digest, "elapsed": perf_counter() - start}
            )
            if progress:
                progress(stages[-1])
            # 미간 두 단계가 같은 눈두덩 표면을 참조한다.
            if name not in (replay.GLABELLA, replay.BRIDGE_FIT):
                assets.clear()
            assets[key] = blob
        return blob, {"stages": stages, "sourceReviews": loaded}

"""SLIME 개인 스킬의 외부 폴더 등록과 링크를 관리한다."""
import argparse
import json
from pathlib import Path
import re
import shutil
import tempfile

import yaml

SKILL_ROOT_DIRECTORY = Path(__file__).resolve().parents[2] / "skills"
USER_HOME_DIRECTORY = Path.home()
SUPPORTED_AGENT_NAMES = ("codex", "hermes", "antigravity")


def load_skill_catalog(current_agent_name):
    skill_group_names = json.loads((SKILL_ROOT_DIRECTORY / "targets.json").read_text())[current_agent_name]
    if not isinstance(skill_group_names, list) or not skill_group_names or len(set(skill_group_names)) != len(skill_group_names):
        raise ValueError(f"폴더 목록 오류 {current_agent_name}")
    registered_skill_paths = {}
    for skill_group_name in skill_group_names:
        if skill_group_name not in ("shared", "codex-antigravity", current_agent_name) or (
                current_agent_name == "hermes" and skill_group_name == "codex-antigravity"):
            raise ValueError(skill_group_name)
        skill_group_directory = SKILL_ROOT_DIRECTORY / skill_group_name
        if skill_group_directory.is_symlink():
            raise ValueError(skill_group_directory)
        for skill_source_directory in sorted(skill_group_directory.iterdir()):
            if skill_source_directory.name == ".gitkeep":
                continue
            current_skill_name = skill_source_directory.name
            if skill_source_directory.is_symlink() or not re.fullmatch("[a-z0-9-]+", current_skill_name) or current_skill_name in registered_skill_paths:
                raise ValueError(f"스킬 중복 또는 경로 오류 {skill_source_directory}")
            skill_document_path = skill_source_directory / "SKILL.md"
            if skill_document_path.is_symlink() or not skill_document_path.is_file():
                raise ValueError(skill_document_path)
            skill_header_parts = skill_document_path.read_text().split("---", 2)
            if len(skill_header_parts) != 3 or skill_header_parts[0] or (yaml.safe_load(skill_header_parts[1]) or {}).get("name") != current_skill_name:
                raise ValueError(f"스킬 이름 오류 {skill_document_path}")
            registered_skill_paths[current_skill_name] = skill_source_directory
    return [SKILL_ROOT_DIRECTORY / skill_group_name for skill_group_name in skill_group_names], registered_skill_paths


def plan_folder_registration(current_agent_name, skill_group_directories):
    """기존 설정은 유지한다. Hermes는 주석과 다른 설정을 보존하도록 목록만 삽입한다."""
    if current_agent_name == "hermes":
        registration_config_path = USER_HOME_DIRECTORY / ".hermes/config.yaml"
    else:
        registration_config_path = USER_HOME_DIRECTORY / ".gemini/config/skills.json"
    if registration_config_path.is_symlink():
        raise ValueError(registration_config_path)
    original_config_text = registration_config_path.read_text() if registration_config_path.exists() else None
    if current_agent_name == "hermes":
        hermes_config_text = original_config_text or ""
        registration_config_data = yaml.safe_load(hermes_config_text) or {}
        hermes_skill_options = registration_config_data.setdefault("skills", {})
        external_folder_entries = hermes_skill_options.setdefault("external_dirs", [])
    else:
        registration_config_data = json.loads(original_config_text or "{}")
        external_folder_entries = registration_config_data.setdefault("entries", [])
    if not isinstance(external_folder_entries, list):
        raise ValueError(registration_config_path)
    existing_folder_paths = [external_folder_entry if current_agent_name == "hermes" else external_folder_entry["path"] for external_folder_entry in external_folder_entries]
    missing_folder_paths = [str(external_folder_path) for external_folder_path in skill_group_directories if str(external_folder_path) not in existing_folder_paths]
    if not missing_folder_paths:
        return None
    if current_agent_name == "antigravity":
        external_folder_entries.extend({"path": external_folder_path} for external_folder_path in missing_folder_paths)
        updated_config_text = json.dumps(registration_config_data, ensure_ascii=False, indent=2) + "\n"
    else:
        external_folder_entries.extend(missing_folder_paths)
        folder_yaml_block = "".join("    - " + json.dumps(external_folder_path) + "\n" for external_folder_path in missing_folder_paths)
        folder_section_match = re.search(r"(?m)^  external_dirs:[ \t]*(?:\[\])?[ \t]*\n", hermes_config_text)
        if folder_section_match:
            updated_config_text = hermes_config_text[:folder_section_match.start()] + "  external_dirs:\n" + folder_yaml_block + hermes_config_text[folder_section_match.end():]
            external_folder_entries[:] = missing_folder_paths + existing_folder_paths
        elif "skills:\n" in hermes_config_text:
            updated_config_text = hermes_config_text.replace("skills:\n", "skills:\n  external_dirs:\n" + folder_yaml_block, 1)
        else:
            updated_config_text = hermes_config_text + "\nskills:\n  external_dirs:\n" + folder_yaml_block
        if yaml.safe_load(updated_config_text) != registration_config_data:
            raise ValueError("Hermes YAML 구조가 달라 자동 수정을 중단했습니다.")
    return registration_config_path, original_config_text, updated_config_text


def apply_registration_config(registration_config_path, original_config_text, updated_config_text, config_backup_directory):
    registration_config_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=registration_config_path.parent) as temporary_config_directory:
        staged_config_path = Path(temporary_config_directory) / registration_config_path.name
        staged_config_path.write_text(updated_config_text)
        staged_config_path.chmod(0o600)
        if registration_config_path.is_symlink() or (registration_config_path.read_text() if registration_config_path.exists() else None) != original_config_text:
            raise RuntimeError(f"설정 변경 감지 {registration_config_path}")
        if original_config_text is not None:
            shutil.copy2(registration_config_path, config_backup_directory / registration_config_path.name)
        staged_config_path.replace(registration_config_path)


def manage_skill_registration(registration_action_name, selected_agent_name=None, selected_skill_name=None):
    if registration_action_name not in ("check", "setup") or selected_skill_name == "":
        raise ValueError("명령 또는 스킬 이름 오류")
    codex_skill_directory = USER_HOME_DIRECTORY / ".codex/skills"
    pending_skill_links, pending_config_updates = [], []
    has_registration_conflict = has_matching_agent = False
    for current_agent_name in ([selected_agent_name] if selected_agent_name else SUPPORTED_AGENT_NAMES):
        skill_group_directories, registered_skill_paths = load_skill_catalog(current_agent_name)
        if selected_skill_name is not None:
            if selected_skill_name not in registered_skill_paths:
                continue
            registered_skill_paths = {selected_skill_name: registered_skill_paths[selected_skill_name]}
            skill_group_directories = [registered_skill_paths[selected_skill_name].parent]
        has_matching_agent = True
        print(f"{current_agent_name} {len(registered_skill_paths)}개 스킬")
        if current_agent_name != "codex":
            registration_config_data = plan_folder_registration(current_agent_name, skill_group_directories)
            if registration_config_data:
                print("외부 경로 등록 필요", registration_config_data[0])
                if selected_skill_name:
                    print("폴더 등록은 --skill 없이 실행하세요.")
                    has_registration_conflict = True
                pending_config_updates.append(registration_config_data)
            continue

        for current_skill_name, skill_source_directory in registered_skill_paths.items():
            skill_link_path = codex_skill_directory / current_skill_name
            if skill_link_path.is_symlink() and skill_link_path.resolve() == skill_source_directory:
                continue
            if skill_link_path.is_symlink() or skill_link_path.exists():
                print("기존 경로 충돌", skill_link_path)
                has_registration_conflict = True
            else:
                print("링크 필요", skill_link_path, "->", skill_source_directory)
                pending_skill_links.append((skill_link_path, skill_source_directory))
        # 삭제하거나 이름을 바꾼 스킬의 링크는 카탈로그에 남지 않는다.
        if not selected_skill_name:
            for skill_link_path in codex_skill_directory.glob("*"):
                if skill_link_path.is_symlink() and skill_link_path.name not in registered_skill_paths and skill_link_path.resolve().is_relative_to(SKILL_ROOT_DIRECTORY):
                    print("미등록 링크", skill_link_path)
                    has_registration_conflict = True

    if not has_matching_agent:
        raise ValueError("등록된 스킬 없음")
    print("누락 링크", len(pending_skill_links), "등록 필요 설정", len(pending_config_updates))
    if has_registration_conflict:
        return 1
    if not (pending_skill_links or pending_config_updates):
        return 0
    if registration_action_name == "check":
        return 1
    if pending_config_updates:
        config_backup_root = USER_HOME_DIRECTORY / ".local/state/slime-workflow/skills"
        config_backup_root.mkdir(parents=True, exist_ok=True)
        config_backup_directory = Path(tempfile.mkdtemp(dir=config_backup_root, prefix="backup-"))
        print("설정 백업 경로", config_backup_directory)
        for registration_config_data in pending_config_updates:
            apply_registration_config(*registration_config_data, config_backup_directory)
    for skill_link_path, skill_source_directory in pending_skill_links:
        skill_link_path.parent.mkdir(parents=True, exist_ok=True)
        skill_link_path.symlink_to(skill_source_directory, target_is_directory=True)
    return manage_skill_registration("check", selected_agent_name, selected_skill_name)


if __name__ == "__main__":
    skill_argument_parser = argparse.ArgumentParser(description=__doc__)
    skill_argument_parser.add_argument("mode", nargs="?", default="check", choices=("check", "setup"))
    skill_argument_parser.add_argument("--target", choices=SUPPORTED_AGENT_NAMES)
    skill_argument_parser.add_argument("--skill", type=str)
    skill_command_options = skill_argument_parser.parse_args()
    if skill_command_options.skill == "":
        skill_argument_parser.error("스킬 이름이 비었습니다.")
    try:
        raise SystemExit(manage_skill_registration(skill_command_options.mode, skill_command_options.target, skill_command_options.skill))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, yaml.YAMLError, AttributeError) as skill_registration_error:
        skill_argument_parser.error(str(skill_registration_error) if not isinstance(skill_registration_error, yaml.YAMLError) else "YAML 형식 오류")

"""등록 스프라이트와 앵커의 편집 명령."""


from .sheet_commands import (
    MOTION_COMPARE_COMMAND,
    SHEET_AUTO_COMMAND,
    SHEET_EXPORT_COMMAND,
    SHEET_GIF_COMMAND,
    SHEET_IMAGE_COMMAND,
    SHEET_LABEL_COMMAND,
    SHEET_REGISTER_COMMAND,
    SHEET_SEARCH_COMMAND,
    SHEET_UPDATE_COMMAND,
)
from .anchor_contract import ANCHOR_COMMANDS
from .palette_commands import SPRITE_PALETTE_COMMANDS
from .sprite_commands import SPRITE_DOCUMENT_COMMANDS


def execute_animation_command(operation_command_name,command_payload_value):
    if operation_command_name == MOTION_COMPARE_COMMAND:
        from .motion_compare import compare_motion
        return compare_motion(command_payload_value)
    if operation_command_name in SPRITE_PALETTE_COMMANDS:
        from .palette_history import execute_palette_command
        return execute_palette_command(operation_command_name, command_payload_value)
    if operation_command_name == SHEET_REGISTER_COMMAND:
        from .sprite_sheet_editor import register_new_monster_sprite, register_new_companion_sprite, preview_companion_sprite_binding
        if 'monsterPreview' in command_payload_value:
            from .sprite_sheet_editor import preview_monster_sprite
            return preview_monster_sprite(command_payload_value)
        if 'companionPreview' in command_payload_value:
            return preview_companion_sprite_binding(command_payload_value)
        return (register_new_companion_sprite(command_payload_value) if 'companion' in command_payload_value
                else register_new_monster_sprite(command_payload_value))
    if operation_command_name == SHEET_LABEL_COMMAND:
        from .sheet_labels import save_label
        return save_label(command_payload_value)
    if operation_command_name == SHEET_UPDATE_COMMAND:
        from .sheet_update_receipts import execute_update
        return execute_update(command_payload_value)
    if operation_command_name in (SHEET_SEARCH_COMMAND,SHEET_IMAGE_COMMAND):
        from .sprite_sheet_editor import execute_sprite_asset_command
        return execute_sprite_asset_command(operation_command_name,command_payload_value)
    if operation_command_name == SHEET_AUTO_COMMAND:
        from .sprite_sheet_auto import execute_sprite_sheet_automatic
        return execute_sprite_sheet_automatic(command_payload_value)
    if operation_command_name == SHEET_EXPORT_COMMAND:
        from .sprite_sheet_editor import execute_sprite_sheet_export
        return execute_sprite_sheet_export(command_payload_value)
    if operation_command_name == SHEET_GIF_COMMAND:
        from .sprite_sheet_editor import execute_sprite_gif_export
        return execute_sprite_gif_export(command_payload_value)
    if operation_command_name in ANCHOR_COMMANDS:
        from .anchor_history import execute_anchor_history_command
        return execute_anchor_history_command(operation_command_name,command_payload_value)
    if operation_command_name in SPRITE_DOCUMENT_COMMANDS:
        from .sprite_editor import execute_sprite_editor_command
        return execute_sprite_editor_command(operation_command_name,command_payload_value)
    raise ValueError('지원하지 않는 편집 명령입니다.')

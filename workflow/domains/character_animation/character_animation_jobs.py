"""등록 스프라이트와 앵커의 편집 명령."""


def execute_animation_command(operation_command_name,command_payload_value):
    if operation_command_name in ('palette-reset-preview', 'palette-reset', 'palette-marker', 'palette-delete', 'palette-save', 'palette-history', 'palette-load', 'palette-resize'):
        from .palette_history import execute_palette_command
        return execute_palette_command(operation_command_name, command_payload_value)
    if operation_command_name == 'sheet-register':
        from .sprite_sheet_editor import register_new_monster_sprite, register_new_companion_sprite, preview_companion_sprite_binding
        if 'monsterPreview' in command_payload_value:
            from .sprite_sheet_editor import preview_monster_sprite
            return preview_monster_sprite(command_payload_value)
        if 'companionPreview' in command_payload_value:
            return preview_companion_sprite_binding(command_payload_value)
        return (register_new_companion_sprite(command_payload_value) if 'companion' in command_payload_value
                else register_new_monster_sprite(command_payload_value))
    if operation_command_name == 'sheet-label':
        from .sheet_labels import save_label
        return save_label(command_payload_value)
    if operation_command_name == 'sheet-update':
        from .sheet_update_receipts import execute_update
        return execute_update(command_payload_value)
    if operation_command_name in ('sheet-search','sheet-image'):
        from .sprite_sheet_editor import execute_sprite_asset_command
        return execute_sprite_asset_command(operation_command_name,command_payload_value)
    if operation_command_name == 'sheet-auto':
        from .sprite_sheet_auto import execute_sprite_sheet_automatic
        return execute_sprite_sheet_automatic(command_payload_value)
    if operation_command_name == 'sheet-export':
        from .sprite_sheet_editor import execute_sprite_sheet_export
        return execute_sprite_sheet_export(command_payload_value)
    if operation_command_name == 'sheet-gif':
        from .sprite_sheet_editor import execute_sprite_gif_export
        return execute_sprite_gif_export(command_payload_value)
    if operation_command_name in ('anchor-save','anchor-history','anchor-load','anchor-history-reset'):
        from .anchor_history import execute_anchor_history_command
        return execute_anchor_history_command(operation_command_name,command_payload_value)
    if operation_command_name in ('sprite-source','sprite-save','sprite-load','sprite-history','sprite-history-reset','sprite-history-delete'):
        from .sprite_editor import execute_sprite_editor_command
        return execute_sprite_editor_command(operation_command_name,command_payload_value)
    raise ValueError('지원하지 않는 편집 명령입니다.')

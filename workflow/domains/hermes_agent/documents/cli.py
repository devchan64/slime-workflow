"""작가 에이전트의 설정·학습·작성·중복 검토 명령."""
from .document_fields import (
    DESIGN_DATA_ROOT_FIELD,
    DOCUMENT_ROOT_FIELD,
    LORE_DOCUMENT_ROOT_FIELD,
    STORY_DOCUMENT_ROOT_FIELD,
    SYSTEM_DOCUMENT_ROOT_FIELD,
)
from .job_contract import (
    DEDUPLICATE_MODE,
    LEARN_MODE,
    WRITE_MODE,
)
import argparse
import json
from pathlib import Path
from .documents import DEFAULT_WORKSPACE_CONFIG,load_workspace_config,save_yaml_document
from .jobs import create_writer_job,execute_writer_job
from .management import WriterAgentManager


CONFIGURE_COMMAND = 'configure'
SHOW_COMMAND = 'show'


def run_writer_command():
    current_argument_parser=argparse.ArgumentParser(description=__doc__)
    current_argument_parser.add_argument('--config',type=Path,default=DEFAULT_WORKSPACE_CONFIG)
    current_command_parsers=current_argument_parser.add_subparsers(dest='command_name',required=True)
    current_config_parser=current_command_parsers.add_parser(CONFIGURE_COMMAND)
    current_config_parser.add_argument('--document-root',type=Path,required=True)
    current_config_parser.add_argument('--design-data-root', type=Path, help='읽기 전용 서버 설계 YAML 폴더')
    current_config_parser.add_argument('--story-document-root', type=Path, help='기존 스토리 원고 편집에 사용할 세계관 저장소')
    current_config_parser.add_argument('--lore-document-root', type=Path, help='읽기 전용 세계관 문서 저장소')
    current_config_parser.add_argument('--system-document-root', type=Path, help='읽기 전용 시스템 문서 저장소')
    current_config_parser.add_argument('--state-root',type=Path,required=True)
    current_config_parser.add_argument('--write-root',action='append',required=True)
    current_config_parser.add_argument('--exclude-root',action='append',default=[])
    current_config_parser.add_argument('--catalog-path',default=None)
    current_config_parser.add_argument('--protect-path',action='append',default=[])
    for current_command_name in (LEARN_MODE,WRITE_MODE,DEDUPLICATE_MODE):
        current_job_parser=current_command_parsers.add_parser(current_command_name)
        current_job_parser.add_argument('--prompt',default='')
    current_show_parser=current_command_parsers.add_parser(SHOW_COMMAND)
    current_show_parser.add_argument('--job-id',required=True)
    current_argument_values=current_argument_parser.parse_args()
    if current_argument_values.command_name==CONFIGURE_COMMAND:
        if current_argument_values.config.exists():raise ValueError('기존 설정은 자동 덮어쓰지 않습니다.')
        current_config_values={'schema_version':1,'catalog_path':current_argument_values.catalog_path,DOCUMENT_ROOT_FIELD:str(current_argument_values.document_root.resolve()),'state_root':str(current_argument_values.state_root.resolve()),'write_roots':current_argument_values.write_root,'excluded_roots':current_argument_values.exclude_root,'protected_paths':current_argument_values.protect_path}
        if current_argument_values.design_data_root:
            current_config_values[DESIGN_DATA_ROOT_FIELD] = str(current_argument_values.design_data_root.resolve())
        if current_argument_values.story_document_root:
            current_config_values[STORY_DOCUMENT_ROOT_FIELD] = str(current_argument_values.story_document_root.resolve())
        if current_argument_values.lore_document_root:
            current_config_values[LORE_DOCUMENT_ROOT_FIELD] = str(current_argument_values.lore_document_root.resolve())
        if current_argument_values.system_document_root:
            current_config_values[SYSTEM_DOCUMENT_ROOT_FIELD] = str(current_argument_values.system_document_root.resolve())
        save_yaml_document(current_argument_values.config,current_config_values)
        try:load_workspace_config(current_argument_values.config)
        except Exception:
            current_argument_values.config.unlink()
            raise
        print(current_argument_values.config)
        return
    if current_argument_values.command_name==SHOW_COMMAND:
        print(json.dumps(WriterAgentManager(current_argument_values.config).read_writer_detail(current_argument_values.job_id),ensure_ascii=False,indent=2))
        return
    current_config_values=load_workspace_config(current_argument_values.config)
    current_job_identifier=create_writer_job(current_config_values,{'mode':current_argument_values.command_name,'prompt':current_argument_values.prompt})
    print(f'작업 ID: {current_job_identifier}',flush=True)
    execute_writer_job(current_argument_values.config,current_job_identifier)

if __name__=='__main__':run_writer_command()

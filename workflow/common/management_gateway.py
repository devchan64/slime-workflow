"""GUI·CLI의 활성 서비스 명령 계약과 HTTP 게이트웨이. 셸 명령을 실행하지 않는다."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import argparse
from datetime import datetime
import os
from workflow.common import story_review_log
from workflow.common.management_environment import DEFAULT_GATEWAY_ADDRESS, validate_loopback_request_host
import base64
import time
import io
import json
import math
import re
import urllib.error
import urllib.request
from email.message import Message
from urllib.parse import urlsplit, parse_qs

from workflow.domains.hermes_agent.independent_commands import INDEPENDENT_RUNTIME_COMMANDS
from workflow.common.management_transport import MANAGEMENT_COMMAND_PATH, MAXIMUM_GATEWAY_BODY_BYTES

COMMAND_ENVELOPE_FIELDS = frozenset({'service', 'command', 'payload'})
REPLACED_BODY_HEADERS = frozenset({'content-type', 'content-length'})
CLIENT_DISCONNECT_ERRORS = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)
MANAGEMENT_JSON_TYPE = 'application/json'
MAX_ERROR_RESPONSE_BYTES = 16_000
JOB_ID_PLACEHOLDER = '{id}'
DEFAULT_JOB_ID_PATTERN = r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}'
SERVICE_JOB_ID_PATTERNS = {'anny': r'[a-f0-9]{8}'}
GENERATION_COMMAND_NAME = 'generate'
PREPARATION_COMMAND_NAME = 'prepare'
HISTORY_COMMAND_NAME = 'history'
HISTORY_PAGE_FIELD = 'page'

MANAGEMENT_SERVICE_ROUTES = {'character-animation': '/character-animation'}
MANAGEMENT_COMMAND_ROUTES = {'anchor-history-reset':('POST','/anchor/history/reset'),'anchor-save':('POST','/anchor/save'),'anchor-history':('POST','/anchor/history'),'anchor-load':('POST','/anchor/load'),'history-delete':('POST','/history/{id}/delete'),'pause':('POST','/pause'),'resume':('POST','/resume'),'sprite-source':('POST','/sprite/source'),'sprite-save':('POST','/sprite/save'),'sprite-load':('POST','/sprite/load'),'sprite-history':('POST','/sprite/history'),'sprite-history-reset':('POST','/sprite/history/reset'),'sprite-history-delete':('POST','/sprite/history/delete'),'record-alpha-vnccs':('POST','/alpha/vnccs/record'),'catalog':('GET','/catalog'),'generate':('POST','/jobs'),'queue':('POST','/jobs'),'prepare':('POST','/jobs'),'status':('GET','/jobs/{id}'),'logs':('GET','/jobs/{id}/worker.log'),'history':('GET','/history'),'active':('GET','/active'),'model-status':('GET','/model-status'),'cancel':('POST','/cancel'),'history-reset':('POST','/history/reset')}
MANAGEMENT_SERVICE_COMMANDS = {'character-animation': ('anchor-save',
                         'anchor-history',
                         'anchor-load',
                         'anchor-history-reset',
                         'sprite-source',
                         'sprite-save',
                         'sprite-load',
                         'sprite-history',
                         'sprite-history-reset',
                         'sprite-history-delete')}


MANAGEMENT_SERVICE_ROUTES['model-downloads']='/model-downloads'
MANAGEMENT_SERVICE_COMMANDS['model-downloads']=('download-status','download-inventory','download-observe','catalog-overview','backup-models','backup-compare','backup-metadata','backup-sync','backup-resume','backup-verify','backup-verify-status','backup-verify-history')
MANAGEMENT_SERVICE_ROUTES['hermes-model'] = '/hermes-model'
MANAGEMENT_SERVICE_COMMANDS['hermes-model'] = ('model-status', 'prepare')
MANAGEMENT_SERVICE_ROUTES['animationgpt'] = '/animationgpt'
MANAGEMENT_SERVICE_COMMANDS['animationgpt'] = ('model-status', 'prepare')
MANAGEMENT_SERVICE_ROUTES['minimax-h3-int8-encoder'] = '/minimax-h3-int8-encoder'
MANAGEMENT_SERVICE_COMMANDS['minimax-h3-int8-encoder'] = ('model-status', 'prepare')
MANAGEMENT_SERVICE_ROUTES['minimax-h3-ref2va-licenses'] = '/minimax-h3-ref2va-licenses'
MANAGEMENT_SERVICE_COMMANDS['minimax-h3-ref2va-licenses'] = ('model-status', 'prepare')
MANAGEMENT_SERVICE_ROUTES['minimax-h3-image-licenses'] = '/minimax-h3-image-licenses'
MANAGEMENT_SERVICE_COMMANDS['minimax-h3-image-licenses'] = ('model-status', 'prepare')
MANAGEMENT_SERVICE_ROUTES['minimax-h3-i2v-licenses'] = '/minimax-h3-i2v-licenses'
MANAGEMENT_SERVICE_COMMANDS['minimax-h3-i2v-licenses'] = ('model-status', 'prepare')
LICENSE_ONLY_SERVICES = ('minimax-h3-ref2va-licenses', 'minimax-h3-image-licenses', 'minimax-h3-i2v-licenses')
VIDEO_GENERATION_COMMANDS = ('history-delete', 'generate', 'status', 'logs', 'history', 'active', 'model-status', 'cancel', 'history-reset')
MANAGEMENT_SERVICE_ROUTES['minimax-h3-i2v'] = '/minimax-h3-i2v'
MANAGEMENT_SERVICE_COMMANDS['minimax-h3-i2v'] = VIDEO_GENERATION_COMMANDS
MANAGEMENT_SERVICE_ROUTES['minimax-h3-ref2va'] = '/minimax-h3-ref2va'
MANAGEMENT_SERVICE_COMMANDS['minimax-h3-ref2va'] = VIDEO_GENERATION_COMMANDS
MANAGEMENT_COMMAND_ROUTES.update({'building-review-send': ('POST', '/building-review/send'), 'building-review-read': ('POST', '/building-review/read')})
MANAGEMENT_SERVICE_ROUTES['minimax-h3-image'] = '/minimax-h3-image'
MANAGEMENT_SERVICE_COMMANDS['minimax-h3-image'] = ('building-review-send', 'building-review-read', 'history-delete', 'generate', 'preview', 'status', 'logs', 'history', 'active', 'model-status', 'cancel', 'history-reset', 'prioritize')
MANAGEMENT_COMMAND_ROUTES['preview'] = ('POST', '/preview')
MANAGEMENT_COMMAND_ROUTES['download-observe']=('GET','/observe')
MANAGEMENT_COMMAND_ROUTES['download-status']=('GET','/status')
MANAGEMENT_COMMAND_ROUTES['download-inventory']=('GET','/inventory')
MANAGEMENT_COMMAND_ROUTES['catalog-overview']=('GET','/catalog/overview')
MANAGEMENT_COMMAND_ROUTES['backup-models']=('GET','/backup/models')
MANAGEMENT_COMMAND_ROUTES['backup-compare']=('POST','/backup/compare')
MANAGEMENT_COMMAND_ROUTES['backup-metadata']=('POST','/backup/metadata')
MANAGEMENT_COMMAND_ROUTES['backup-sync']=('POST','/backup/sync')
MANAGEMENT_COMMAND_ROUTES['backup-resume']=('POST','/backup/resume')
MANAGEMENT_COMMAND_ROUTES['backup-verify']=('POST','/backup/verify')
MANAGEMENT_COMMAND_ROUTES['backup-verify-status']=('POST','/backup/verify/status')
MANAGEMENT_COMMAND_ROUTES['backup-verify-history']=('GET','/backup/verify/history')

MANAGEMENT_SERVICE_ROUTES['lightx2v-runtime']='/lightx2v-runtime'
MANAGEMENT_SERVICE_COMMANDS['lightx2v-runtime']=('model-status','prepare')
MANAGEMENT_SERVICE_ROUTES['dwpose']='/dwpose'
MANAGEMENT_SERVICE_COMMANDS['dwpose']=('history-delete','resume','generate','prepare','status','logs','history','active','model-status','cancel','history-reset')
MANAGEMENT_SERVICE_ROUTES['kimodo']='/kimodo'
MANAGEMENT_SERVICE_COMMANDS['kimodo']=('history-delete','resume','generate','status','logs','history','active','model-status','cancel','history-reset')
MANAGEMENT_SERVICE_COMMANDS['kimodo'] += ('prepare','keyframe-source-review','keyframe-save-reviewed','keyframe-save','keyframe-list','keyframe-preview','keyframe-replace','keyframe-retire')
MANAGEMENT_SERVICE_COMMANDS['kimodo'] += ('migraphx-build', 'migraphx-build-status', 'migraphx-build-observe')
MANAGEMENT_SERVICE_COMMANDS['kimodo'] += ('active-observe',)
MANAGEMENT_COMMAND_ROUTES['active-observe']=('GET','/active-observe')
MANAGEMENT_COMMAND_ROUTES.update({'migraphx-build': ('POST', '/migraphx-build'), 'migraphx-build-status': ('GET', '/migraphx-build-status'), 'migraphx-build-observe': ('GET', '/migraphx-build-observe')})
MANAGEMENT_COMMAND_ROUTES['keyframe-source-review'] = ('POST','/keyframes/source-review')
MANAGEMENT_COMMAND_ROUTES['keyframe-save-reviewed'] = ('POST','/keyframes/save-reviewed')
MANAGEMENT_COMMAND_ROUTES['keyframe-save'] = ('POST','/keyframes/save')
MANAGEMENT_COMMAND_ROUTES['keyframe-list'] = ('POST','/keyframes/list')
MANAGEMENT_COMMAND_ROUTES['keyframe-preview'] = ('POST','/keyframes/preview')
MANAGEMENT_COMMAND_ROUTES['keyframe-replace'] = ('POST','/keyframes/replace')
MANAGEMENT_COMMAND_ROUTES['keyframe-retire'] = ('POST','/keyframes/retire')

MANAGEMENT_COMMAND_ROUTES['sheet-auto'] = ('POST', '/sheet/auto')
MANAGEMENT_COMMAND_ROUTES['sheet-export'] = ('POST', '/sheet/export')
MANAGEMENT_COMMAND_ROUTES['sheet-gif'] = ('POST', '/sheet/gif')
SPRITE_PALETTE_HELP = {
    'palette-reset-preview': '팔레트 전체 이력 삭제 대상 및 제외 건수 조회',
    'palette-reset': '조회한 팔레트 이력 전체 영구 삭제 (action=reset, expected_jobs 필요)',
    'palette-marker': '선택한 팔레트 이력의 별표 설정 또는 해제',
    'palette-delete': '선택한 팔레트 이력 한 건을 영구 삭제',
    'palette-resize': '이력 id 또는 투명 png와 목표 프레임 width·height, optimize·cleanup JSON',
    'palette-save': '원본 source, 축소 전 before, 결과 result의 PNG Base64와 settings를 담은 JSON',
    'palette-history': '스프라이트 팔레트 생성 이력 조회용 빈 JSON 객체 {}',
    'palette-load': '이력 id와 image(source, before, result 중 하나)를 담은 JSON',
}
SPRITE_PALETTE_COMMANDS = tuple(SPRITE_PALETTE_HELP)
MANAGEMENT_SERVICE_COMMANDS['character-animation'] += SPRITE_PALETTE_COMMANDS
for palette_command_name in SPRITE_PALETTE_COMMANDS:
    MANAGEMENT_COMMAND_ROUTES[palette_command_name] = ('POST', '/' + palette_command_name.replace('-', '/'))
MANAGEMENT_SERVICE_COMMANDS['character-animation'] += ('sheet-auto','sheet-export','sheet-gif','sheet-search','sheet-label','sheet-image','sheet-update','sheet-register')
MANAGEMENT_COMMAND_ROUTES['sheet-register'] = ('POST', '/sheet/register')
MANAGEMENT_COMMAND_ROUTES['sheet-label'] = ('POST', '/sheet/label')
MANAGEMENT_COMMAND_ROUTES.update({'sheet-update':('POST','/sheet/update'),'sheet-search':('POST','/sheet/search'),'sheet-image':('POST','/sheet/image')})

WRITER_PAYLOAD_COMMAND_NAMES = ('writer-design-references', 'writer-story-membership-proposal', 'writer-story-apply', 'writer-story-body-proposal', 'writer-story-scene', 'writer-index-status', 'writer-search-paths', 'writer-material-page', 'writer-detail', 'writer-submit', 'writer-submit-bound', 'writer-apply', 'writer-history', 'writer-history-observe', 'writer-delete', 'writer-cancel')
TRANSLATION_PAYLOAD_COMMAND_NAMES = ('translation-submit', 'translation-status', 'translation-cancel', 'translation-history', 'translation-rag')
HERMES_PAYLOAD_COMMAND_NAMES = ('hermes-image-proposal', 'hermes-workflow-list', 'hermes-workflow-catalog', 'hermes-workflow-review', 'hermes-workflow-register', 'hermes-workflow-view', 'hermes-workflow-cancel', 'hermes-workflow-select', 'hermes-workflow-retry', 'hermes-workflow-draft-read', 'hermes-workflow-draft-save', 'hermes-form-list', 'hermes-form-read', 'hermes-form-save', 'hermes-workflow-image-preview', 'hermes-workflow-audio-preview', 'hermes-anchor-history-observe', 'hermes-generator-reservation-recover', 'hermes-generator-reservation-receipt', 'hermes-generator-reservation-inspect', 'hermes-submit', 'hermes-detail', 'hermes-history', 'hermes-diff', 'hermes-cancel', 'hermes-session-archived', 'hermes-session-read', 'hermes-session-list', 'hermes-unified-queue-observe', 'hermes-session-withdraw-unsubmitted', 'hermes-session-view', 'hermes-management-status', 'hermes-priority-preview', 'hermes-priority-submit', 'hermes-priority-receipt', 'hermes-service-receipt', 'hermes-capture-status', 'hermes-capture-proposal', 'hermes-expression-catalog', 'hermes-model-inventory', 'hermes-model-download-status', 'hermes-combat-review', 'hermes-content-database-status', 'hermes-map-database-receipt', 'hermes-kimodo-build-status', 'hermes-model-readiness', 'hermes-model-prepare', 'hermes-model-prepare-status', 'hermes-model-prepare-history', 'hermes-billboard-catalog', 'hermes-billboard-proposal', 'hermes-billboard-load', 'hermes-billboard-preview', 'hermes-billboard-save', 'hermes-billboard-receipt', 'hermes-billboard-history', 'hermes-building-catalog', 'hermes-building-preview', 'hermes-building-save', 'hermes-building-receipt', 'hermes-sprite-pending-status', 'hermes-sprite-clip-playback', 'hermes-sprite-playback', 'hermes-sprite-proposal', 'hermes-sprite-preview', 'hermes-sprite-save', 'hermes-sprite-receipt', 'hermes-sprite-catalog', 'hermes-sprite-detail', 'hermes-effect-catalog', 'hermes-effect-detail', 'hermes-effect-proposal', 'hermes-effect-preview', 'hermes-effect-save', 'hermes-effect-receipt', 'hermes-effect-register-preview', 'hermes-effect-register', 'hermes-effect-register-receipt', 'hermes-waypoint-preview', 'hermes-waypoint-replace', 'hermes-waypoint-receipt', 'hermes-world-map', 'hermes-field-load', 'hermes-field-region', 'hermes-field-preview', 'hermes-field-save', 'hermes-field-receipt', 'hermes-field-history', 'hermes-city-load', 'hermes-city-preview', 'hermes-city-save', 'hermes-city-receipt', 'hermes-city-history', 'hermes-service-registration', 'hermes-delegate-writer', 'hermes-writer-proposal', 'hermes-writer-index-status', 'hermes-writer-search-paths', 'hermes-writer-status', 'hermes-writer-history', 'hermes-writer-cancel', 'hermes-writer-reservation-preview', 'hermes-writer-reservation-recover', 'hermes-writer-reservation-receipt', 'hermes-writer-apply', 'hermes-writer-apply-status', 'hermes-writer-apply-history', 'hermes-delegate-translation', 'hermes-translation-proposal', 'hermes-translation-evidence', 'hermes-translation-status', 'hermes-translation-history', 'hermes-translation-cancel', 'hermes-delegate-video', 'hermes-video-proposal', 'hermes-video-status', 'hermes-video-history', 'hermes-video-cancel', 'hermes-delegate-audio', 'hermes-audio-proposal', 'hermes-audio-status', 'hermes-audio-history', 'hermes-audio-source-history', 'hermes-generator-source-history', 'hermes-audio-cancel', 'hermes-delegate-kimodo', 'hermes-kimodo-proposal', 'hermes-kimodo-keyframes', 'hermes-kimodo-keyframe-preview', 'hermes-kimodo-keyframe-validate', 'hermes-field-proposal', 'hermes-delegation-status', 'hermes-delegation-cancel', 'hermes-delegation-job-status', 'hermes-delegation-history', 'hermes-capabilities')
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-relation-list','hermes-relation-approve','hermes-relation-reject','hermes-relation-retry','hermes-design-references', 'hermes-story-membership-proposal','hermes-story-body-proposal', 'hermes-story-apply', 'hermes-story-scene', 'hermes-writer-job-search-paths','hermes-writer-job-review','hermes-writer-job-material',)
HERMES_PAYLOAD_COMMAND_NAMES += story_review_log.COMMANDS
HERMES_PAYLOAD_COMMAND_NAMES += INDEPENDENT_RUNTIME_COMMANDS
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-chat-queue-update', 'hermes-live-instruction-recover')
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-audio-source-status',)
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-video-source-status','hermes-image-source-status','hermes-kimodo-source-frame',)
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-kimodo-keyframe-source-review','hermes-kimodo-keyframe-save','hermes-kimodo-keyframe-receipt',)
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-city-source',)
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-city-proposal','hermes-building-proposal')
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-audio-resume-preview','hermes-audio-resume-submit','hermes-audio-resume-receipt')
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-translation-resume-preview','hermes-translation-resume-submit','hermes-translation-resume-receipt')
from workflow.domains.agent_hub.service import HUB_COMMANDS
AGENT_HUB_COMMAND_NAMES = tuple('agent-hub-' + name.replace('_', '-') for name in HUB_COMMANDS)
STORY_WORKSPACE_COMMAND_NAMES = ('dialogue-workspace',)
MANAGEMENT_SERVICE_ROUTES['story-editor'] = '/story-editor'
MANAGEMENT_SERVICE_COMMANDS['story-editor'] = STORY_WORKSPACE_COMMAND_NAMES
MANAGEMENT_COMMAND_ROUTES['dialogue-workspace'] = ('POST', '/dialogue-workspace')
MANAGEMENT_SERVICE_ROUTES['agent-hub'] = '/agent-hub'
MANAGEMENT_SERVICE_COMMANDS['agent-hub'] = AGENT_HUB_COMMAND_NAMES
MANAGEMENT_COMMAND_ROUTES.update({name: ('POST', '/' + name) for name in AGENT_HUB_COMMAND_NAMES})
MANAGEMENT_SERVICE_ROUTES['hermes-agent'] = '/hermes-agent'
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-model-preparation-proposal',)
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-kimodo-resume-preview','hermes-kimodo-resume-submit','hermes-kimodo-resume-receipt','hermes-kimodo-resume-proposal')
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-cleanup-preview',)
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-video-resume-preview','hermes-video-resume-submit','hermes-video-resume-receipt','hermes-video-resume-proposal')
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-dflash-status','hermes-resident-dflash','hermes-resident-start','hermes-resident-status','hermes-resident-release','hermes-gpu-handoff-preview','hermes-gpu-handoff-approve','hermes-gpu-handoff-status','hermes-gpu-handoff-list','hermes-gpu-handoff-withdraw','hermes-gpu-handoff-writer-context','hermes-gpu-handoff-recover-release','hermes-gpu-handoff-recover-submission','hermes-gpu-handoff-recover-reload','hermes-gpu-handoff-cancel')
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-writer-proposal-submit','hermes-writer-proposal-receipt')
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-gpu-handoff-retry-reload',)
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-minimax-submit', 'hermes-minimax-report-status', 'hermes-minimax-report-retry')
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-minimax-form-prepare', 'hermes-minimax-form-create', 'hermes-minimax-form-list', 'hermes-minimax-form-read', 'hermes-minimax-form-save', 'hermes-minimax-form-update', 'hermes-minimax-form-submit')
HERMES_PAYLOAD_COMMAND_NAMES += ('hermes-tool-result', 'hermes-project-chat')
MANAGEMENT_SERVICE_COMMANDS['hermes-agent'] = HERMES_PAYLOAD_COMMAND_NAMES
# 로컬 파일을 읽고 유료 요청을 보내므로 HTTP 라우트에 노출하지 않는다.
MANAGEMENT_SERVICE_COMMANDS['openai-image'] = ('generate', 'status')
MANAGEMENT_COMMAND_ROUTES.update({current_command_name: ('POST', '/' + current_command_name) for current_command_name in HERMES_PAYLOAD_COMMAND_NAMES})
MANAGEMENT_SERVICE_ROUTES['prompt-translation'] = '/prompt-translation'
MANAGEMENT_SERVICE_COMMANDS['prompt-translation'] = (*TRANSLATION_PAYLOAD_COMMAND_NAMES, 'model-status', 'prepare', 'history', 'status', 'logs', 'cancel', 'resume', 'history-delete', 'history-reset')
MANAGEMENT_COMMAND_ROUTES.update({current_command_name: ('POST', '/' + current_command_name) for current_command_name in TRANSLATION_PAYLOAD_COMMAND_NAMES})
MANAGEMENT_SERVICE_ROUTES['writer-agent'] = '/writer-agent'
MANAGEMENT_SERVICE_COMMANDS['writer-agent'] = ('writer-state', 'writer-token', 'model-status', 'prepare', *WRITER_PAYLOAD_COMMAND_NAMES)
MANAGEMENT_COMMAND_ROUTES.update({'writer-design-references': ('POST', '/api/design-references'), 'writer-story-membership-proposal': ('POST', '/api/story-membership-proposal'), 'writer-story-apply': ('POST', '/api/story-apply'), 'writer-story-body-proposal': ('POST', '/api/story-body-proposal'), 'writer-story-scene': ('POST', '/api/story-scene'), 'writer-index-status': ('POST', '/api/index-status'), 'writer-state': ('GET', '/api/state'), 'writer-token': ('GET', '/api/token'), 'writer-search-paths': ('POST', '/api/search-paths'), 'writer-material-page': ('POST', '/api/material-page'), 'writer-detail': ('POST', '/api/detail'), 'writer-submit': ('POST', '/api/jobs'), 'writer-submit-bound': ('POST', '/api/jobs-bound'), 'writer-apply': ('POST', '/api/apply'), 'writer-history': ('POST', '/api/history'), 'writer-history-observe': ('POST', '/api/history/observe'), 'writer-delete': ('POST', '/api/history/delete'), 'writer-cancel': ('POST', '/api/cancel')})


from workflow.domains.game_admin.contracts import (
    GAME_ADMIN_SERVICE, LOCAL_RESTART_CONFIRMATION, REVIEW_ACCOUNT_FIELD,
    REVIEW_COMMAND_FIELDS as REVIEW_FIELDS, REVIEW_INTEGER_MINIMUMS,
    required_review_fields, validate as validate_review,
)
MANAGEMENT_SERVICE_ROUTES[GAME_ADMIN_SERVICE] = '/' + GAME_ADMIN_SERVICE
MANAGEMENT_SERVICE_COMMANDS[GAME_ADMIN_SERVICE] = tuple(REVIEW_FIELDS)
MANAGEMENT_COMMAND_ROUTES.update({name: ('POST', '/' + name) for name in REVIEW_FIELDS})

MANAGEMENT_SERVICE_ROUTES['map-assets']='/map-assets'
MANAGEMENT_SERVICE_COMMANDS['map-assets']=('resize','map-anchor-save','effect-list','effect-load','effect-save','effect-register','effect-register-check','effect-register-reviewed','effect-replace','asset-list','asset-register','asset-preview','asset-save','asset-save-reviewed','asset-crop-preview','asset-crop','asset-retire-preview','asset-retire','palette-editor','map-edit-load','map-edit-preview','map-edit-save','city-edit-load','city-edit-preview','city-edit-save','building-list','building-save','building-register','building-retire','building-replace-preview','building-replace','database-seed','database-status','database-sync','database-snapshot','database-restore')
MANAGEMENT_COMMAND_ROUTES.update({'building-list':('POST','/editor-building-list'),'building-save':('POST','/editor-building-save'),'building-register':('POST','/editor-building-register'),'building-retire':('POST','/editor-building-retire'),'building-replace-preview':('POST','/editor-building-replace-preview'),'building-replace':('POST','/editor-building-replace')})
MANAGEMENT_COMMAND_ROUTES.update({current_command_name:('POST','/'+current_command_name) for current_command_name in ('database-seed','database-status','database-sync','database-snapshot','database-restore')})
MANAGEMENT_COMMAND_ROUTES.update({current_command_name:('POST','/editor-'+current_command_name) for current_command_name in ('effect-list','effect-load','effect-save','effect-register','effect-register-check','effect-register-reviewed','effect-replace','palette-editor','map-edit-load','map-edit-preview','map-edit-save','city-edit-load','city-edit-preview','city-edit-save')})
MANAGEMENT_COMMAND_ROUTES.update({'asset-list':('POST','/editor-list'),'asset-preview':('POST','/editor-preview'),'asset-save':('POST','/editor-save'),'asset-save-reviewed':('POST','/editor-save-reviewed'),'asset-retire-preview':('POST','/editor-retire-preview'),'asset-retire':('POST','/editor-retire')})
MANAGEMENT_COMMAND_ROUTES['asset-register']=('POST','/editor-register')
MANAGEMENT_COMMAND_ROUTES['map-anchor-save']=('POST','/anchor-save')
MANAGEMENT_COMMAND_ROUTES.update({'asset-crop-preview':('POST','/editor-crop-preview'),'asset-crop':('POST','/editor-crop')})
MANAGEMENT_COMMAND_ROUTES['resize']=('POST','/resize')
MANAGEMENT_SERVICE_ROUTES['map-review']='/map-review'
MANAGEMENT_SERVICE_COMMANDS['map-review']=('capture',)
MANAGEMENT_COMMAND_ROUTES['capture']=('POST','/capture')


from generators.music.service_constants import AUDIO_SERVICE_NAMES, inspect_retired_audio_rejection
for current_service_name in AUDIO_SERVICE_NAMES:
    MANAGEMENT_SERVICE_ROUTES[current_service_name] = '/' + current_service_name
    MANAGEMENT_SERVICE_COMMANDS[current_service_name] = ('generate','prepare','status','logs','history','history-observe','active','model-status','cancel','resume','history-delete','history-reset')

for current_service_name in ('music-heartmula', 'sfx-dasheng-audiogen'):
    MANAGEMENT_SERVICE_COMMANDS[current_service_name] += ('download-model', 'download-model-status')
MANAGEMENT_COMMAND_ROUTES.update({'download-model': ('POST', '/model-download'), 'download-model-status': ('GET', '/model-download')})

MANAGEMENT_COMMAND_ROUTES['resume-reviewed'] = ('POST', '/resume/reviewed')
MANAGEMENT_SERVICE_COMMANDS['kimodo'] += ('resume-reviewed',)
MANAGEMENT_SERVICE_COMMANDS['minimax-h3-image'] += ('resume-preview','resume-reviewed')
for current_video_service in ('minimax-h3-i2v','minimax-h3-ref2va','dwpose'):
    MANAGEMENT_SERVICE_COMMANDS[current_video_service] += ('resume-reviewed',)
MANAGEMENT_COMMAND_ROUTES['resume-preview'] = ('POST', '/resume/preview')
for current_service_name in ('minimax-h3-i2v','minimax-h3-ref2va','music-heartmula','sfx-dasheng-audiogen','prompt-translation','kimodo','dwpose'):
    MANAGEMENT_SERVICE_COMMANDS[current_service_name] += ('resume-preview',)

MANAGEMENT_COMMAND_ROUTES['history-observe'] = ('POST', '/history/observe')
MANAGEMENT_COMMAND_ROUTES['history-reset-preview'] = ('GET', '/history/reset-preview')
for current_service_name, current_command_names in tuple(MANAGEMENT_SERVICE_COMMANDS.items()):
    if 'history-reset' in current_command_names and current_service_name != 'character-animation':
        MANAGEMENT_SERVICE_COMMANDS[current_service_name] += ('history-reset-preview',)

MANAGEMENT_COMMAND_ROUTES['prioritize'] = ('POST', '/history/{id}/prioritize')
for current_service_name, current_command_names in tuple(MANAGEMENT_SERVICE_COMMANDS.items()):
    if 'resume' in current_command_names:
        MANAGEMENT_SERVICE_COMMANDS[current_service_name] += ('prioritize',)

MANAGEMENT_SERVICE_COMMANDS['music-heartmula'] = tuple(
    command for command in MANAGEMENT_SERVICE_COMMANDS['music-heartmula']
    if command != 'download-model-status' and not inspect_retired_audio_rejection('music-heartmula', command)
)

from workflow.common.source_history_catalog import SOURCE_HISTORY_GENERATOR_SERVICES
for current_service_name in SOURCE_HISTORY_GENERATOR_SERVICES:
    if current_service_name != 'writer-agent':
        MANAGEMENT_SERVICE_COMMANDS[current_service_name] += ('history-observe',)
MINIMAX_VIDEO_SERVICES = ('minimax-h3-i2v', 'minimax-h3-ref2va')
VIDEO_HISTORY_TAG_FIELD = 'history_tag'
for _minimax_video_service in MINIMAX_VIDEO_SERVICES:
    MANAGEMENT_SERVICE_COMMANDS[_minimax_video_service] += ('prioritize',)


RETIRED_GENERATOR_SERVICES = frozenset(['billboard-generator',
 'lightx2v-qwen-layered',
 'qwen-image-layered',
 'see-through',
 'building-generator',
 'character-review',
 'expression',
 'expression-lora',
 'floor-tile',
 'flux-billboard',
 'flux-building',
 'flux-character',
 'flux-expression',
 'flux-image',
 'flux-mannequin',
 'flux-prop',
 'flux-seamless',
 'flux-vegetation',
 'mannequin-generator',
 'momask',
 'music-magenta',
 'prop-generator',
 'qwen-21',
 'qwen-21-circular',
 'qwen-2511',
 'seamless-tile',
 'vegetation-generator',
 'wan21-i2v',
 'wan21-i2v-assets',
 'wan21-i2v-attack-lora',
 'wan21-t2v',
 'wan21-t2v-assets',
 'wan22-animate2',
 'wan22-animate2-lightx2v',
 'wan22-fighting-lora',
 'wan22-fun-control',
 'wan22-i2v',
 'wan22-i2v-assets',
 'wan22-vace',
 'wan22-vace-lightning',
 'wan22-vace-q8'])


RETIRED_HERMES_CHAT_COMMANDS = frozenset({
    'hermes-session-create', 'hermes-session-submit', 'hermes-session-queue-submit',
    'hermes-session-restore', 'hermes-session-delete', 'hermes-session-archive',
    'hermes-session-context-settings', 'hermes-session-context-compress',
    'hermes-chat-image-submit', 'hermes-chat-queue-edit', 'hermes-live-instruction',
})


def inspect_management_policy_rejection(service_command_name, operation_command_name):
    """게이트웨이의 명시적 차단 사유만 반환하며 서비스의 실행 가능성을 판정하지 않는다."""
    if service_command_name in AUDIO_SERVICE_NAMES:
        return inspect_retired_audio_rejection(service_command_name, operation_command_name)
    if service_command_name == 'hermes-agent' and operation_command_name in RETIRED_HERMES_CHAT_COMMANDS:
        return '기존 SLIME 대화는 종료되었습니다. ws_slime Desktop 공유 대화를 사용하세요.'
    if service_command_name == 'hermes-agent' and isinstance(operation_command_name, str) and (
        operation_command_name == 'hermes-character-source-status'
        or operation_command_name.startswith(('hermes-flux-', 'hermes-delegate-flux-', 'hermes-video-form-'))
    ):
        return '폐기된 생성기의 Hermes 명령입니다.'
    if service_command_name in RETIRED_GENERATOR_SERVICES:
        return '폐기된 생성기입니다. 이력과 모델 명령도 지원하지 않습니다.'
    if service_command_name=='map-assets' and operation_command_name=='database-restore':
        return '폐기된 파일 스냅샷 복구는 지원하지 않습니다. 에셋 원본과 현재 콘텐츠 DB 상태를 확인하세요.'
    if service_command_name == 'anny':
        return 'ANNY 속성 렌더러·모델·결과는 폐기되었습니다.'
    if service_command_name == 'anny-landmarks':
        return 'ANNY 해부학 기준점 페이지와 기능은 폐기되었습니다.'
    if service_command_name == 'animation-separation':
        return '캐릭터 레퍼런스 복장 분리 생성기와 이력은 폐기되었습니다.'
    if service_command_name == 'outfit-transfer':
        return '복장 착용 생성기와 이력은 폐기되었습니다.'
    if service_command_name == 'pose-transfer':
        return '포즈 변환 생성기·모델·결과는 폐기되었습니다.'
    if service_command_name == 'wan22-animate':
        return 'Wan2.2 Animate 모델·생성기·결과는 폐기되었습니다.'
    if service_command_name == 'hy-motion':
        return 'HY-Motion 모델·생성기·결과는 폐기되었습니다. Kimodo를 사용하세요.'
    return None


def reject_retired_hermes_target(command, payload):
    reason = inspect_management_policy_rejection('hermes-agent', command)
    if reason:
        raise ValueError(reason)
    target = payload.get('service') if isinstance(payload, dict) else None
    if isinstance(target, str) and target in RETIRED_GENERATOR_SERVICES:
        raise ValueError('폐기된 생성기의 명령을 지원하지 않습니다.')


def _validate_management_request(service_command_name, operation_command_name, command_payload_value) -> None:
    """공통 정책을 먼저 적용해 폐기된 명령의 구체적인 거절 사유를 보존한다."""
    if service_command_name == 'openai-image':
        raise ValueError('OpenAI 이미지는 호스트 CLI 전용이며 HTTP에서 실행할 수 없습니다.')
    policy_rejection_reason = inspect_management_policy_rejection(service_command_name, operation_command_name)
    if policy_rejection_reason:
        raise ValueError(policy_rejection_reason)
    registered_service_commands = MANAGEMENT_SERVICE_COMMANDS.get(service_command_name, ())
    if operation_command_name not in registered_service_commands:
        raise ValueError('지원하지 않는 관리 명령')
    if not isinstance(command_payload_value, dict):
        raise ValueError('명령 입력은 JSON 객체여야 합니다.')


def resolve_management_command(service_command_name, operation_command_name, command_payload_value):
    """GUI와 CLI에 같은 입력 검사를 적용하고 실행할 HTTP 메서드와 경로를 결정한다."""
    _validate_management_request(service_command_name, operation_command_name, command_payload_value)
    if service_command_name == GAME_ADMIN_SERVICE:
        validate_review(operation_command_name, command_payload_value)
    if service_command_name == 'hermes-agent':
        reject_retired_hermes_target(operation_command_name, command_payload_value)
    if service_command_name in LICENSE_ONLY_SERVICES and ((operation_command_name == 'prepare' and command_payload_value != {'action': 'prepare'}) or (operation_command_name == 'model-status' and command_payload_value)):
        raise ValueError('라이선스 문서 상태 조회에는 입력이 없으며 준비에는 action=prepare만 허용합니다.')
    if service_command_name == 'kimodo' and operation_command_name == 'active-observe' and command_payload_value:
        raise ValueError('Kimodo 기록 관측은 입력을 받지 않습니다.')
    if operation_command_name in ('migraphx-build', 'migraphx-build-status', 'migraphx-build-observe') and command_payload_value:
        raise ValueError('MIGraphX 빌드 명령은 입력 필드를 받지 않습니다.')
    if operation_command_name in ('history-reset-preview','writer-state','writer-token','download-status','download-inventory','download-observe','download-model','download-model-status') and command_payload_value:
        raise ValueError('초기화 미리보기는 입력 필드를 받지 않습니다.')
    if service_command_name == 'model-downloads' and operation_command_name in ('backup-models', 'catalog-overview') and command_payload_value:
        raise ValueError('모델 목록에는 입력을 전달할 수 없습니다.')
    if service_command_name == 'model-downloads' and operation_command_name in ('backup-compare', 'backup-metadata'):
        allowed = ({'model'}, {'model', 'target'}) if operation_command_name == 'backup-compare' else ({'model'},)
        if set(command_payload_value) not in allowed or not isinstance(command_payload_value['model'], str) or command_payload_value.get('target', 'canonical') not in ('canonical', 'latest_snapshot', 'legacy'):
            raise ValueError('비교할 모델 이름을 입력하세요.')
    if service_command_name == 'model-downloads' and operation_command_name in ('backup-verify', 'backup-sync'):
        allowed = {'model', 'target', 'request_id'} if operation_command_name == 'backup-verify' else {'model', 'request_id'}
        if (not set(command_payload_value) <= allowed or 'model' not in command_payload_value
                or not isinstance(command_payload_value['model'], str)
                or command_payload_value.get('target', 'canonical') not in ('canonical', 'latest_snapshot', 'snapshot_manifest', 'legacy')
                or ('request_id' in command_payload_value and not isinstance(command_payload_value['request_id'], str))):
            raise ValueError('검증할 모델 이름을 입력하세요.')
    if service_command_name == 'model-downloads' and operation_command_name in ('backup-verify-status', 'backup-resume'):
        if set(command_payload_value) != {'job_id'} or not isinstance(command_payload_value['job_id'], str):
            raise ValueError('검증 작업 ID를 입력하세요.')
    if service_command_name == 'model-downloads' and operation_command_name == 'backup-verify-history' and command_payload_value:
        raise ValueError('검증 이력에는 입력을 전달할 수 없습니다.')
    if service_command_name in ('lightx2v-runtime', 'minimax-h3-int8-encoder', 'writer-agent', 'prompt-translation', 'hermes-model', 'animationgpt', 'dwpose') and operation_command_name == 'prepare' and command_payload_value != {'action': 'prepare'}:
        raise ValueError('모델 준비에는 action=prepare만 허용합니다.')
    if service_command_name in ('lightx2v-runtime', 'minimax-h3-int8-encoder', 'hermes-model', 'animationgpt') and operation_command_name == 'model-status' and command_payload_value:
        raise ValueError('모델 상태 조회에는 입력을 전달할 수 없습니다.')
    request_method_value, request_suffix_value = MANAGEMENT_COMMAND_ROUTES[operation_command_name]
    if JOB_ID_PLACEHOLDER in request_suffix_value:
        generation_job_identifier = command_payload_value.get('id', '')
        job_identifier_pattern = SERVICE_JOB_ID_PATTERNS.get(service_command_name, DEFAULT_JOB_ID_PATTERN)
        if not isinstance(generation_job_identifier, str) or not re.fullmatch(job_identifier_pattern, generation_job_identifier):
            raise ValueError('생성 ID 형식 오류')
        request_suffix_value = request_suffix_value.format(id=generation_job_identifier)
    if operation_command_name == HISTORY_COMMAND_NAME and HISTORY_PAGE_FIELD in command_payload_value:
        requested_history_page = max(1, int(command_payload_value[HISTORY_PAGE_FIELD]))
        request_suffix_value += f'?{HISTORY_PAGE_FIELD}={requested_history_page}'
    return request_method_value, MANAGEMENT_SERVICE_ROUTES[service_command_name] + request_suffix_value


def _match_management_route(service_command_name: str, registered_route_template: str, request_route_suffix: str) -> dict | None:
    """경로가 다르면 None, 고정 경로가 일치하면 빈 사전, 작업 경로가 일치하면 ID를 반환한다."""
    if JOB_ID_PLACEHOLDER not in registered_route_template:
        return {} if registered_route_template == request_route_suffix else None

    job_identifier_pattern = SERVICE_JOB_ID_PATTERNS.get(service_command_name, DEFAULT_JOB_ID_PATTERN)
    registered_route_pattern = re.escape(registered_route_template).replace(
        re.escape(JOB_ID_PLACEHOLDER), f'(?P<id>{job_identifier_pattern})'
    )
    matched_route_fields = re.fullmatch(registered_route_pattern, request_route_suffix)
    return matched_route_fields.groupdict() if matched_route_fields else None


def identify_management_command(request_route_value, request_method_value, request_payload_value=None):
    """기존 HTTP 경로를 공용 명령으로 복원한다. 경로 ID와 첫 페이지 쿼리가 본문보다 우선한다."""
    request_url_parts = urlsplit(request_route_value)
    for service_command_name, service_route_prefix in MANAGEMENT_SERVICE_ROUTES.items():
        if not request_url_parts.path.startswith(service_route_prefix + '/'):
            continue
        request_route_suffix = request_url_parts.path[len(service_route_prefix):]
        for operation_command_name in MANAGEMENT_SERVICE_COMMANDS.get(service_command_name, ()):
            expected_method_value, registered_route_template = MANAGEMENT_COMMAND_ROUTES[operation_command_name]
            if expected_method_value != request_method_value:
                continue
            matched_route_fields = _match_management_route(service_command_name, registered_route_template, request_route_suffix)
            if matched_route_fields is None:
                continue

            command_payload_value = dict(request_payload_value or {})
            command_payload_value.update(matched_route_fields)
            # 생성과 모델 준비가 같은 POST 경로를 사용하는 서비스는 본문의 action으로 구분한다.
            if operation_command_name == GENERATION_COMMAND_NAME and command_payload_value.get('action') == PREPARATION_COMMAND_NAME:
                operation_command_name = PREPARATION_COMMAND_NAME
            if operation_command_name == HISTORY_COMMAND_NAME:
                history_page_values = parse_qs(request_url_parts.query).get(HISTORY_PAGE_FIELD)
                if history_page_values:
                    command_payload_value[HISTORY_PAGE_FIELD] = history_page_values[0]
            return service_command_name, operation_command_name, command_payload_value
    return None


class GatewayRequestAdapter:
    """기존 서비스가 명령 본문만 읽도록 요청을 재구성하고 응답 쓰기는 원래 핸들러에 맡긴다."""

    def __init__(self, original_request_handler, request_method_value, request_route_value, request_payload_value):
        self.original_request_handler = original_request_handler
        self.command = request_method_value
        self.path = request_route_value
        self.management_command_payload = request_payload_value

        request_body_bytes = b''
        if request_method_value == 'POST':
            request_body_bytes = json.dumps(request_payload_value, ensure_ascii=False, allow_nan=False).encode()
        self.rfile = io.BytesIO(request_body_bytes)

        # 통합 요청의 길이와 달라지므로 UTF-8로 변환한 본문을 기준으로 다시 계산한다.
        self.headers = Message()
        for request_header_name, request_header_value in original_request_handler.headers.items():
            if request_header_name.lower() not in REPLACED_BODY_HEADERS:
                self.headers[request_header_name] = request_header_value
        self.headers['Content-Type'] = MANAGEMENT_JSON_TYPE
        self.headers['Content-Length'] = str(len(request_body_bytes))

    def __getattr__(self, attribute_name_value):
        return getattr(self.original_request_handler, attribute_name_value)


def parse_management_request_json(current_request_text):
    """중복 필드와 비유한 숫자를 GUI·CLI 입력 경계에서 거절한다."""
    def collect_unique_request_fields(current_field_pairs):
        current_field_values = {}
        for current_field_name, current_field_value in current_field_pairs:
            if current_field_name in current_field_values:
                raise ValueError('중복 요청 필드')
            current_field_values[current_field_name] = current_field_value
        return current_field_values

    def reject_nonfinite_request_constant(current_constant_text):
        raise ValueError('유한한 JSON 숫자만 허용합니다: ' + current_constant_text)

    def parse_finite_request_float(current_number_text):
        current_number_value = float(current_number_text)
        if not math.isfinite(current_number_value):
            reject_nonfinite_request_constant(current_number_text)
        return current_number_value

    return json.loads(
        current_request_text,
        object_pairs_hook=collect_unique_request_fields,
        parse_constant=reject_nonfinite_request_constant,
        parse_float=parse_finite_request_float,
    )


def _read_management_payload(current_http_handler):
    """조회도 Host를 확인한다. POST는 출처·형식·길이 확인을 마친 뒤에만 본문을 읽는다."""
    expected_origin_value = validate_loopback_request_host(current_http_handler)
    if current_http_handler.command != 'POST':
        return {}

    current_request_headers = current_http_handler.headers
    request_media_type = current_request_headers.get('Content-Type', '').partition(';')[0]
    if current_request_headers.get('Origin') != expected_origin_value or request_media_type != MANAGEMENT_JSON_TYPE:
        raise ValueError('동일 출처 JSON 요청만 허용합니다.')
    request_body_length = int(current_request_headers.get('Content-Length', '0'))
    if not 1 <= request_body_length <= MAXIMUM_GATEWAY_BODY_BYTES:
        raise ValueError('요청 크기 오류')
    return parse_management_request_json(current_http_handler.rfile.read(request_body_length))


def _unpack_management_command(request_method_value, command_envelope_value):
    """통합 경로에서는 명령 세 필드만 받는다. payload의 내용은 서비스별 명령 검증에서 확인한다."""
    if (
        request_method_value != 'POST'
        or not isinstance(command_envelope_value, dict)
        or set(command_envelope_value) != COMMAND_ENVELOPE_FIELDS
    ):
        raise ValueError('service·command·payload 명령 형식이 필요합니다.')
    service_command_name = command_envelope_value['service']
    operation_command_name = command_envelope_value['command']
    if not isinstance(service_command_name, str) or not isinstance(operation_command_name, str):
        raise ValueError('명령 이름 오류')
    return service_command_name, operation_command_name, command_envelope_value['payload']


def _send_gateway_error(current_http_handler, gateway_error_value):
    response_payload_bytes = json.dumps({'error': str(gateway_error_value)}, ensure_ascii=False).encode()
    current_http_handler.send_response(400)
    current_http_handler.send_header('Content-Type', MANAGEMENT_JSON_TYPE + '; charset=utf-8')
    current_http_handler.send_header('Content-Length', str(len(response_payload_bytes)))
    current_http_handler.end_headers()
    current_http_handler.wfile.write(response_payload_bytes)


class ManagementCommandGateway:
    def __init__(self, service_handler_values):
        self.service_handler_values = service_handler_values

    def handle(self, current_http_handler) -> bool:
        """명령 경로를 처리하면 True를 반환한다. 다른 경로는 본문을 읽지 않고 다음 처리기로 넘긴다."""
        request_route_value = current_http_handler.path
        request_method_value = current_http_handler.command
        is_command_envelope = urlsplit(request_route_value).path == MANAGEMENT_COMMAND_PATH
        if not is_command_envelope and not identify_management_command(request_route_value, request_method_value):
            return False

        try:
            request_payload_value = _read_management_payload(current_http_handler)
            if is_command_envelope:
                management_command_parts = _unpack_management_command(request_method_value, request_payload_value)
            else:
                # 호환 경로는 POST 본문의 action까지 읽어야 생성과 준비를 구분할 수 있다.
                management_command_parts = identify_management_command(
                    request_route_value, request_method_value, request_payload_value
                )
            execute_management_command(
                *management_command_parts,
                gateway_request_handler=current_http_handler,
                service_handler_values=self.service_handler_values,
            )
        except CLIENT_DISCONNECT_ERRORS:
            # 서비스가 이미 응답을 쓰기 시작했을 수 있어 두 번째 응답을 보내지 않는다.
            return True
        except (ValueError, KeyError, TypeError, OSError) as gateway_error_value:
            try:
                _send_gateway_error(current_http_handler, gateway_error_value)
            except CLIENT_DISCONNECT_ERRORS:
                pass
        return True


MANAGEMENT_COMMAND_DESCRIPTIONS = {}

MANAGEMENT_COMMAND_DESCRIPTIONS['model-downloads']='공유 모델 다운로드와 Samba 백업 조회·비교·스냅샷 백업·검증 · JSON 입력은 --payload-file'
MANAGEMENT_COMMAND_DESCRIPTIONS['hermes-model']='Qwen3.8 27B IQ4_XS 모델 다운로드와 SHA-256 검증'
MANAGEMENT_COMMAND_DESCRIPTIONS['animationgpt']='AnimationGPT FP16·FLAN-T5 Base·제작자 가중치 준비와 SHA-256 검증'
MANAGEMENT_COMMAND_DESCRIPTIONS['minimax-h3-int8-encoder']='MiniMax 공유 INT8 인코더의 Samba 복원과 SHA-256 검증'
MANAGEMENT_COMMAND_DESCRIPTIONS['minimax-h3-image-licenses']='MiniMax H3 Image 공식 라이선스 문서 준비와 SHA-256 검증'
MANAGEMENT_COMMAND_DESCRIPTIONS['minimax-h3-ref2va-licenses']='MiniMax H3 Ref2VA 공식·Turbo 라이선스 문서 준비와 SHA-256 검증'
MANAGEMENT_COMMAND_DESCRIPTIONS['minimax-h3-i2v-licenses']='MiniMax H3 공유 VAE·Turbo 라이선스 문서 준비와 SHA-256 검증'
MANAGEMENT_COMMAND_DESCRIPTIONS['minimax-h3-i2v']='MiniMax H3 FL2VA · 첫 프레임 모드 · 8스텝 Turbo'
MANAGEMENT_COMMAND_DESCRIPTIONS['minimax-h3-ref2va']='MiniMax H3 Ref2VA · 참조 영상 기반 생성'
MANAGEMENT_COMMAND_DESCRIPTIONS['minimax-h3-image']='MiniMax H3 Image INT8 · 텍스트 이미지 생성 · 6스텝'
MANAGEMENT_COMMAND_DESCRIPTIONS['story-editor']='DEV 대사 초안 조회·저장 및 원장 가져오기·리비전 내보내기 · --payload-file'
MANAGEMENT_COMMAND_DESCRIPTIONS['agent-hub']='에이전트 협업 보드 및 CLI 대화 · --payload-file'
MANAGEMENT_COMMAND_DESCRIPTIONS['hermes-agent']='격리 Hermes 작업 접수·상태·이력·취소 --payload-file'
MANAGEMENT_COMMAND_DESCRIPTIONS['openai-image']='OpenAI 이미지 1장: 호스트 전용, 기본 무전송 사전 검증'
MANAGEMENT_COMMAND_DESCRIPTIONS['writer-agent']='작가 문서 학습·제안·조회·해시 확인 적용 · --payload-file · 기존 문서/기록 경로 유지'
MANAGEMENT_COMMAND_DESCRIPTIONS['prompt-translation']='한국어 프롬프트 번역 · 요청·상태·취소·이력 --payload-file'
MANAGEMENT_COMMAND_DESCRIPTIONS[GAME_ADMIN_SERVICE] = '로컬 검수 계정 상태·맵·체력·스토리·도주·프리셋과 개발 서비스 준비·재기동'
MANAGEMENT_COMMAND_DESCRIPTIONS['map-assets']='맵 PNG 축소·투명 여백 크롭(asset-crop-preview / asset-crop)·빌보드 속성·야외·도시 맵 편집 · map-edit-load / map-edit-preview / map-edit-save / city-edit-load / city-edit-preview / city-edit-save / asset-list(category: vegetation·herbaceous·large-trees·rocks-minerals·props) / asset-preview / asset-save / asset-retire-preview / asset-retire / building-list / building-save / building-register / building-retire / building-replace-preview / building-replace / database-seed / database-status / database-sync / database-restore(폐기) --payload-file'
MANAGEMENT_COMMAND_DESCRIPTIONS['map-review']='전체 맵 헤드리스 Chrome PNG 캡처 · --payload-file 설정'
for current_service_name in AUDIO_SERVICE_NAMES:
    MANAGEMENT_COMMAND_DESCRIPTIONS[current_service_name] = '음악생성 · 고정 로컬 모델 · ROCm GPU · WAV · 실측 검증 필요'

MANAGEMENT_COMMAND_DESCRIPTIONS['music-minimax']='MiniMax-Music3 · 공용 .venv · ROCm 음악 생성 및 모델 준비'
MANAGEMENT_COMMAND_DESCRIPTIONS['music-heartmula']='HeartMuLa 3B 음악 · 사용 중단 · 기존 이력 관리'
MANAGEMENT_COMMAND_DESCRIPTIONS['sfx-dasheng-audiogen']='효과음 생성 · Dasheng-AudioGen · ROCm GPU · 길이 자동 예측 · 16kHz mono WAV'


MANAGEMENT_COMMAND_DESCRIPTIONS['dwpose']='단일 832×480 PNG DWPose 추출 · ROCm MIGraphX · --payload-file'
MANAGEMENT_COMMAND_DESCRIPTIONS['kimodo']='Kimodo SOMA v1.2 · 비양자화 BF16 텍스트 인코더 · 원본 관절 모션·미리보기 · --payload-file'

MANAGEMENT_COMMAND_DESCRIPTIONS.update({
    'character-animation': '스프라이트 시트 및 앵커 편집',
    'lightx2v-runtime': 'LightX2V 추론 런타임',
})
MANAGEMENT_COMMAND_DESCRIPTIONS = {
    name: MANAGEMENT_COMMAND_DESCRIPTIONS[name] for name in MANAGEMENT_SERVICE_COMMANDS
}


WRITER_AGENT_SERVICE = 'writer-agent'
CHARACTER_ANIMATION_SERVICE = 'character-animation'
WORKER_LOGS_COMMAND = 'logs'
AGENT_HUB_SERVICE = 'agent-hub'
HUB_PEER_EDIT_COMMAND = 'agent-hub-delegate-peer-edit'
HUB_DEPTH_HEADER = 'X-Agent-Hub-Depth'
HUB_COMMAND_PREFIX = 'agent-hub-'
ANIMATIONGPT_MODEL_SERVICE = 'animationgpt'
HERMES_MODEL_SERVICE = 'hermes-model'
LIGHTX_RUNTIME_SERVICE = 'lightx2v-runtime'
PROMPT_TRANSLATION_SERVICE = 'prompt-translation'
MODEL_DOWNLOAD_SERVICE = 'model-downloads'
MINIMAX_ENCODER_SERVICE = 'minimax-h3-int8-encoder'
AUDIO_MUSIC_SERVICE = 'music-heartmula'
AUDIO_EFFECT_SERVICE = 'sfx-dasheng-audiogen'
MODEL_STATUS_COMMAND = 'model-status'
DOWNLOAD_MODEL_COMMAND = 'download-model'
DOWNLOAD_STATUS_COMMAND = 'download-model-status'
QUEUE_PRIORITY_COMMAND = 'prioritize'
LICENSE_STATUS_READY = 'ready'
LICENSE_STATUS_MISSING = 'missing'
LICENSE_STATUS_INVALID = 'invalid'
ENCODER_STATUS_VERIFIED = 'verified'
RECOVERABLE_ENCODER_STATES = ('missing', 'unverified')
MODEL_PREPARATION_RUNNING = 'running'
MODEL_PREPARATION_FAILED = 'failed'
MODEL_PREPARATION_UNKNOWN = 'unknown'
TRANSLATION_MODEL_PROFILE = 'prompt-translation-model'
WRITER_MODEL_PROFILE = 'writer-model'
MINIMAX_LICENSE_SERVICE = 'minimax-h3-ref2va-licenses'
MINIMAX_LICENSE_PROFILE = 'minimax-h3-ref2va'
CATALOG_OVERVIEW_COMMAND = 'catalog-overview'
BACKUP_MODELS_COMMAND = 'backup-models'
BACKUP_COMPARE_COMMAND = 'backup-compare'
BACKUP_METADATA_COMMAND = 'backup-metadata'
BACKUP_SYNC_COMMAND = 'backup-sync'
BACKUP_RESUME_COMMAND = 'backup-resume'
BACKUP_VERIFY_COMMAND = 'backup-verify'
BACKUP_VERIFY_STATUS_COMMAND = 'backup-verify-status'
BACKUP_VERIFY_HISTORY_COMMAND = 'backup-verify-history'
DOWNLOAD_INVENTORY_COMMAND = 'download-inventory'
DOWNLOAD_OBSERVE_COMMAND = 'download-observe'
HUB_DATABASE_PATH = '.local/hermes-workflows/runs.sqlite3'
LEGACY_HUB_DATABASE_PATH = '.qa/agent-hub/data/hub.sqlite'
WRITER_PREPARATION_PATH = '.local/model-preparation/writer-agent'
DEFAULT_BACKUP_TARGET = 'canonical'
BACKUP_SYNC_ACTION = 'sync'
MINIMAX_SERVICE_PREFIX = 'minimax-'
BACKUP_JOB_COMMANDS = (
    BACKUP_SYNC_COMMAND, BACKUP_RESUME_COMMAND, BACKUP_VERIFY_COMMAND,
    BACKUP_VERIFY_STATUS_COMMAND, BACKUP_VERIFY_HISTORY_COMMAND,
)
MODEL_MANAGEMENT_COMMANDS = (MODEL_STATUS_COMMAND, PREPARATION_COMMAND_NAME)


def execute_management_command(
    service_command_name, operation_command_name, command_payload_value, server_base_address=None,
    *, gateway_request_handler=None, service_handler_values=None,
):
    """모든 진입점에서 먼저 명령을 검증한다. HTTP 요청을 다시 원격 게이트웨이로 보내지 않는다."""
    request_method_value, request_route_value = resolve_management_command(
        service_command_name, operation_command_name, command_payload_value
    )
    if gateway_request_handler is not None:
        return _dispatch_gateway_request(
            service_command_name, operation_command_name, command_payload_value,
            gateway_request_handler, service_handler_values, request_method_value, request_route_value,
        )

    # 기존 캐릭터 편집 도구는 서버 주소를 생략할 때만 로컬 작업을 실행한다.
    if service_command_name == CHARACTER_ANIMATION_SERVICE and server_base_address is None:
        from workflow.domains.character_animation.character_animation_jobs import execute_animation_command
        return execute_animation_command(operation_command_name, command_payload_value)

    return call_management_api(
        server_base_address or DEFAULT_GATEWAY_ADDRESS,
        request_route_value,
        command_payload_value if request_method_value == 'POST' else None,
        operation_command_name != WORKER_LOGS_COMMAND,
    )


def _dispatch_gateway_request(
    service_command_name, operation_command_name, command_payload_value,
    gateway_request_handler, service_handler_values, request_method_value, request_route_value,
):
    """전용 명령만 여기서 JSON으로 응답한다. 일반 서비스는 어댑터를 통해 응답을 직접 작성한다."""
    from workflow.common.management_transport import send_management_json_response

    if service_command_name == AGENT_HUB_SERVICE:
        command_response_data = _execute_agent_hub_command(operation_command_name, command_payload_value, gateway_request_handler)
    elif service_command_name in LICENSE_ONLY_SERVICES:
        command_response_data = _execute_license_document_command(service_command_name, operation_command_name)
    elif service_command_name == ANIMATIONGPT_MODEL_SERVICE:
        command_response_data = _execute_animationgpt_model_command(operation_command_name)
    elif service_command_name == HERMES_MODEL_SERVICE:
        command_response_data = _execute_hermes_model_command(operation_command_name)
    elif service_command_name == LIGHTX_RUNTIME_SERVICE:
        command_response_data = _execute_lightx_runtime_command(operation_command_name)
    elif service_command_name == PROMPT_TRANSLATION_SERVICE and operation_command_name in MODEL_MANAGEMENT_COMMANDS:
        command_response_data = _execute_translation_model_command(operation_command_name, command_payload_value)
    elif service_command_name == MODEL_DOWNLOAD_SERVICE:
        command_response_data = _execute_model_download_command(operation_command_name, command_payload_value)
    elif service_command_name == MINIMAX_ENCODER_SERVICE:
        command_response_data = _execute_minimax_encoder_command(service_command_name, operation_command_name)
    elif service_command_name == WRITER_AGENT_SERVICE and operation_command_name in MODEL_MANAGEMENT_COMMANDS:
        command_response_data = _execute_writer_model_command(operation_command_name)
    elif service_command_name in (AUDIO_MUSIC_SERVICE, AUDIO_EFFECT_SERVICE) and operation_command_name in (DOWNLOAD_MODEL_COMMAND, DOWNLOAD_STATUS_COMMAND):
        command_response_data = _execute_audio_model_command(service_command_name, operation_command_name)
    elif operation_command_name == QUEUE_PRIORITY_COMMAND:
        command_response_data = _execute_queue_priority_command(service_command_name, command_payload_value)
    else:
        service_request_adapter = GatewayRequestAdapter(
            gateway_request_handler, request_method_value, request_route_value, command_payload_value
        )
        return service_handler_values[service_command_name](service_request_adapter)

    return send_management_json_response(gateway_request_handler, 200, command_response_data)


def _execute_agent_hub_command(operation_command_name, command_payload_value, gateway_request_handler):
    from workflow.domains.agent_hub.peer import parse_delegation_depth_value
    from workflow.domains.agent_hub.service import execute_hub_command
    if operation_command_name == HUB_PEER_EDIT_COMMAND:
        raise ValueError('게이트웨이(GUI/HTTP)에서는 파일 수정 위임(delegate_peer_edit)이 비활성화되어 있습니다. 읽기 전용 검토(ask_peer_review) 또는 공유 보드 핸드오프를 사용하세요.')
    gateway_request_headers = getattr(gateway_request_handler, 'headers', None)
    raw_depth_header = gateway_request_headers.get(HUB_DEPTH_HEADER, '') if gateway_request_headers is not None else ''
    request_delegation_depth = parse_delegation_depth_value(raw_depth_header, source_label=HUB_DEPTH_HEADER)
    workflow_root_directory = Path(__file__).resolve().parents[2]
    import sqlite3
    current_hub_database = workflow_root_directory / HUB_DATABASE_PATH
    legacy_hub_database = workflow_root_directory.parent / LEGACY_HUB_DATABASE_PATH
    # 이전 보드가 남아 있으면 이관 기록을 확인하기 전까지 새 DB에 쓰지 않는다.
    if legacy_hub_database.exists():
        from contextlib import closing
        try:
            with closing(sqlite3.connect(current_hub_database.resolve().as_uri() + '?mode=ro', uri=True)) as hub_database_connection:
                hub_migration_record = hub_database_connection.execute('SELECT 1 FROM agent_hub_migration WHERE source=?', (str(legacy_hub_database.resolve()),)).fetchone()
        except sqlite3.Error:
            hub_migration_record = None
        if not hub_migration_record:
            raise ValueError('기존 Agent Hub 데이터 전환 전입니다. 기존 보드를 계속 사용하세요.')
    return execute_hub_command(
        operation_command_name.removeprefix(HUB_COMMAND_PREFIX).replace('-', '_'),
        command_payload_value,
        current_hub_database,
        workflow_root_directory.parent,
        delegation_depth=request_delegation_depth,
        allow_peer_edit=False,
    )


def _execute_license_document_command(service_command_name, operation_command_name):
    from workflow.common.model_catalog import DEFAULT_MODEL_ROOT
    from workflow.common.model_licenses import inspect_model_licenses, license_preparation_needed
    from workflow.common.model_prepare_process import inspect_registered_preparation, start_registered_preparation
    workflow_root_directory = DEFAULT_MODEL_ROOT.parent
    license_profile_name = MINIMAX_LICENSE_PROFILE if service_command_name == MINIMAX_LICENSE_SERVICE else service_command_name
    current_preparation_status = inspect_registered_preparation(workflow_root_directory, license_profile_name)
    current_license_status = inspect_model_licenses(license_profile_name)
    if (
        operation_command_name == PREPARATION_COMMAND_NAME
        and current_preparation_status != MODEL_PREPARATION_RUNNING
        and license_preparation_needed(license_profile_name)
    ):
        current_preparation_status = start_registered_preparation(workflow_root_directory, license_profile_name, licenses_only=True)['preparation_status']
    license_status_message = {
        'ready': '등록된 문서 해시 확인',
        'missing': '등록된 문서 다운로드 필요',
        'invalid': '문서가 다릅니다. 기존 파일을 확인하세요.',
        'undeclared': '다운로드 출처가 등록되지 않았습니다.',
    }[current_license_status]
    license_status_note = ' · 제3자 변환 가중치의 라이선스는 미확인' if service_command_name.startswith(MINIMAX_SERVICE_PREFIX) else ' · 선택적 시각 관찰 모델의 파일과 실행 환경은 별도'
    return {
        'ready': current_license_status == LICENSE_STATUS_READY,
        'license_only': True,
        'license_status': current_license_status,
        'preparation_status': current_preparation_status,
        'can_prepare': current_license_status == LICENSE_STATUS_MISSING,
        'message': license_status_message + license_status_note,
    }


def _start_model_preparation(workflow_root_directory, model_profile_name, model_files_ready):
    """검증된 모델 파일이 있으면 라이선스 문서만 준비하고 가중치는 다시 받지 않는다."""
    from workflow.common.model_prepare_process import start_registered_preparation

    if model_files_ready:
        preparation_start_result = start_registered_preparation(
            workflow_root_directory, model_profile_name, licenses_only=True
        )
    else:
        preparation_start_result = start_registered_preparation(workflow_root_directory, model_profile_name)
    return preparation_start_result['preparation_status']


def _execute_animationgpt_model_command(operation_command_name):
    from workflow.common.animationgpt_model_download import WORKFLOW_ROOT_DIRECTORY, inspect_animationgpt_model_files, inspect_author_t5_model_files, inspect_author_weight
    from workflow.common.model_prepare_process import inspect_registered_preparation_strict
    from workflow.common.model_licenses import add_license_status, license_preparation_needed
    try:
        current_preparation_status = inspect_registered_preparation_strict(WORKFLOW_ROOT_DIRECTORY, ANIMATIONGPT_MODEL_SERVICE)
    except (OSError, ValueError, TypeError, UnicodeError):
        current_preparation_status = MODEL_PREPARATION_UNKNOWN
    model_files_ready = inspect_animationgpt_model_files() and inspect_author_t5_model_files() and inspect_author_weight()
    if operation_command_name == PREPARATION_COMMAND_NAME and current_preparation_status == MODEL_PREPARATION_UNKNOWN:
        raise ValueError('AnimationGPT 모델 준비 상태를 확인할 수 없습니다.')
    if operation_command_name == PREPARATION_COMMAND_NAME and current_preparation_status != MODEL_PREPARATION_RUNNING:
        license_preparation_required = license_preparation_needed(ANIMATIONGPT_MODEL_SERVICE)
        if not model_files_ready or license_preparation_required:
            current_preparation_status = _start_model_preparation(
                WORKFLOW_ROOT_DIRECTORY, ANIMATIONGPT_MODEL_SERVICE, model_files_ready
            )
    model_status_record = {
        'ready': model_files_ready,
        'preparation_status': current_preparation_status,
        'can_prepare': current_preparation_status != MODEL_PREPARATION_UNKNOWN,
        'message': 'FP16·FLAN-T5 Base·제작자 가중치 해시 검증 기록 확인 · 실행 환경은 별도' if model_files_ready else 'FP16·FLAN-T5 Base 또는 제작자 가중치 준비 필요 · 실행 환경은 별도',
    }
    return add_license_status(model_status_record, ANIMATIONGPT_MODEL_SERVICE)


def _execute_hermes_model_command(operation_command_name):
    from workflow.common.hermes_model_download import WORKFLOW_ROOT_DIRECTORY, inspect_hermes_model_files, inspect_qwen_projector
    from workflow.common.model_prepare_process import inspect_registered_preparation_strict
    from workflow.common.model_licenses import add_license_status, license_preparation_needed
    try:
        current_preparation_status = inspect_registered_preparation_strict(WORKFLOW_ROOT_DIRECTORY, HERMES_MODEL_SERVICE)
    except (OSError, ValueError, TypeError, UnicodeError):
        current_preparation_status = MODEL_PREPARATION_UNKNOWN
    current_model_ready = inspect_hermes_model_files()
    if operation_command_name == PREPARATION_COMMAND_NAME and current_preparation_status == MODEL_PREPARATION_UNKNOWN:
        raise ValueError('Hermes 모델 준비 상태를 확인할 수 없어 준비 요청을 보류합니다.')
    if operation_command_name == PREPARATION_COMMAND_NAME and current_preparation_status != MODEL_PREPARATION_RUNNING:
        license_preparation_required = license_preparation_needed(HERMES_MODEL_SERVICE)
        projector_files_ready = current_model_ready and inspect_qwen_projector()
        if not projector_files_ready or license_preparation_required:
            current_preparation_status = _start_model_preparation(
                WORKFLOW_ROOT_DIRECTORY, HERMES_MODEL_SERVICE, projector_files_ready
            )
    from workflow.domains.hermes_agent.management_observer import inspect_hermes_model_status
    current_model_status = inspect_hermes_model_status(current_model_ready, current_preparation_status)
    current_model_status['ready'] = current_model_ready and current_model_status['visual_projector_ready']
    return add_license_status(current_model_status, HERMES_MODEL_SERVICE)


def _execute_lightx_runtime_command(operation_command_name):
    from workflow.common.lightx2v_runtime import manage
    return manage(operation_command_name)


def _execute_translation_model_command(operation_command_name, command_payload_value):
    if operation_command_name == MODEL_STATUS_COMMAND and command_payload_value:
        raise ValueError('모델 상태 조회에는 입력을 전달할 수 없습니다.')
    from generators.prompt_translation.prepare import inspect_translation_model_files, WORKFLOW_ROOT_DIRECTORY
    from workflow.domains.translation.service import TRANSLATION_PYTHON_PATH
    from workflow.common.model_prepare_process import inspect_registered_preparation
    from workflow.common.model_licenses import add_license_status, license_preparation_needed
    current_preparation_status = inspect_registered_preparation(WORKFLOW_ROOT_DIRECTORY, TRANSLATION_MODEL_PROFILE)
    current_models_ready = inspect_translation_model_files()
    if operation_command_name == PREPARATION_COMMAND_NAME and current_preparation_status != MODEL_PREPARATION_RUNNING:
        license_preparation_required = license_preparation_needed(TRANSLATION_MODEL_PROFILE)
        if not current_models_ready or license_preparation_required:
            current_preparation_status = _start_model_preparation(
                WORKFLOW_ROOT_DIRECTORY, TRANSLATION_MODEL_PROFILE, current_models_ready
            )
    current_status_message = '모델 파일 준비 완료 · 해시와 GPU 추론은 실행 시 확인' if current_models_ready else '모델 준비 필요 · Hugging Face 로그인 및 Gemma 약관 동의 확인'
    if current_preparation_status == MODEL_PREPARATION_FAILED:
        current_status_message += ' · 다운로드 실패: 모델 관리 로그 확인 후 다시 시도'
    if current_models_ready and not TRANSLATION_PYTHON_PATH.is_file():
        current_status_message += ' · ROCm 실행 환경 준비 필요'
    return add_license_status({
        'ready': current_models_ready,
        'generation_ready': current_models_ready and TRANSLATION_PYTHON_PATH.is_file(),
        'message': current_status_message,
        'preparation_status': current_preparation_status,
    }, TRANSLATION_MODEL_PROFILE)


def _execute_model_download_command(operation_command_name, command_payload_value):
    if operation_command_name == CATALOG_OVERVIEW_COMMAND:
        from workflow.common.model_catalog import catalog_overview
        return catalog_overview()
    if operation_command_name == BACKUP_MODELS_COMMAND:
        from workflow.common.model_backup_service import list_backup_models
        return list_backup_models()
    if operation_command_name == BACKUP_COMPARE_COMMAND:
        from workflow.common.model_backup_service import compare_backup_model
        return compare_backup_model(command_payload_value['model'], target=command_payload_value.get('target', DEFAULT_BACKUP_TARGET))
    if operation_command_name == BACKUP_METADATA_COMMAND:
        from workflow.common.model_backup_metadata import model_metadata
        return model_metadata(command_payload_value['model'])
    if operation_command_name in BACKUP_JOB_COMMANDS:
        from workflow.common.model_backup_verification import start_backup_job, resume_backup_job, start_verification, read_verification, list_verifications
        if operation_command_name == BACKUP_VERIFY_COMMAND:
            backup_job_result = start_verification(command_payload_value['model'], target=command_payload_value.get('target', DEFAULT_BACKUP_TARGET), request_id=command_payload_value.get('request_id'))
        elif operation_command_name == BACKUP_SYNC_COMMAND:
            backup_job_result = start_backup_job(command_payload_value['model'], BACKUP_SYNC_ACTION, request_id=command_payload_value.get('request_id'))
        elif operation_command_name == BACKUP_RESUME_COMMAND:
            backup_job_result = resume_backup_job(command_payload_value['job_id'])
        elif operation_command_name == BACKUP_VERIFY_STATUS_COMMAND:
            backup_job_result = read_verification(command_payload_value['job_id'])
        else:
            backup_job_result = {'records': list_verifications()}
        return backup_job_result
    if operation_command_name == DOWNLOAD_INVENTORY_COMMAND:
        from workflow.common.model_file_inventory import list_model_inventory_files
        return {'models': list_model_inventory_files()}
    if operation_command_name == DOWNLOAD_OBSERVE_COMMAND:
        from workflow.common.model_download_records import observe_model_download_records
        current_issue_counts = {'unavailable_count': 0}
        current_observed_records = observe_model_download_records(current_issue_counts=current_issue_counts)
        return {'records': current_observed_records, **current_issue_counts}
    from workflow.common.model_download_records import list_model_download_records
    return {'records': list_model_download_records()}


def _execute_minimax_encoder_command(service_command_name, operation_command_name):
    from generators.minimax_h3.assets import ROOT, inspect_int8_encoder_nonblocking
    from workflow.common.model_prepare_process import inspect_registered_preparation_strict, start_registered_preparation
    try:
        current_preparation_status = inspect_registered_preparation_strict(ROOT, service_command_name)
    except (OSError, ValueError, TypeError, UnicodeError):
        current_preparation_status = MODEL_PREPARATION_UNKNOWN
    encoder_verification_status = inspect_int8_encoder_nonblocking()
    if operation_command_name == PREPARATION_COMMAND_NAME and current_preparation_status == MODEL_PREPARATION_UNKNOWN:
        raise ValueError('인코더 준비 상태를 확인할 수 없습니다.')
    if (
        operation_command_name == PREPARATION_COMMAND_NAME
        and current_preparation_status != MODEL_PREPARATION_RUNNING
        and encoder_verification_status in RECOVERABLE_ENCODER_STATES
    ):
        current_preparation_status = start_registered_preparation(ROOT, service_command_name)['preparation_status']
    encoder_status_messages = {
        'verified': 'INT8 인코더 SHA-256 검증 기록과 파일 식별 정보 일치',
        'unverified': 'INT8 인코더의 SHA-256 검증 필요',
        'missing': 'INT8 인코더 없음 · Samba 백업에서 복원 가능',
        'invalid': '기존 인코더 또는 경로가 올바르지 않음 · 덮어쓰지 않음',
    }
    encoder_status_message = encoder_status_messages.get(encoder_verification_status, '인코더 상태 확인 중')
    if current_preparation_status == MODEL_PREPARATION_FAILED:
        encoder_status_message += ' · 복원 실패: 모델 준비 로그 확인'
    return {
        'ready': encoder_verification_status == ENCODER_STATUS_VERIFIED,
        'generation_ready': False,
        'preparation_status': current_preparation_status,
        'verification_status': encoder_verification_status,
        'can_prepare': current_preparation_status not in (MODEL_PREPARATION_RUNNING, MODEL_PREPARATION_UNKNOWN) and encoder_verification_status in RECOVERABLE_ENCODER_STATES,
        'message': encoder_status_message + ' · 다른 모델과 실행 환경은 별도',
    }


def _execute_writer_model_command(operation_command_name):
    from generators.writer_agent.prepare import WORKFLOW_REPOSITORY_ROOT, inspect_writer_model_files
    from workflow.common.model_prepare_process import inspect_detached_preparation, inspect_registered_preparation
    from workflow.common.model_licenses import add_license_status, license_preparation_needed
    current_preparation_status = inspect_registered_preparation(WORKFLOW_REPOSITORY_ROOT, WRITER_MODEL_PROFILE)
    if (
        current_preparation_status != MODEL_PREPARATION_RUNNING
        and inspect_detached_preparation(WORKFLOW_REPOSITORY_ROOT / WRITER_PREPARATION_PATH) == MODEL_PREPARATION_RUNNING
    ):
        current_preparation_status = MODEL_PREPARATION_RUNNING
    current_models_ready = inspect_writer_model_files()
    if operation_command_name == PREPARATION_COMMAND_NAME and current_preparation_status != MODEL_PREPARATION_RUNNING:
        license_preparation_required = license_preparation_needed(WRITER_MODEL_PROFILE)
        if not current_models_ready or license_preparation_required:
            current_preparation_status = _start_model_preparation(
                WORKFLOW_REPOSITORY_ROOT, WRITER_MODEL_PROFILE, current_models_ready
            )
    current_status_message = ('작가 AI 모델 파일 검증 완료 · 실행 환경은 별도 준비' if current_models_ready else
                              '작가 AI 모델 파일 준비 필요 · 실행 환경은 별도 준비')
    if current_preparation_status == MODEL_PREPARATION_FAILED:
        current_status_message += ' · 이전 준비 실패, 작업 로그 확인 후 다시 시도하세요.'
    return add_license_status({
        'ready': current_models_ready,
        'message': current_status_message,
        'preparation_status': current_preparation_status,
    }, WRITER_MODEL_PROFILE)


def _execute_audio_model_command(service_command_name, operation_command_name):
    from workflow.common.audio_model_download import AUDIO_DOWNLOAD_PROFILES, WORKFLOW_ROOT_DIRECTORY, inspect_audio_download_files
    from workflow.common.model_licenses import inspect_model_licenses
    from workflow.common.model_prepare_process import inspect_registered_preparation, start_registered_preparation
    current_profile_name = AUDIO_DOWNLOAD_PROFILES[service_command_name]
    current_license_status = inspect_model_licenses(current_profile_name)
    if operation_command_name == DOWNLOAD_MODEL_COMMAND:
        from workflow.domains.music.generation import MusicGenerationManager
        current_music_manager = MusicGenerationManager(service_command_name)
        # 생성 작업과 모델 준비가 동시에 시작되지 않도록 상태 확인과 접수를 함께 잠근다.
        with current_music_manager.hold_music_lock():
            current_preparation_status = inspect_registered_preparation(WORKFLOW_ROOT_DIRECTORY, current_profile_name)
            current_models_ready = inspect_audio_download_files(service_command_name)
            if current_preparation_status != MODEL_PREPARATION_RUNNING and (not current_models_ready or current_license_status == LICENSE_STATUS_MISSING):
                current_music_manager.ensure_no_active_music_preparation(current_check_all_actions=True)
                if current_models_ready:
                    current_preparation_status = start_registered_preparation(WORKFLOW_ROOT_DIRECTORY, current_profile_name, licenses_only=True)['preparation_status']
                else:
                    current_preparation_status = start_registered_preparation(WORKFLOW_ROOT_DIRECTORY, current_profile_name)['preparation_status']
    else:
        current_preparation_status = inspect_registered_preparation(WORKFLOW_ROOT_DIRECTORY, current_profile_name)
        current_models_ready = inspect_audio_download_files(service_command_name)
    current_status_message = '모델 파일 다운로드 완료 · 실행 환경과 GPU 검증은 별도 준비' if current_models_ready else '모델 파일 다운로드 필요 · 실행 환경은 별도 준비'
    if current_license_status in (LICENSE_STATUS_MISSING, LICENSE_STATUS_INVALID):
        current_status_message += ' · 등록된 라이선스 파일 ' + ('다운로드 필요' if current_license_status == LICENSE_STATUS_MISSING else '불일치 · 기존 파일 확인 필요')
    if service_command_name == AUDIO_EFFECT_SERVICE:
        current_status_message += ' · 다른 구성요소의 라이선스 출처 확인 중'
    if current_preparation_status == MODEL_PREPARATION_RUNNING:
        current_status_message = '모델 파일 다운로드 중 · 실행 환경과 GPU 검증은 별도 준비'
    if current_preparation_status == MODEL_PREPARATION_FAILED:
        current_status_message += ' · 이전 다운로드 실패, 로그 확인 후 다시 시도하세요.'
    return {
        'ready': current_models_ready and current_license_status not in (LICENSE_STATUS_MISSING, LICENSE_STATUS_INVALID),
        'generation_ready': current_models_ready,
        'license_status': current_license_status,
        'can_prepare': current_license_status != LICENSE_STATUS_INVALID,
        'prepare_blocked_reason': '라이선스 파일이 다릅니다. 기존 파일을 확인하세요.' if current_license_status == LICENSE_STATUS_INVALID else None,
        'message': current_status_message,
        'preparation_status': current_preparation_status,
    }


def _execute_queue_priority_command(service_command_name, command_payload_value):
    from workflow.common.gpu_job_queue import prioritize_waiting_generation
    return prioritize_waiting_generation(command_payload_value['id'], service_command_name)


REVIEW_CLI_OPTIONS = {'mapId': 'map-id', 'sceneId': 'scene-id', 'battleId': 'battle-id'}
REVIEW_CLI_HELP = {
    REVIEW_ACCOUNT_FIELD: 'test00~test09',
    'step': '화면 단계 번호 (1부터)',
    'preset': 'guard 또는 pursuit',
    'confirm': LOCAL_RESTART_CONFIRMATION,
}


def _add_review_arguments(review_argument_parser, review_command_name):
    """CLI 옵션을 게이트웨이 요청의 필드명과 자료형에 맞춘다."""
    for review_field_name in required_review_fields(review_command_name):
        review_option_name = REVIEW_CLI_OPTIONS.get(review_field_name, review_field_name)
        review_argument_parser.add_argument(
            '--' + review_option_name, dest=review_field_name, required=True,
            type=int if review_field_name in REVIEW_INTEGER_MINIMUMS else str,
            help=REVIEW_CLI_HELP.get(review_field_name, review_field_name),
        )


def add_palette_arguments(parser, command):
    parser.add_argument('--payload-file', type=Path, required=command == 'palette-save',
                        help=SPRITE_PALETTE_HELP[command])
    if command == 'palette-marker':
        parser.add_argument('--id', help='생성 이력 ID')
        parser.add_argument('--marked', action=argparse.BooleanOptionalAction, help='별표 설정 또는 해제')
    if command == 'palette-delete':
        parser.add_argument('--id', help='생성 이력 ID')
        parser.add_argument('--confirm', action='store_true', default=None, help='이력 영구 삭제 확인')
    if command == 'palette-history':
        parser.add_argument('--offset', type=int)
        parser.add_argument('--limit', type=int, help='조회 개수 1~100')
    if command in ('palette-load', 'palette-resize'):
        parser.add_argument('--id', help='기존 생성 이력 ID')
        parser.add_argument('--output', type=Path, help='PNG를 새 파일로 저장')
        parser.add_argument('--hex-output', type=Path, help='팔레트를 새 HEX 파일로 저장')
    if command == 'palette-load':
        parser.add_argument('--image', choices=('source', 'before', 'result'), help='기본값 result')
    if command == 'palette-resize':
        parser.add_argument('--input', type=Path, help='보정된 투명 PNG 파일. --id와 택일')
        parser.add_argument('--palette', type=Path, help='새 PNG용 HEX 파일. 생략 시 최대 64색 자동 추출')
        for field, label in [('columns','열'),('rows','행'),('width','프레임 너비 (기본 256)'),('height','프레임 높이 (기본 256)')]:
            parser.add_argument('--' + field, type=int, help=label)
        parser.add_argument('--optimize', action=argparse.BooleanOptionalAction, help='공통 팔레트 재최적화 (기본 켬)')
        parser.add_argument('--margin', type=int, help='축소 전 공통 여백 px (기본 2)')
        parser.add_argument('--cleanup', action=argparse.BooleanOptionalAction, help='고립 픽셀 제거 (기본 켬)')
        parser.add_argument('--dry-run', action='store_true', default=None, help='계산만 하고 이력을 저장하지 않음')


def build_palette_payload(args):
    fields = ('id', 'image', 'offset', 'limit', 'width', 'height', 'columns', 'rows', 'optimize', 'cleanup', 'margin', 'confirm', 'marked')
    payload = {key:getattr(args, key) for key in fields if getattr(args, key, None) is not None}
    if args.payload_file:
        if payload or any(getattr(args, key, None) for key in ('input','palette','dry_run')):
            raise ValueError('--payload-file과 개별 입력 인자를 함께 사용할 수 없습니다.')
        payload = parse_management_request_json(args.payload_file.read_text(encoding='utf-8'))
        if not isinstance(payload, dict):
            raise ValueError('JSON 객체가 필요합니다.')
    elif args.command == 'palette-resize':
        if bool(args.input) == bool(args.id):
            raise ValueError('--input 또는 --id 중 하나를 지정하세요.')
        if args.input:
            if args.input.stat().st_size > 67_000_000:
                raise ValueError('PNG 파일이 너무 큽니다.')
            payload.update(name=args.input.name, png=base64.b64encode(args.input.read_bytes()).decode('ascii'))
        if args.palette:
            payload['sourcePalette'] = [value.removeprefix('#').upper() for value in args.palette.read_text().split()]
        if args.dry_run:
            payload['dryRun'] = True
    elif args.command == 'palette-load':
        if not args.id:
            raise ValueError('--id를 지정하세요.')
        payload.setdefault('image','result')
    destinations = [getattr(args, field) for field in ('output','hex_output') if getattr(args, field, None)]
    if destinations and payload.get('dryRun'):
        raise ValueError('계산만 할 때는 출력 경로를 지정할 수 없습니다.')
    if len(set(path.resolve() for path in destinations)) != len(destinations):
        raise ValueError('PNG와 HEX 경로를 다르게 지정하세요.')
    for path in destinations:
        if not path.parent.is_dir() or path.exists() or path.is_symlink():
            raise ValueError(f'기존 폴더에 새 출력 파일 이름을 지정하세요. {path}')
    return payload


def export_palette_response(args, payload, result, server_base_address):
    record = result.get('record',result)
    if args.output:
        image_response = result if args.command == 'palette-load' else execute_management_command(
            'character-animation','palette-load',{'id':record['id'],'image':'result'},server_base_address)
        with args.output.open('xb') as output_file:
            output_file.write(base64.b64decode(image_response['png'], validate=True))
    if args.hex_output:
        palette_field = 'sourcePalette' if payload.get('image') in ('before','source') else 'palette'
        with args.hex_output.open('x',encoding='ascii') as output_file:
            output_file.write('\n'.join(record['settings'][palette_field])+'\n')
    return record if args.output or args.hex_output else result


JOB_STATUS_COMMAND = 'status'
JOB_CANCEL_COMMAND = 'cancel'
JOB_ID_COMMANDS = (
    JOB_STATUS_COMMAND, WORKER_LOGS_COMMAND, JOB_CANCEL_COMMAND, 'resume',
    'resume-preview', 'pause', 'history-delete', QUEUE_PRIORITY_COMMAND,
)
ACTIVE_JOB_STATES = ('running', 'queued')
SUCCESSFUL_JOB_STATES = ('completed', 'paused')
HOST_IMAGE_SUCCESS_STATES = ('preflight', 'completed')
PALETTE_EXPORT_COMMANDS = ('palette-load', 'palette-resize')
KEYFRAME_PREVIEW_COMMAND = 'keyframe-preview'
CLI_LOOPBACK_HOSTS = ('127.0.0.1', 'localhost')
CLI_GATEWAY_ENVIRONMENT_KEY = 'SLIME_MANAGEMENT_GATEWAY_URL'
HOST_IMAGE_SERVICE = 'openai-image'
MINIMAX_IMAGE_SERVICE = 'minimax-h3-image'
BUILDING_GUIDES_COMMAND = 'building-guides'
BUILDING_REPLACE_COMMAND = 'building-replace'
BUILDING_IMAGE_COMMANDS = ('building-replace-preview', BUILDING_REPLACE_COMMAND)
MAX_BUILDING_IMAGE_BYTES = 16 * 1024**2
PREVIEW_COMMAND_NAME = 'preview'
GENERATION_INPUT_COMMANDS = (GENERATION_COMMAND_NAME, 'queue')
DETACHABLE_JOB_COMMANDS = (GENERATION_COMMAND_NAME, 'export-vnccs')
ANCHOR_SAVE_COMMAND = 'anchor-save'
ANCHOR_LOAD_COMMAND = 'anchor-load'
ANCHOR_HISTORY_COMMANDS = ('anchor-history', 'anchor-history-reset')
SPRITE_SAVE_COMMAND = 'sprite-save'
SPRITE_DELETE_COMMAND = 'sprite-history-delete'
SPRITE_DOCUMENT_COMMANDS = (
    'sprite-source', SPRITE_SAVE_COMMAND, 'sprite-load', 'sprite-history', 'sprite-history-reset', SPRITE_DELETE_COMMAND,
)
HISTORY_RESET_COMMAND = 'history-reset'
HISTORY_RESET_ACTION = 'reset'
MODEL_PAYLOAD_COMMANDS = (
    BACKUP_COMPARE_COMMAND, BACKUP_METADATA_COMMAND, BACKUP_SYNC_COMMAND,
    BACKUP_RESUME_COMMAND, BACKUP_VERIFY_COMMAND, BACKUP_VERIFY_STATUS_COMMAND,
)
GENERATION_PAYLOAD_HELP = {
    'minimax-h3-i2v': 'images PNG base64와 frame_entries를 포함한 JSON 요청',
    'minimax-h3-ref2va': 'action=generate, images=[선택 PNG base64 최대 9장], edit_video=MP4 base64, prompt, width, height, frames, steps, seed JSON 요청',
    'dwpose': 'action=generate, images=[PNG base64], pose_include_hands/pose_include_face bool JSON',
    'kimodo': 'Kimodo 텍스트·프레임·샘플링·키프레임 배치 JSON 요청',
}
KEYFRAME_INPUT_HELP = '생성 ID·시도 ID·원본 프레임 번호·태그 JSON'
COMMAND_PAYLOAD_HELP = {
    PREVIEW_COMMAND_NAME: '생성 입력 JSON',
    'resume-reviewed': '검토한 작업 ID와 두 확인값 JSON',
    'keyframe-save': KEYFRAME_INPUT_HELP,
    'keyframe-source-review': KEYFRAME_INPUT_HELP,
    'keyframe-save-reviewed': KEYFRAME_INPUT_HELP,
    'keyframe-replace': '교체할 old_id와 사용할 new_id JSON',
    'keyframe-retire': '폐기할 키프레임 ID 배열을 담은 JSON',
}
# GUI와 같은 JSON 본문을 파일로 받는 명령이다. 등록된 명령의 허용 여부는 게이트웨이가 검증한다.
GUI_PAYLOAD_COMMANDS = frozenset(
    WRITER_PAYLOAD_COMMAND_NAMES + TRANSLATION_PAYLOAD_COMMAND_NAMES + HERMES_PAYLOAD_COMMAND_NAMES
    + AGENT_HUB_COMMAND_NAMES + STORY_WORKSPACE_COMMAND_NAMES + (
        'building-review-send', 'building-review-read', 'sheet-auto', 'sheet-export', 'sheet-gif',
        'sheet-search', 'sheet-label', 'sheet-image', 'sheet-update', 'sheet-register', 'capture',
        'export-vnccs', 'resize', 'map-anchor-save', 'effect-list', 'effect-load', 'effect-save',
        'effect-register', 'effect-register-check', 'effect-register-reviewed', 'effect-replace', 'asset-list',
        'asset-register', 'asset-preview', 'asset-save', 'asset-save-reviewed', 'asset-crop-preview',
        'asset-crop', 'asset-retire-preview', 'asset-retire', 'palette-editor', 'map-edit-load',
        'map-edit-preview', 'map-edit-save', 'city-edit-load', 'city-edit-preview', 'city-edit-save',
        'building-list', 'building-save', 'building-register', 'building-retire', 'database-seed',
        'database-status', 'database-sync', 'database-snapshot', 'database-restore',
    )
)


def _payload_file_help(service_command_name, operation_command_name):
    """JSON 파일을 그대로 전송할 명령만 도움말을 반환한다. 이미지 전용 옵션은 별도로 처리한다."""
    if service_command_name == MODEL_DOWNLOAD_SERVICE and operation_command_name in MODEL_PAYLOAD_COMMANDS:
        return '모델 이름 또는 작업 ID를 담은 JSON 파일'
    if operation_command_name in GENERATION_INPUT_COMMANDS:
        if service_command_name in MINIMAX_VIDEO_SERVICES:
            return GENERATION_PAYLOAD_HELP[service_command_name] + ' (--tag 또는 history_tag 필수, 예: 독갓달팽이·걷기·r1)'
        return GENERATION_PAYLOAD_HELP.get(service_command_name)
    if operation_command_name in GUI_PAYLOAD_COMMANDS:
        return 'GUI와 동일한 명령 JSON 입력 파일'
    return COMMAND_PAYLOAD_HELP.get(operation_command_name)


def _add_audio_arguments(operation_argument_parser, service_command_name, command_argument_list):
    try:
        from generators.music.contracts import load_music_defaults
        current_music_defaults = load_music_defaults(service_command_name)
    except ModuleNotFoundError:
        if '--help' not in command_argument_list and '-h' not in command_argument_list:
            raise
        current_music_defaults = {'duration_seconds': None, 'seed': None, 'loop_request': None}
        operation_argument_parser.description = '기본 설정은 관리 환경을 준비한 후 확인할 수 있습니다.'
    current_prompt_group = operation_argument_parser.add_mutually_exclusive_group(required=True)
    current_prompt_group.add_argument('--prompt')
    current_prompt_group.add_argument('--prompt-file',type=Path)
    if service_command_name == AUDIO_EFFECT_SERVICE:
        operation_argument_parser.set_defaults(duration_seconds=None)
    elif service_command_name == AUDIO_MUSIC_SERVICE:
        operation_argument_parser.add_argument('--lyrics',help='가사·구간 태그; 반주 입력 방식은 검증 전')
        operation_argument_parser.add_argument('--duration-seconds',type=float,default=current_music_defaults['duration_seconds'],help='최대 출력 시간(초), max_audio_length_ms로 환산 예정')
    else:
        current_lyrics_group = operation_argument_parser.add_mutually_exclusive_group()
        current_lyrics_group.add_argument('--lyrics',help='별도 가사 입력; 지정 시 반주 문구 자동 추가 해제')
        current_lyrics_group.add_argument('--lyrics-file',type=Path,help='UTF-8 가사 파일')
        operation_argument_parser.add_argument('--separate-mr',action='store_true',help='원곡 보존 후 Demucs MR·보컬 분리 및 MP3 저장')
        operation_argument_parser.add_argument('--min-duration-seconds',type=float,default=0,help='실험: 이 길이까지 종료 토큰 억제; 0은 해제, 품질 보장 없음')
        current_duration_group = operation_argument_parser.add_mutually_exclusive_group()
        current_duration_group.add_argument('--duration-seconds',type=float,default=current_music_defaults['duration_seconds'],help='최대 길이 5~360초, 기본 360초, 모델 조기 종료 가능')
        current_duration_group.add_argument('--max-new-tokens',type=int,help='MiniMax 오디오 프레임 상한 125~9000; 25개≈1초, 조기 종료 가능')
    operation_argument_parser.add_argument('--seed',type=int,default=current_music_defaults['seed'])
    operation_argument_parser.add_argument('--loop-request',action=argparse.BooleanOptionalAction,default=current_music_defaults['loop_request'],help='반복 구조 요청; 심리스 연결 보장 없음')


def _parse_gateway_arguments(service_command_name, command_argument_list):
    if service_command_name not in MANAGEMENT_COMMAND_DESCRIPTIONS:
        raise ValueError('알 수 없는 관리 서비스입니다.')
    command_argument_parser=argparse.ArgumentParser(prog=f'python3 tools/manager.py command {service_command_name}',description=MANAGEMENT_COMMAND_DESCRIPTIONS[service_command_name])
    if service_command_name != HOST_IMAGE_SERVICE:
        command_argument_parser.add_argument('--server-url',default=os.environ.get(CLI_GATEWAY_ENVIRONMENT_KEY, DEFAULT_GATEWAY_ADDRESS),help='독립 HTTP 게이트웨이 주소 (기본: 127.0.0.1:8771)')
    command_subparser_group=command_argument_parser.add_subparsers(dest='command',required=True)
    if service_command_name == MINIMAX_IMAGE_SERVICE:
        from workflow.common.minimax_image_client import add_image_arguments
        command_subparser_group.add_parser(BUILDING_GUIDES_COMMAND, help='로컬 건물 가이드 목록과 규격 조회')
    for operation_command_name in MANAGEMENT_SERVICE_COMMANDS[service_command_name]:
        if service_command_name == GAME_ADMIN_SERVICE:
            review_command_parser = command_subparser_group.add_parser(operation_command_name)
            _add_review_arguments(review_command_parser, operation_command_name)
            continue
        operation_argument_parser=command_subparser_group.add_parser(operation_command_name)
        if service_command_name == HOST_IMAGE_SERVICE:
            from workflow.domains.hermes_agent.openai_image import SUPPORTED_IMAGE_QUALITIES, SUPPORTED_IMAGE_SIZES
            operation_argument_parser.add_argument('job_id', help='고정 작업 ID: YYYY-MM-DD_HH-MM-SS-<소문자 16진수 8자리>')
            if operation_command_name == GENERATION_COMMAND_NAME:
                operation_argument_parser.add_argument('--prompt-file', type=Path, required=True, help='최종 프롬프트 UTF-8 파일')
                operation_argument_parser.add_argument('--reference', action='append', default=[], help='절대 PNG 경로. 입력 순서대로 최대 4회 반복')
                operation_argument_parser.add_argument('--size', choices=SUPPORTED_IMAGE_SIZES, default='1024x1024')
                operation_argument_parser.add_argument('--quality', choices=SUPPORTED_IMAGE_QUALITIES, default='low')
                operation_argument_parser.add_argument('--submit', action='store_true', help='승인한 유료 생성 1회. 생략하면 키를 읽지 않고 사전 검증만 수행')
                operation_argument_parser.add_argument('--expect-plan-sha256', help='사전 검증 JSON의 plan_sha256. 제출 시 필수')
            continue
        if service_command_name == AUDIO_EFFECT_SERVICE and operation_command_name == PREPARATION_COMMAND_NAME:
            operation_argument_parser.add_argument('--offline-backup', action='store_true', help='Samba 스냅샷과 로컬 파일을 SHA-256 검증한 뒤 로컬 파일만 사용')
        if service_command_name == MINIMAX_IMAGE_SERVICE and operation_command_name in (PREVIEW_COMMAND_NAME, GENERATION_COMMAND_NAME):
            add_image_arguments(operation_argument_parser, operation_command_name)
            operation_argument_parser.add_argument('--tag', default='', help='생성 이력 구분 태그')
            if operation_command_name == GENERATION_COMMAND_NAME:
                operation_argument_parser.add_argument('--detach', action='store_true', help='작업 ID 출력 후 반환')
            continue
        if operation_command_name == KEYFRAME_PREVIEW_COMMAND:
            operation_argument_parser.add_argument('id',help='저장된 키프레임 ID')
        if operation_command_name in BUILDING_IMAGE_COMMANDS:
            operation_argument_parser.add_argument('--texture', required=True, help='유지할 도시 건물 ID')
            operation_argument_parser.add_argument('--image-file', type=Path, required=True, help='교체할 투명 PNG (최대 512px, 16 MiB)')
            if operation_command_name == BUILDING_REPLACE_COMMAND:
                operation_argument_parser.add_argument('--review-sha256', required=True, help='building-replace-preview 결과의 reviewSha256')
        if operation_command_name in SPRITE_PALETTE_COMMANDS:
            add_palette_arguments(operation_argument_parser, operation_command_name)
        if operation_command_name == ANCHOR_SAVE_COMMAND:
            operation_argument_parser.add_argument('--document-file',type=Path,required=True)
        if operation_command_name == ANCHOR_LOAD_COMMAND:
            operation_argument_parser.add_argument('id')
        if operation_command_name in ANCHOR_HISTORY_COMMANDS:
            operation_argument_parser.add_argument('--animation-id',required=True)
            operation_argument_parser.add_argument('--animation-version',required=True)
        if operation_command_name in SPRITE_DOCUMENT_COMMANDS:
            operation_argument_parser.add_argument('id')
            if operation_command_name == SPRITE_DELETE_COMMAND:
                operation_argument_parser.add_argument('--revision',required=True)
            if operation_command_name == SPRITE_SAVE_COMMAND:
                operation_argument_parser.add_argument('--document-file',type=Path,required=True)
        if operation_command_name in JOB_ID_COMMANDS:
            operation_argument_parser.add_argument('id')
        if operation_command_name in DETACHABLE_JOB_COMMANDS:
            operation_argument_parser.add_argument('--detach',action='store_true',help='작업 ID 출력 후 반환')
        if operation_command_name in GENERATION_INPUT_COMMANDS:
            operation_argument_parser.add_argument('--tag',default='',help='생성 이력 구분 태그, 최대 80자')
            if service_command_name in AUDIO_SERVICE_NAMES:
                _add_audio_arguments(operation_argument_parser, service_command_name, command_argument_list)
        payload_file_help = _payload_file_help(service_command_name, operation_command_name)
        if payload_file_help is not None:
            operation_argument_parser.add_argument('--payload-file', type=Path, required=True, help=payload_file_help)
    return command_argument_parser.parse_args(command_argument_list)


def _execute_host_image_cli(command_argument_values):
    from workflow.domains.hermes_agent.openai_image_host import execute_host_image_generation, read_host_image_status
    if command_argument_values.command == JOB_STATUS_COMMAND:
        image_result_record = read_host_image_status(command_argument_values.job_id)
    else:
        image_result_record = execute_host_image_generation(
            command_argument_values.job_id, command_argument_values.prompt_file,
            command_argument_values.reference, command_argument_values.size, command_argument_values.quality,
            command_argument_values.submit, command_argument_values.expect_plan_sha256,
        )
    print(json.dumps(image_result_record, ensure_ascii=False, indent=2))
    return int(command_argument_values.command == GENERATION_COMMAND_NAME and image_result_record['status'] not in HOST_IMAGE_SUCCESS_STATES)


def _validate_cli_server_address(server_base_address):
    """호스트명 외에 사용자 정보와 하위 경로가 포함된 주소도 전송 전에 거절한다."""
    if server_base_address is None:
        return None
    normalized_server_address = server_base_address.rstrip('/')
    server_address_parts = urlsplit(normalized_server_address)
    if (
        server_address_parts.scheme != 'http'
        or server_address_parts.hostname not in CLI_LOOPBACK_HOSTS
        or server_address_parts.username or server_address_parts.password
        or server_address_parts.path or server_address_parts.query or server_address_parts.fragment
    ):
        raise ValueError('관리도구 주소는 http://127.0.0.1:포트 또는 http://localhost:포트 형식이어야 합니다.')
    return normalized_server_address


def _build_audio_payload(command_argument_values):
    submitted_prompt_text = command_argument_values.prompt
    if submitted_prompt_text is None:
        submitted_prompt_text = command_argument_values.prompt_file.read_text()
    command_payload_value = {
        'action': GENERATION_COMMAND_NAME,
        'prompt': submitted_prompt_text,
        'duration_seconds': command_argument_values.duration_seconds,
        'seed': command_argument_values.seed,
        'loop_request': command_argument_values.loop_request,
        'tag': command_argument_values.tag,
    }
    if getattr(command_argument_values,'lyrics',None) is not None:
        command_payload_value['lyrics'] = command_argument_values.lyrics
    elif getattr(command_argument_values,'lyrics_file',None) is not None:
        command_payload_value['lyrics'] = command_argument_values.lyrics_file.read_text(encoding='utf-8')
    if getattr(command_argument_values,'separate_mr',False):
        command_payload_value['separate_mr'] = True
    if getattr(command_argument_values,'min_duration_seconds',0):
        command_payload_value['min_duration_seconds'] = command_argument_values.min_duration_seconds
    if getattr(command_argument_values,'max_new_tokens',None) is not None:
        command_payload_value.pop('duration_seconds')
        command_payload_value['max_new_tokens'] = command_argument_values.max_new_tokens
    return command_payload_value


def _build_gateway_payload(service_command_name, command_argument_values):
    """파일 읽기와 입력 변환을 마친 뒤 전송할 본문만 반환한다."""
    operation_command_name = command_argument_values.command
    if service_command_name == GAME_ADMIN_SERVICE:
        return {
            review_field_name: getattr(command_argument_values, review_field_name)
            for review_field_name in required_review_fields(operation_command_name)
        }
    if operation_command_name in SPRITE_PALETTE_COMMANDS:
        return build_palette_payload(command_argument_values)
    if service_command_name == MINIMAX_IMAGE_SERVICE and operation_command_name in (PREVIEW_COMMAND_NAME, GENERATION_COMMAND_NAME):
        from workflow.common.minimax_image_client import image_cli_request
        return image_cli_request(command_argument_values)
    # 전용 입력을 처리한 뒤에는 파서가 등록한 JSON 파일만 읽는다.
    if getattr(command_argument_values, 'payload_file', None) is not None:
        return parse_management_request_json(command_argument_values.payload_file.read_text(encoding='utf-8'))
    if service_command_name in AUDIO_SERVICE_NAMES and operation_command_name in GENERATION_INPUT_COMMANDS:
        return _build_audio_payload(command_argument_values)

    if operation_command_name in BUILDING_IMAGE_COMMANDS:
        candidate_image_path = command_argument_values.image_file
        if not candidate_image_path.is_file() or not 0 < candidate_image_path.stat().st_size <= MAX_BUILDING_IMAGE_BYTES:
            raise ValueError('16 MiB 이하의 PNG 파일을 지정하세요.')
        command_payload_value = dict(texture=command_argument_values.texture, imageBase64=base64.b64encode(candidate_image_path.read_bytes()).decode())
        if operation_command_name == BUILDING_REPLACE_COMMAND:
            command_payload_value['reviewSha256'] = command_argument_values.review_sha256
        return command_payload_value
    if operation_command_name == ANCHOR_SAVE_COMMAND:
        return {'document': parse_management_request_json(command_argument_values.document_file.read_text())}
    if operation_command_name in ANCHOR_HISTORY_COMMANDS:
        return {
            'animation_id': command_argument_values.animation_id,
            'animation_version': command_argument_values.animation_version,
        }
    if operation_command_name == HISTORY_RESET_COMMAND:
        return {'action': HISTORY_RESET_ACTION}
    if operation_command_name == PREPARATION_COMMAND_NAME:
        command_payload_value = {'action': PREPARATION_COMMAND_NAME}
        if getattr(command_argument_values, 'offline_backup', False):
            command_payload_value['offline_backup'] = True
        return command_payload_value

    command_payload_value = {}
    if hasattr(command_argument_values, 'face'):
        command_payload_value['face'] = command_argument_values.face
    if hasattr(command_argument_values, 'id'):
        command_payload_value['id'] = command_argument_values.id
    if operation_command_name == SPRITE_DELETE_COMMAND:
        command_payload_value['revision'] = command_argument_values.revision
    if operation_command_name == SPRITE_SAVE_COMMAND:
        command_payload_value['document'] = parse_management_request_json(command_argument_values.document_file.read_text())
    return command_payload_value


def _require_video_history_tag(payload: dict, cli_tag: str) -> None:
    """CLI 신규 접수에서만 이력 태그를 검사한다. UI와 기존 작업 복구는 기존 계약을 유지한다."""
    from workflow.common.history_summaries import validate_history_tag

    tag = payload.get(VIDEO_HISTORY_TAG_FIELD)
    if cli_tag:
        option = validate_history_tag(cli_tag)
        if tag is not None and validate_history_tag(tag) != option:
            raise ValueError('--tag와 JSON history_tag가 다릅니다. 한 가지 태그만 지정하세요.')
        tag = option
    if not isinstance(tag, str) or not tag.strip():
        raise ValueError('영상 생성 시 --tag 또는 JSON history_tag를 입력하세요. 예: 독갓달팽이·걷기·r1')
    payload[VIDEO_HISTORY_TAG_FIELD] = validate_history_tag(tag)


def execute_gateway_arguments(service_command_name, command_argument_list):
    """호스트 전용 작업은 로컬에서 끝내고 나머지는 공용 명령 경로로 전송한다."""
    command_argument_values = _parse_gateway_arguments(service_command_name, command_argument_list)
    if service_command_name == HOST_IMAGE_SERVICE:
        return _execute_host_image_cli(command_argument_values)

    server_base_address = _validate_cli_server_address(command_argument_values.server_url)
    operation_command_name = command_argument_values.command
    if service_command_name == MINIMAX_IMAGE_SERVICE and operation_command_name == BUILDING_GUIDES_COMMAND:
        from workflow.common.minimax_image_client import building_guides
        print(json.dumps(building_guides(), ensure_ascii=False, indent=2))
        return 0

    command_payload_value = _build_gateway_payload(service_command_name, command_argument_values)
    if service_command_name in MINIMAX_VIDEO_SERVICES and operation_command_name == GENERATION_COMMAND_NAME:
        _require_video_history_tag(command_payload_value, command_argument_values.tag)
    command_response_value = execute_management_command(
        service_command_name, operation_command_name, command_payload_value, server_base_address
    )
    if operation_command_name in PALETTE_EXPORT_COMMANDS:
        command_response_value = export_palette_response(
            command_argument_values, command_payload_value, command_response_value, server_base_address
        )
    if isinstance(command_response_value, str):
        print(command_response_value, flush=True)
    else:
        print(json.dumps(command_response_value, ensure_ascii=False, indent=2), flush=True)
    if operation_command_name not in DETACHABLE_JOB_COMMANDS or command_argument_values.detach:
        return 0
    return _wait_for_gateway_job(service_command_name, command_response_value['id'], server_base_address)


def _wait_for_gateway_job(service_command_name, generation_job_identifier, server_base_address):
    """상태가 바뀔 때만 출력한다. 대기 중 Ctrl+C는 취소를 요청하고 완료 확인 없이 130을 반환한다."""
    previous_status_text = None
    try:
        while True:
            generation_status_value = execute_management_command(
                service_command_name, JOB_STATUS_COMMAND, {'id': generation_job_identifier}, server_base_address
            )
            current_status_text = json.dumps(generation_status_value, ensure_ascii=False)
            if current_status_text != previous_status_text:
                print(current_status_text, flush=True)
                previous_status_text = current_status_text
            if generation_status_value['status'] not in ACTIVE_JOB_STATES:
                return 0 if generation_status_value['status'] in SUCCESSFUL_JOB_STATES else 1
            time.sleep(1)
    except KeyboardInterrupt:
        execute_management_command(
            service_command_name, JOB_CANCEL_COMMAND, {'id': generation_job_identifier}, server_base_address
        )
        print('취소 요청을 전달했습니다.', flush=True)
        return 130


def inspect_registered_model_operation(current_service_name, current_command_names, current_action_name):
    """등록된 명령과 실제 게이트웨이 정책이 모두 허용하는 모델 동작만 표시한다."""
    current_candidates_list = (('download-model-status', 'model-status') if current_action_name == 'status' else ('download-model', 'prepare'))
    for current_operation_name in current_candidates_list:
        if current_operation_name not in current_command_names:
            continue
        current_payload_record = {'action': 'prepare'} if current_operation_name == 'prepare' else {}
        try:
            resolve_management_command(current_service_name, current_operation_name, current_payload_record)
        except ValueError:
            continue
        return current_operation_name
    return None


def execute_gateway_cli(command_argument_list=None):
    management_argument_parser = argparse.ArgumentParser(description=__doc__)
    management_subparser_group = management_argument_parser.add_subparsers(dest='tool', required=True)
    command_argument_parser = management_subparser_group.add_parser('command', help='관리 명령 실행', description='서비스의 명령을 공용 게이트웨이에서 실행합니다.', epilog='예: ./scripts/workflow.sh command kimodo history  |  명령 목록: ./scripts/workflow.sh help kimodo')
    command_argument_parser.add_argument('service', choices=MANAGEMENT_SERVICE_COMMANDS, metavar='서비스', help='서비스 이름 (목록: workflow.sh help)')
    command_argument_parser.add_argument('arguments', nargs=argparse.REMAINDER, metavar='명령과 인자')
    help_argument_parser = management_subparser_group.add_parser('help', help='지원 명령과 사용법 조회', description='서비스와 명령의 사용법을 조회합니다.', epilog='예: ./scripts/workflow.sh help kimodo generate')
    help_argument_parser.add_argument('service', nargs='?', choices=MANAGEMENT_SERVICE_COMMANDS, metavar='서비스', help='생략하면 전체 서비스 목록 표시')
    help_argument_parser.add_argument('arguments', nargs=argparse.REMAINDER, metavar='명령')
    model_argument_parser = management_subparser_group.add_parser('model', help='등록된 서비스의 모델 상태와 준비', description='모델 지원 서비스 목록을 조회하거나 게이트웨이로 상태 확인·준비를 요청합니다.', epilog='예: ./scripts/workflow.sh model list  |  ./scripts/workflow.sh model status hermes-model')
    model_argument_parser.add_argument('action', choices=('list', 'status', 'prepare'), help='list: 지원 목록, status: 상태 조회, prepare: 준비 요청')
    model_argument_parser.add_argument('service', nargs='?', help='status·prepare 대상 서비스 (model list로 확인)')
    model_argument_parser.add_argument('--server-url', default=None, help='게이트웨이 주소 (기본: 환경 설정 또는 http://127.0.0.1:8771; list에는 사용 불가)')
    management_argument_values = management_argument_parser.parse_args(command_argument_list)
    if management_argument_values.tool == 'model':
        current_model_services = {current_service_name: current_command_names for current_service_name, current_command_names in MANAGEMENT_SERVICE_COMMANDS.items()
                                  if 'model-status' in current_command_names or 'download-model-status' in current_command_names}
        if management_argument_values.action == 'list':
            if management_argument_values.service or management_argument_values.server_url:
                model_argument_parser.error('model list는 서비스나 서버 주소를 받지 않습니다.')
            print(json.dumps({current_service_name: {'status': inspect_registered_model_operation(current_service_name, current_command_names, 'status'),
                  'prepare': inspect_registered_model_operation(current_service_name, current_command_names, 'prepare'),
                  'retired': current_service_name == 'music-heartmula'}
                for current_service_name, current_command_names in current_model_services.items()}, ensure_ascii=False, indent=2))
            return 0
        current_service_name = management_argument_values.service
        if current_service_name not in current_model_services:
            model_argument_parser.error('모델 상태 명령이 등록된 서비스를 지정하세요. model list로 확인할 수 있습니다.')
        current_command_names = current_model_services[current_service_name]
        current_operation_name = inspect_registered_model_operation(current_service_name, current_command_names, management_argument_values.action)
        if current_operation_name is None:
            model_argument_parser.error('현재 서비스 정책에서 해당 모델 명령을 지원하지 않습니다. model list로 확인하세요.')
        current_forward_arguments = (['--server-url', management_argument_values.server_url] if management_argument_values.server_url else []) + [current_operation_name]
        return execute_gateway_arguments(current_service_name, current_forward_arguments)
    if management_argument_values.tool == 'help':
        if not management_argument_values.service:
            management_argument_parser.print_help()
            for service_command_name, service_description_text in MANAGEMENT_COMMAND_DESCRIPTIONS.items():
                print(f'  {service_command_name}: {service_description_text}')
            print('\n예: python3 tools/manager.py help kimodo generate')
            return 0
        return execute_gateway_arguments(management_argument_values.service,management_argument_values.arguments+['--help'])
    return execute_gateway_arguments(management_argument_values.service,management_argument_values.arguments)


# 작업별 예외가 서비스 기본값보다 우선한다. 단위는 초다.
SERVICE_TIMEOUT_SECONDS = {'agent-hub': 1230, GAME_ADMIN_SERVICE: 120, 'story-editor': 60}
COMMAND_TIMEOUT_SECONDS = {'palette-resize': 90, 'sheet-update': 90}
DEFAULT_TIMEOUT_SECONDS = 30
CAPTURE_COMMAND_NAME = 'capture'
MAP_ASSET_SERVICE = 'map-assets'
LONG_MAP_OPERATIONS = frozenset({
    'map-edit-save', 'city-edit-save', 'database-sync', 'palette-editor', 'building-replace-preview', 'building-replace',
})
WRITER_TOKEN_COMMAND = 'writer-token'
WRITER_STATE_COMMAND = 'writer-state'
WRITER_TOKEN_ONLY_OPERATIONS = frozenset({
    'writer-history-observe', 'writer-cancel', 'writer-material-page', 'writer-story-scene',
})


def _management_timeout_seconds(service_command_name: str, operation_command_name: str) -> int:
    if service_command_name == MAP_ASSET_SERVICE and operation_command_name in LONG_MAP_OPERATIONS:
        return 90
    if operation_command_name in COMMAND_TIMEOUT_SECONDS:
        return COMMAND_TIMEOUT_SECONDS[operation_command_name]
    if service_command_name in SERVICE_TIMEOUT_SECONDS:
        return SERVICE_TIMEOUT_SECONDS[service_command_name]
    return 180 if operation_command_name == CAPTURE_COMMAND_NAME else DEFAULT_TIMEOUT_SECONDS


def _read_management_error(management_http_error: urllib.error.HTTPError) -> str:
    """한 바이트를 더 읽어 잘린 본문을 구분한다. 불완전한 JSON은 원문 일부만 표시한다."""
    with management_http_error:
        response_error_bytes = management_http_error.read(MAX_ERROR_RESPONSE_BYTES + 1)
    response_error_text = response_error_bytes[:MAX_ERROR_RESPONSE_BYTES].decode(errors='replace')
    if len(response_error_bytes) > MAX_ERROR_RESPONSE_BYTES:
        return response_error_text + ' … (오류 응답 일부만 표시)'
    try:
        response_error_document = json.loads(response_error_text)
    except ValueError:
        return response_error_text
    if isinstance(response_error_document, dict):
        return str(response_error_document.get('error', response_error_text))
    return response_error_text


def call_management_api(server_base_address, request_route_path, request_body_value=None, expect_json_response=True):
    """호환 경로를 통합 POST 요청으로 전송한다. 응답을 받지 못해도 변경 명령을 자동 재시도하지 않는다."""
    request_header_values = {'Origin': server_base_address, 'Content-Type': 'application/json'}
    if request_body_value is not None:
        # 작가 세션 등 추가 네트워크 요청을 보내기 전에 잘못된 JSON 입력을 거절한다.
        json.dumps(request_body_value, ensure_ascii=False, allow_nan=False).encode()
    request_method_value = 'POST' if request_body_value is not None else 'GET'
    command_envelope_parts = identify_management_command(request_route_path, request_method_value, request_body_value)
    if command_envelope_parts is None:
        raise ValueError('지원하지 않는 관리 명령 경로')
    service_command_name, operation_command_name, command_payload_value = command_envelope_parts
    if service_command_name == WRITER_AGENT_SERVICE and operation_command_name in WRITER_PAYLOAD_COMMAND_NAMES:
        writer_session_command = (
            WRITER_TOKEN_COMMAND if operation_command_name in WRITER_TOKEN_ONLY_OPERATIONS else WRITER_STATE_COMMAND
        )
        current_writer_state = execute_management_command(WRITER_AGENT_SERVICE, writer_session_command, {}, server_base_address)
        request_header_values['X-Writer-Token'] = current_writer_state['csrf_token']

    request_route_path = MANAGEMENT_COMMAND_PATH
    command_request_body = {
        'service': service_command_name,
        'command': operation_command_name,
        'payload': command_payload_value,
    }
    management_request_value = urllib.request.Request(
        server_base_address + request_route_path,
        data=json.dumps(command_request_body, ensure_ascii=False, allow_nan=False).encode(),
        headers=request_header_values,
    )
    current_request_started = time.monotonic()
    current_command_timeout = _management_timeout_seconds(service_command_name, operation_command_name)
    try:
        with urllib.request.urlopen(management_request_value, timeout=current_command_timeout) as management_response_handle:
            response_body_text = management_response_handle.read().decode()
        return json.loads(response_body_text) if expect_json_response else response_body_text
    except urllib.error.HTTPError as management_http_error:
        response_error_text = _read_management_error(management_http_error)
        raise ValueError(f'관리 API 오류 ({management_http_error.code}): {response_error_text}') from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as management_connection_error:
        current_failure_reason = getattr(management_connection_error, 'reason', management_connection_error)
        current_connection_record = {
            'service': service_command_name, 'command': operation_command_name,
            'gateway': server_base_address, 'method': 'POST', 'route': request_route_path,
            'elapsed_seconds': round(time.monotonic() - current_request_started, 3),
            'error_type': type(current_failure_reason).__name__, 'reason': str(current_failure_reason),
        }
        # 요청 본문·인증 헤더는 기록하지 않는다. GUI/CLI 실행 로그에 같은 진단을 남긴다.
        print(f'{datetime.now().astimezone().isoformat()}/management-client/connection-failed '
              + json.dumps(current_connection_record, ensure_ascii=False), file=sys.stderr, flush=True)
        raise ValueError(
            f'관리 게이트웨이 연결 실패: {server_base_address} · {service_command_name}/{operation_command_name} · '
            f'{type(current_failure_reason).__name__}: {current_failure_reason}. '
            'GUI 서버와 별도로 게이트웨이 실행·포트를 확인하세요. '
            '실행: scripts/workflow.sh gateway --watch · 로그: .tmp/gateway-server-logs/. '
            '요청은 자동 재전송하지 않았습니다. 생성 요청이었다면 이력을 확인한 뒤 재시도하세요.'
        ) from management_connection_error

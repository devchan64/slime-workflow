"""프론트엔드 검수 번들과 워크플로 스냅샷이 공유하는 경로·형식."""

BUNDLE_DIRECTORY = 'ui-review'
BUNDLE_KIND = 'slime-ui-review'
MANIFEST_FILENAME = 'manifest.json'
SNAPSHOT_SOURCE_FILENAME = 'ui-review-source.json'
BUNDLE_GLOB = f'*/{BUNDLE_DIRECTORY}'
MANIFEST_GLOB = f'{BUNDLE_GLOB}/{MANIFEST_FILENAME}'
SOURCE_GLOB = f'*/{SNAPSHOT_SOURCE_FILENAME}'

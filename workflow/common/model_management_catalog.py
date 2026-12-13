"""모델 관리 화면과 공용 관측이 공유하는 모델 서비스 목록."""

MODEL_PREPARATION_SERVICES = (
    ('AnimationGPT · 모델 파일', 'animationgpt'),
    ('Qwen3.8 27B IQ4_XS · Hermes·작가 AI', 'hermes-model'),
    ('Qwen Image 2.1', 'prop-generator'),
    ('Qwen 2.1 표정 LoRA', 'expression-lora'),
    ('LightX2V · 추론 런타임 (lightx2v.infer)', 'lightx2v-runtime'),
    ('LightX2V · Qwen-Image-Layered 실행 설정', 'lightx2v-qwen-layered'),
    ('Qwen-Image-Layered · RGBA 레이어 분리', 'qwen-image-layered'),
    ('Kimodo', 'kimodo'),
    ('MiniMax H3 이미지 · 파일 상태', 'minimax-h3-image'),
    ('MiniMax Qwen3VL INT8 · Samba 복원', 'minimax-h3-int8-encoder'),
    ('MiniMax H3 Ref2VA · 라이선스 문서', 'minimax-h3-ref2va-licenses'),
    ('MiniMax H3 Image · 라이선스 문서', 'minimax-h3-image-licenses'),
    ('MiniMax H3 공유 VAE·Turbo · 라이선스 문서', 'minimax-h3-i2v-licenses'),
    ('DWPose 포즈 모델', 'dwpose'),
    ('HeartMuLa', 'music-heartmula'),
    ('Dasheng-AudioGen', 'sfx-dasheng-audiogen'),
    ('작가 AI', 'writer-agent'),
    ('TranslateGemma 4B', 'prompt-translation'),
)

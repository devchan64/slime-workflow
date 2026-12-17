"""Radeon 8060S에서 검증한 See-through VAE 전용 SDPA 경로."""


def install_vae_attention(vae, architecture):
    """다른 모델, UNet 및 다른 헤드 크기의 연산 경로는 보존한다."""
    if architecture.split(':')[0] != 'gfx1151':
        return []
    from torch.nn.attention import SDPBackend, sdpa_kernel

    class MathProcessor:
        def __init__(self, processor):
            self.processor = processor

        def __call__(self, attn, hidden_states, encoder_hidden_states=None, attention_mask=None, temb=None):
            with sdpa_kernel(SDPBackend.MATH):
                return self.processor(attn, hidden_states, encoder_hidden_states=encoder_hidden_states,
                                      attention_mask=attention_mask, temb=temb)

    selected = []
    for name, module in vae.named_modules():
        if (name.startswith(('encoder.mid_block.attentions.', 'decoder.mid_block.attentions.'))
                and getattr(module, 'heads', None) == 1 and module.to_q.out_features == 512):
            module.set_processor(MathProcessor(module.processor))
            selected.append(name)
    if len(selected) != 2:
        raise RuntimeError(f'See-through VAE D512 어텐션 구성을 확인하세요 · {selected}')
    return selected

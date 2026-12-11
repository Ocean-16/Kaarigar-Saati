"""Official language-specific VITS voices, no reference or user voice cloning."""
from functools import lru_cache
import hashlib
import json
import io
import unicodedata

import numpy as np


@lru_cache(maxsize=3)
def load_mms(language):
    from .speech import _models_dir, VoiceSetupError
    from .download_mms import MODELS, FILES
    if language not in MODELS: raise VoiceSetupError('MMS language is not configured.')
    root=_models_dir()/'mms';folder=root/language
    manifest_path=root/'manifest.json'
    if not manifest_path.is_file(): raise VoiceSetupError('Run python -m voice.download_mms first.')
    manifest=json.loads(manifest_path.read_text())
    for name in FILES:
        path=folder/name;record=manifest.get(language+'/'+name,{})
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=record.get('sha256'):
            raise VoiceSetupError('MMS files are missing or modified. Run python -m voice.download_mms.')
    import torch
    from transformers import VitsModel, AutoTokenizer
    # The implementation is the installed Transformers library, no remote code.
    tokenizer=AutoTokenizer.from_pretrained(str(folder),local_files_only=True,trust_remote_code=False)
    model=VitsModel.from_pretrained(str(folder),local_files_only=True,use_safetensors=True).eval()
    return tokenizer,model


def synthesize_mms(text,language):
    import torch
    import soundfile as sf
    from .speech import _LOCK, VoiceSetupError
    with _LOCK, torch.inference_mode(), torch.random.fork_rng():
        tokenizer,model=load_mms(language)
        torch.manual_seed(0)
        # The upstream tokenizer silently removes unknown characters. Reject
        # unsupported letters/digits instead of dropping prices or names.
        normalized = tokenizer.normalize_text(unicodedata.normalize('NFC',text))
        if any(unicodedata.category(c)[0] in 'LMN' and c not in tokenizer.encoder for c in normalized):
            raise ValueError('This voice cannot pronounce some letters or numbers. Use language-specific words or the DhVaani voice.')
        encoded=tokenizer(text,return_tensors='pt')
        ids=encoded['input_ids']
        if not ids.numel() or bool((ids==tokenizer.unk_token_id).any()):
            raise ValueError('This voice cannot pronounce some characters. Spell numbers and abbreviations in the selected language.')
        waveform=model(**encoded).waveform[0].float().cpu().numpy()
    if not len(waveform) or not np.isfinite(waveform).all():
        raise VoiceSetupError('The speech model did not produce valid audio.')
    buffer=io.BytesIO();sf.write(buffer,waveform,model.config.sampling_rate,format='WAV',subtype='PCM_16')
    return buffer.getvalue()

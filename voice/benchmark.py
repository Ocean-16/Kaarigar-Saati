"""Opt-in end-to-end local benchmarks on existing, explicitly labeled fixtures."""
import argparse
from contextlib import ExitStack
from dataclasses import asdict
import json
from pathlib import Path
import time
from unittest.mock import patch

import numpy as np

from .audio import decode_audio, encode_audio, mono_for_processing, resample_audio
from .evaluation import latency_metrics, transcription_metrics
from .pipeline import VoiceProcessor
from .schemas import ChallengeSpec
from .speech import _models_dir, speak, warmup_speech
from .transport import prepare_upload


def run(output, *, repeats=2):
    if not 1 <= repeats <= 10:
        raise ValueError("Use 1–10 benchmark repeats.")
    output = Path(output);output.mkdir(parents=True, exist_ok=True)
    repo = _models_dir().parent
    files = repo / 'voice/output/model-smoke'
    warm_started = time.perf_counter()
    warmup_speech(prime=True)
    warmup_ms = (time.perf_counter() - warm_started) * 1000
    processor = VoiceProcessor()
    reference = _models_dir()/'references/en.wav'
    decoded = decode_audio(reference);english, _ = mono_for_processing(decoded)
    hi_decoded = decode_audio(_models_dir()/'references/hi.wav')
    hindi, _ = mono_for_processing(hi_decoded)
    first, second = resample_audio(english, decoded.sample_rate_hz), resample_audio(hindi, hi_decoded.sample_rate_hz)
    length = min(len(first), len(second))
    overlap = encode_audio((first[:length]+second[:length])*0.4, 16000)
    sequential = encode_audio(np.r_[first, np.zeros(1600), second], 16000)
    fixtures = [
        ('english-product', reference, 'en', 'synthetic_fixture', {}),
        ('hindi-product', _models_dir()/'references/hi.wav', 'hi', 'synthetic_fixture', {}),
        ('silence', encode_audio(np.zeros(16000),16000), 'hi', 'signal_fixture', {}),
        ('overlapping-voices', overlap, 'en', 'synthetic_mix', {}),
        ('sequential-voices', sequential, 'en', 'synthetic_mix', {}),
    ]
    for name, language, options in [('assamese-capture','as',{}), ('mixed-hi-en','hi',{'mixed_language':True})]:
        path = files/f'{name}.wav'
        if path.exists(): fixtures.append((name,path,language,'synthetic_fixture',options))
    human = repo/'voice/output/human-pilot/hindi-code.wav'
    if human.exists(): fixtures.append(('human-hindi-code',human,'hi','human_development',{'challenge_digits':'0510'}))
    rows = []
    def no_network(*args, **kwargs): raise AssertionError('Network request during local inference')
    # Guard common Python networking entry points after startup. This is an
    # application-level offline check, not an OS firewall or packet capture.
    with ExitStack() as stack:
        for target in ('socket.create_connection','requests.sessions.Session.request','urllib.request.urlopen'):
            stack.enter_context(patch(target, side_effect=no_network))
        for iteration in range(repeats):
            for name, audio, language, source, options in fixtures:
                opts = dict(options)
                if 'challenge_digits' in opts:
                    current = time.time()
                    opts['challenge'] = ChallengeSpec(name,opts.pop('challenge_digits'),current,current+120)
                result = processor.process(audio, language, **opts)
                row = {'case':name,'iteration':iteration,'source':source,'result':result.to_dict()}
                rows.append(row)
                print(json.dumps({'case':name,'iteration':iteration,'status':result.status,
                                  'text':result.transcript,'total_ms':result.timings_ms['total']},ensure_ascii=False),flush=True)
    compact = prepare_upload(reference)
    transport = {'original_wav_bytes':reference.stat().st_size,'compact_flac_bytes':len(compact.audio),
                 'compact_seconds':compact.duration_seconds,'rate_hz':compact.sample_rate_hz,
                 'note':'FLAC is lossless relative to resampled mono PCM16; transport conversion is explicit.'}
    report = {'scope':'Measured on this Mac and these fixtures only. Human clip is a development example, not population accuracy.',
              'warmup_ms':warmup_ms,'python_network_guards':'passed','transport':transport,
              'latency_by_case':{name:latency_metrics([r['result']['timings_ms']['total'] for r in rows if r['case']==name]) for name,*_ in fixtures},
              'results':rows}
    (output/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=Path('voice/output/benchmark'))
    parser.add_argument('--repeats',type=int,default=2)
    args=parser.parse_args();run(args.output,repeats=args.repeats)


if __name__=='__main__':main()

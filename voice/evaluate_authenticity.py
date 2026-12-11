"""Consented local trials with separate development/test operating points.

No missing group is silently counted as zero errors. This runner does not
install thresholds or make account decisions. Reports contain no embeddings.
"""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import time

import numpy as np

from .audio import decode_audio, mono_for_processing, resample_audio
from .authenticity.models import WeSpeakerEncoder, SileroVAD
from .authenticity.speaker import ConsentRecord, enroll_speaker, verify_speaker
from .evaluation import calibrate_threshold, latency_metrics, verification_metrics


def score_partitions(rows):
    """Calibrate only on development; apply frozen threshold to test rows."""
    reports = {}
    for source in sorted({r['source'] for r in rows}):
        group = [r for r in rows if r['source'] == source and r.get('score') is not None]
        failures = sum(r.get('score') is None for r in rows if r['source']==source)
        dev = [r for r in group if r['split'] == 'development']
        genuine = [r['score'] for r in dev if r['genuine']]
        impostor = [r['score'] for r in dev if not r['genuine']]
        if not genuine or not impostor:
            reports[source] = {'status':'insufficient_development_trials','test_far':None,'test_frr':None,
                               'failed_trials':failures}
            continue
        calibration = calibrate_threshold(genuine, impostor)
        test = [r for r in group if r['split'] == 'test']
        observed = verification_metrics([r['score'] for r in test if r['genuine']],
                                        [r['score'] for r in test if not r['genuine']], calibration['threshold'])
        reports[source] = {'development':calibration,'held_out_recording_test':observed,
                           'unique_test_speakers':len({r['speaker_id'] for r in test}),
                           'failed_trials':failures,'rate_scope':'scored trials only; failures are reported separately as abstentions',
                           'warning':'Small local study only. Recording-disjoint does not imply speaker/device-disjoint. Do not use this operating point for account authentication.'}
    return reports


def run(manifest_path, *, encoder=None, vad=None):
    manifest_path = Path(manifest_path).resolve()
    data = json.loads(manifest_path.read_text())
    if data.get('purpose') != 'temporary_local_voice_research':
        raise ValueError('Declare the temporary local research purpose explicitly.')
    encoder, vad = encoder or WeSpeakerEncoder(), vad or SileroVAD()
    speakers, profiles, fingerprints = {}, {}, {}
    current = time.time()

    def audio_at(value, partition):
        path = Path(value)
        if not path.is_absolute(): path = manifest_path.parent/path
        decoded = decode_audio(path);samples,_ = mono_for_processing(decoded)
        canonical = resample_audio(samples,decoded.sample_rate_hz)
        digest = hashlib.sha256((canonical.astype('float64')*32767).round().astype('<i2').tobytes()).hexdigest()
        previous = fingerprints.get(digest)
        if previous is not None and (previous != partition or partition == 'enrollment'):
            raise ValueError('Exact audio reuse crosses enrollment/development/test partitions.')
        fingerprints[digest] = partition
        return path, samples, decoded.sample_rate_hz

    for entry in data.get('speakers', []):
        subject = entry['speaker_id']
        if not isinstance(subject,str) or not subject or subject in speakers:
            raise ValueError('Speaker IDs must be nonempty and unique.')
        if entry.get('source') not in ('human','synthetic_fixture'):
            raise ValueError('Label human and permitted synthetic fixtures separately.')
        consent = ConsentRecord(**entry['consent'])
        consent.validate(subject,current)
        speakers[subject] = (entry,consent)
        paths = []
        for name in entry.get('enrollment',[]):
            path,_,_ = audio_at(name,'enrollment');paths.append(path)
        if paths:
            profiles[subject] = enroll_speaker(paths,subject_id=subject,consent=consent,
                                               encoder=encoder,vad=vad,now=current)
    # Validate all trial metadata and leakage before scoring any test rows.
    prepared, ids = [], set()
    for trial in data.get('trials',[]):
        if trial['id'] in ids: raise ValueError('Trial IDs must be unique.')
        ids.add(trial['id'])
        if trial['split'] not in ('development','test'): raise ValueError('Use development/test trial splits.')
        speaker, claimed = trial['speaker_id'],trial['claimed_subject_id']
        if speaker not in speakers or claimed not in profiles: raise ValueError('Each speaker needs consent and each claimed subject needs enrollment.')
        entry,consent = speakers[speaker];consent.validate(speaker,current)
        path,samples,rate = audio_at(trial['audio'],trial['split'])
        prepared.append((trial,entry,samples,rate))
    rows = []
    for trial,entry,samples,rate in prepared:
        started=time.perf_counter()
        row={'id':trial['id'],'speaker_id':trial['speaker_id'],'claimed_subject_id':trial['claimed_subject_id'],
             'source':entry['source'],'split':trial['split'],'genuine':trial['speaker_id']==trial['claimed_subject_id'],
             'language':trial.get('language'),'device':trial.get('device'),'condition':trial.get('condition','live'),
             'score':None}
        try:
            speakers[trial['speaker_id']][1].validate(trial['speaker_id'],time.time())
            activity = vad.analyze(samples,rate)
            if activity.speech_duration_seconds is None or activity.speech_duration_seconds < 1.5:
                raise ValueError('At least 1.5 seconds of detected speech is required.')
            assessment=verify_speaker(samples,rate,profiles[trial['claimed_subject_id']],
                                      subject_id=trial['claimed_subject_id'],encoder=encoder)
            row['score']=assessment.score
            row['assessment']=asdict(assessment)
        except (ValueError,RuntimeError) as error:
            row['error']=type(error).__name__
        row['latency_ms']=(time.perf_counter()-started)*1000
        rows.append(row)
    return {'scope':'Consented local research; no identity verdict and no installed threshold.',
            'speaker_model':encoder.model_id,'metrics':score_partitions(rows),
            'latency':latency_metrics([r['latency_ms'] for r in rows]),'trials':rows,
            'limits':'Only exact canonical PCM leakage is checked. Include varied devices, languages, noise and more people before interpreting rates.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest',type=Path);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();report=run(args.manifest)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report['metrics'],indent=2))


if __name__=='__main__':main()

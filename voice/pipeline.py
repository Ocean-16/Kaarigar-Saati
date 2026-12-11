"""One bounded, synchronous backend entry point; authorization is never decided here."""
from dataclasses import replace
from time import perf_counter
import logging
import threading
import unicodedata

import numpy as np

from .audio import decode_audio, encode_audio, mono_for_processing, resample_audio
from .commands import detect_command
from .challenge import validate_challenge
from .denoise import reduce_stationary_noise
from .features import extract_spectral_features
from .normalize import normalization_details
from .preprocessing import measure_audio_quality
from .resources import get_language_pack, get_prompt
from .schemas import Assessment, AuthenticityAssessment, LanguageInfo, VoiceIssue, VoiceResult
from .speech import UnclearSpeechError, VoiceSetupError, transcribe_details
from .authenticity.models import AASISTDetector, ModelUnavailable, SileroVAD, WeSpeakerEncoder
from .authenticity.replay import ReplayGuard
from .authenticity.speaker import verify_speaker


def _scripts(text):
    found = set()
    for char in text:
        if unicodedata.category(char).startswith("L"):
            name = unicodedata.name(char, "")
            found.add(next((s for s in ("LATIN", "DEVANAGARI", "BENGALI") if s in name), "OTHER"))
    return tuple(sorted(found))


class VoiceProcessor:
    def __init__(self, *, recognizer=transcribe_details, vad=None, speaker_encoder=None,
                 synthetic_detector=None, acoustic_replay_detector=None, replay_guard=None,
                 overlap_detector=None):
        self.recognizer = recognizer
        self.vad = vad or SileroVAD()
        self.speaker_encoder = speaker_encoder or WeSpeakerEncoder()
        self.synthetic_detector = synthetic_detector or AASISTDetector()
        self.acoustic_replay_detector = acoustic_replay_detector
        self.replay_guard = replay_guard or ReplayGuard()
        if overlap_detector is None:
            from .authenticity.overlap import OverlapDetector
            overlap_detector = OverlapDetector()
        self.overlap_detector = overlap_detector
        self._lock = threading.Lock()

    def process(self, audio, language, *, noise_reference=None, mixed_language=False, cross_check=False,
                challenge=None, subject_id=None, speaker_profile=None, speaker_policy=None,
                synthetic_policy=None, acoustic_replay_policy=None, speaker_change_policy=None,
                assess_authenticity=False, assessment_level="research", now=None):
        options = dict(noise_reference=noise_reference, mixed_language=mixed_language, cross_check=cross_check,
                       challenge=challenge, subject_id=subject_id, speaker_profile=speaker_profile,
                       speaker_policy=speaker_policy, synthetic_policy=synthetic_policy,
                       acoustic_replay_policy=acoustic_replay_policy, speaker_change_policy=speaker_change_policy,
                       assess_authenticity=assess_authenticity, assessment_level=assessment_level, now=now)
        entered = perf_counter()
        with self._lock:
            queue_ms = (perf_counter() - entered) * 1000
            result = self._process(audio, language, **options)
        timings = {**result.timings_ms, "queue_wait": round(queue_ms, 3),
                   "total": round((perf_counter() - entered) * 1000, 3)}
        return replace(result, timings_ms=timings)

    def _process(self, audio, language, *, noise_reference=None, mixed_language=False, cross_check=False,
                 challenge=None, subject_id=None, speaker_profile=None, speaker_policy=None,
                 synthetic_policy=None, acoustic_replay_policy=None, speaker_change_policy=None,
                 assess_authenticity=False, assessment_level="research", now=None):
        pack = get_language_pack(language)
        result = VoiceResult("error", LanguageInfo(pack["code"], review_status=pack.get("review_status", "unreviewed")))
        started = perf_counter()
        timings, warnings = {}, []

        def timed(name, function):
            begin = perf_counter()
            try:
                return function()
            finally:
                timings[name] = round((perf_counter() - begin) * 1000, 3)

        def finish(**changes):
            timings["total"] = round((perf_counter() - started) * 1000, 3)
            return replace(result, timings_ms=dict(timings), warnings=tuple(warnings), **changes)

        try:
            if assessment_level not in ("verification", "research"):
                raise ValueError("Choose verification or research assessment level.")
            decoded = timed("decode", lambda: decode_audio(audio))
            quality = measure_audio_quality(decoded.samples, decoded.sample_rate_hz)
            result = replace(result, quality=quality)
            raw, channel_warnings = mono_for_processing(decoded)
            warnings.extend(channel_warnings)
            if "silence" in quality.issues or "very_quiet" in quality.issues:
                raise UnclearSpeechError("No clear audible speech.")
            if "possible_clipping" in quality.issues:
                warnings.append("possible_clipping; move away from the microphone")
            rate = decoded.sample_rate_hz
            activity = None
            try:
                activity = timed("speech_activity", lambda: self.vad.analyze(raw, rate))
                result = replace(result, activity=activity,
                                 quality=replace(quality, speech_duration_seconds=activity.speech_duration_seconds))
                if activity.status == "no_speech":
                    raise UnclearSpeechError("No speech detected. Record one speaker again.")
            except ModelUnavailable:
                warnings.append("speech_activity_unavailable; audio energy alone does not prove speech")
            features = timed("spectral_features", lambda: extract_spectral_features(raw, rate))
            result = replace(result, spectral_features=features)
            overlap = Assessment("not_assessed", reason="verification_mode")
            if assessment_level == "research":
                try:
                    details = timed("overlapping_speech", lambda: self.overlap_detector.analyze(raw, rate))
                    overlap = Assessment(details.status, details.method, details.overlap_duration_seconds,
                                         "overlap_duration_seconds", reason=details.reason)
                    result = replace(result, authenticity=replace(result.authenticity, overlapping_speech=overlap),
                                     processing={"overlap_segments": details.segments,
                                                 "max_window_local_speakers": details.max_local_speakers})
                    if details.status in ("possible_overlap", "possible_multiple_speakers"):
                        return finish(status="retry", retry_prompt=get_prompt("multiple_speakers", pack["code"]))
                except ModelUnavailable:
                    overlap = Assessment("unavailable", reason="overlap_model_not_installed")
                    warnings.append("overlap_analysis_unavailable")
                except Exception as error:
                    overlap = Assessment("unavailable", reason="model_inference_failed:" + type(error).__name__)
                    warnings.append("overlap_analysis_unavailable")
            noise = None
            if noise_reference is not None:
                noise_decoded = decode_audio(noise_reference)
                noise, _ = mono_for_processing(noise_decoded)
                noise = resample_audio(noise, noise_decoded.sample_rate_hz, rate)
                try:
                    noise_activity = self.vad.analyze(noise, rate)
                    if noise_activity.speech_duration_seconds and noise_activity.speech_duration_seconds > 0.1:
                        raise ValueError("The background reference contains detected speech. Record background only.")
                except ModelUnavailable:
                    warnings.append("background_reference_speech_check_unavailable")
            cleaned, info = timed("noise_reduction", lambda: reduce_stationary_noise(raw, rate, noise))
            result = replace(result, noise_reduction=info,
                             processed_quality=measure_audio_quality(cleaned, rate))
            # Endpoint only recognition audio. Keep internal pauses and retain
            # original, un-denoised audio for quality/authenticity evidence.
            start, end = 0, len(cleaned)
            if activity and activity.segments:
                start = max(0, int((activity.segments[0][0] - 0.15) * rate))
                end = min(len(cleaned), int((activity.segments[-1][1] + 0.15) * rate))
            processing = {**result.processing, "recognition_start_seconds": start / rate,
                          "recognition_end_seconds": end / rate, "assessment_level": assessment_level,
                          "authenticity_requested": assess_authenticity}
            result = replace(result, processing=processing)
            metadata = timed("transcribe", lambda: self.recognizer(encode_audio(cleaned[start:end], rate), pack["code"],
                                                                   mixed_language=mixed_language,
                                                                   cross_check=cross_check,
                                                                   purpose="challenge" if challenge is not None else "conversation"))
            text = metadata["text"] if isinstance(metadata, dict) else metadata
            if not isinstance(text, str) or not text.strip():
                raise UnclearSpeechError("Speech was unclear. Please record again.")
            detected = metadata.get("detected_language") if isinstance(metadata, dict) else None
            language_info = replace(result.language, detected=detected,
                                    detection_method="whisper_auto" if detected else "not_available",
                                    observed_scripts=_scripts(text))
            parse_language = detected if mixed_language and detected in ("en", "hi") else pack["code"]
            if mixed_language and "DEVANAGARI" in language_info.observed_scripts:
                parse_language = "hi"  # Parser routing only; not claimed language detection.
            normalized = normalization_details(text, parse_language)
            command = detect_command(text, parse_language)
            result = replace(result, transcript=text, normalized_text=normalized["normalized"],
                             normalization=normalized, command=command, language=language_info,
                             recognition=metadata if isinstance(metadata, dict) else None)
            if challenge is not None:
                result = replace(result, challenge=timed("challenge", lambda: validate_challenge(text, challenge, pack["code"], now=now)))
            authenticity = AuthenticityAssessment(overlapping_speech=overlap)
            if assess_authenticity:
                synthetic = Assessment("not_requested", reason="verification_mode")
                acoustic = Assessment("not_requested", reason="verification_mode")
                if assessment_level == "research":
                    synthetic = self._score_detector(self.synthetic_detector, raw, rate, synthetic_policy,
                                                  "suspected_synthetic", "candidate_bona_fide", timed, "synthetic_voice")
                    replay_detector = self.acoustic_replay_detector
                    if replay_detector is None:
                        from .authenticity.replay_lcnn import AcousticReplayDetector
                        replay_detector = AcousticReplayDetector()
                    acoustic = self._score_detector(replay_detector, raw, rate, acoustic_replay_policy,
                                                     "suspected_acoustic_replay", "candidate_live", timed, "acoustic_replay")
                speaker = Assessment("not_requested")
                if speaker_profile is not None:
                    try:
                        if activity is None or activity.speech_duration_seconds is None or activity.speech_duration_seconds < 1.5:
                            raise ValueError("insufficient_detected_speech_for_speaker_comparison")
                        speaker = timed("speaker", lambda: verify_speaker(raw, rate, speaker_profile,
                                        subject_id=subject_id, encoder=self.speaker_encoder, policy=speaker_policy, now=now))
                    except (ModelUnavailable, ValueError) as error:
                        speaker = Assessment("unavailable", reason=str(error))
                    except Exception as error:
                        speaker = Assessment("unavailable", reason="model_inference_failed:" + type(error).__name__)
                replay = Assessment("not_requested")
                if challenge is not None and subject_id:
                    replay = self.replay_guard.check(raw, rate, subject_id=subject_id)
                multiple = self._speaker_changes(raw, rate, activity, speaker_change_policy, timed) if assessment_level == "research" else Assessment("not_assessed", reason="verification_mode")
                authenticity = AuthenticityAssessment(speaker, synthetic, replay, multiple, acoustic,
                                                      overlapping_speech=overlap)
            result = replace(result, authenticity=authenticity)
            if result.challenge and result.challenge.status != "matched":
                prompt = get_prompt("challenge_" + result.challenge.status, pack["code"])
                return finish(status="retry", retry_prompt=prompt or get_prompt("challenge_unclear", pack["code"]))
            if authenticity.multiple_speakers.status == "possible_multiple_speakers":
                return finish(status="retry", retry_prompt=get_prompt("multiple_speakers", pack["code"]))
            if command["needs_confirmation"]:
                return finish(status="needs_confirmation", retry_prompt=command.get("prompt"))
            if challenge is None and normalized.get("clarifications"):
                clarification = normalized["clarifications"][0]
                prompt = clarification.get("prompt")
                if not prompt:
                    template = get_prompt("confirm_transcript", pack["code"])
                    prompt = template.format(text=text) if template else None
                return finish(status="needs_confirmation", retry_prompt=prompt)
            if isinstance(metadata, dict) and (metadata.get("disagreement") or metadata.get("requires_readback")):
                warnings.append("mixed_language_recognizers_disagree; review transcript and any prices" if metadata.get("disagreement")
                                else "single_pass_mixed_language; confirm transcript and any prices")
                template = get_prompt("confirm_transcript", pack["code"])
                return finish(status="needs_confirmation", retry_prompt=template.format(text=text) if template else None)
            return finish(status="ok")
        except UnclearSpeechError:
            return finish(status="retry", retry_prompt=get_prompt("unclear_speech", pack["code"]),
                          errors=(VoiceIssue("unclear_speech", "Please record one speaker clearly and try again."),))
        except VoiceSetupError:
            return finish(status="error", errors=(VoiceIssue("model_setup_required", "Speech models or reference voices need setup."),))
        except ValueError as error:
            return finish(status="retry", retry_prompt=get_prompt("unclear_speech", pack["code"]),
                          errors=(VoiceIssue("invalid_audio_or_context", str(error)),))
        except Exception:
            logging.getLogger(__name__).exception("Voice processing failed; no authorization decision made")
            return finish(status="error", errors=(VoiceIssue("processing_failed", "Voice processing could not finish. Try again or contact a helper."),))

    @staticmethod
    def _score_detector(detector, samples, rate, policy, negative, positive, timed, name):
        try:
            score = timed(name, lambda: detector.score(samples, rate))
            if not np.isfinite(score):
                raise ValueError("Non-finite detector score.")
            if policy is None:
                return Assessment("uncalibrated", detector.model_id, score, "bona_fide_logit",
                                  reason="raw research score; no evaluated threshold")
            policy.validate()
            return Assessment(positive if score >= policy.threshold else negative, detector.model_id,
                              score, "bona_fide_logit", policy.threshold, policy.calibration_id,
                              "supplementary_research_evidence")
        except (ModelUnavailable, ValueError) as error:
            return Assessment("unavailable", reason=str(error))
        except Exception as error:
            return Assessment("unavailable", reason="model_inference_failed:" + type(error).__name__)

    def _speaker_changes(self, samples, rate, activity, policy, timed):
        if activity is None or not activity.segments:
            return Assessment("unavailable", reason="speech_segments_required")
        pieces = []
        for start, end in activity.segments:
            for offset in np.arange(start, end - 1.99, 2):
                piece = samples[round(offset * rate):round(min(end, offset + 3) * rate)]
                if len(piece) >= rate * 2:
                    pieces.append(piece)
        if len(pieces) < 2:
            return Assessment("not_assessed", reason="need_two_speech_windows; overlapping_speech_not_assessed")
        # Bound work on long clips while covering early/middle/late speech.
        pieces = [pieces[i] for i in np.unique(np.linspace(0, len(pieces) - 1, min(6, len(pieces))).astype(int))]
        try:
            embeddings = timed("speaker_changes", lambda: [self.speaker_encoder.encode(p, rate) for p in pieces])
            similarity = float(min(np.clip(np.dot(a, b), -1, 1) for i, a in enumerate(embeddings) for b in embeddings[i + 1:]))
            if policy is None:
                return Assessment("uncalibrated", "speaker_window_comparison", similarity,
                                  "minimum_cosine_similarity", reason="speaker changes only; overlap not assessed")
            policy.validate(-1, 1)
            return Assessment("possible_multiple_speakers" if similarity < policy.threshold else "no_change_flagged",
                              "speaker_window_comparison", similarity, "minimum_cosine_similarity",
                              policy.threshold, policy.calibration_id, "overlapping_speech_not_assessed")
        except (ModelUnavailable, ValueError) as error:
            return Assessment("unavailable", reason=str(error))
        except Exception as error:
            return Assessment("unavailable", reason="model_inference_failed:" + type(error).__name__)


_DEFAULT = None
_DEFAULT_LOCK = threading.Lock()


def process_audio(audio, language, **options):
    """Convenience API. Instantiate VoiceProcessor once for explicit backend configuration."""
    global _DEFAULT
    if _DEFAULT is None:
        with _DEFAULT_LOCK:
            if _DEFAULT is None:
                _DEFAULT = VoiceProcessor()
    return _DEFAULT.process(audio, language, **options)

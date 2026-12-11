import unittest
import numpy as np
from voice.audio import decode_audio, encode_audio
from voice.transport import prepare_upload


class TransportTests(unittest.TestCase):
    def test_compact_transport_preserves_duration_and_original(self):
        samples = np.sin(2 * np.pi * 300 * np.arange(48000) / 48000) * 0.2
        original = encode_audio(samples, 48000)
        result = prepare_upload(original)
        self.assertLess(len(result.audio), len(original) / 2)
        self.assertEqual(result.sample_rate_hz, 16000)
        self.assertEqual(result.original_sample_rate_hz, 48000)
        self.assertEqual(result.content_type, 'audio/flac')
        self.assertEqual(result.duration_seconds, 1)
        decoded = decode_audio(result.audio)
        self.assertEqual(decoded.samples.shape, (16000, 1))
        self.assertEqual(decode_audio(original).sample_rate_hz, 48000)

    def test_different_stereo_speakers_are_not_hidden(self):
        time = np.arange(16000) / 16000
        samples = np.column_stack([np.sin(2 * np.pi * f * time) * 0.2 for f in (300, 500)])
        with self.assertRaises(ValueError): prepare_upload(encode_audio(samples, 16000))

    def test_invalid_format_rejected(self):
        with self.assertRaises(ValueError): prepare_upload(encode_audio(np.zeros(16000), 16000), format='MP3')


if __name__ == '__main__': unittest.main()

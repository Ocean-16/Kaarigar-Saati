from pathlib import Path
import tempfile
import unittest
import numpy as np
from voice.audio import encode_audio
from voice.response_cache import read_cached, static_prompt_path, write_cached


class ResponseCacheTests(unittest.TestCase):
    def test_only_fixed_prompts_are_persisted_and_reference_changes_invalidate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory);(root/'tts').mkdir();(root/'tts/model.safetensors').write_bytes(b'model')
            ref = root/'reference.wav';ref.write_bytes(b'permitted synthetic reference')
            text = root/'reference.txt';text.write_text('reference transcript')
            pack = {'code':'en','prompts':{'retry':'Please repeat.','confirm':'I heard {text}.'}}
            path = static_prompt_path(root, 'Please repeat.', pack, ref, text)
            self.assertIsNotNone(path)
            self.assertNotEqual(path, static_prompt_path(root, 'Please repeat.', pack, ref, text, num_steps=8))
            self.assertIsNone(static_prompt_path(root, 'Private product story', pack, ref, text))
            self.assertIsNone(static_prompt_path(root, 'I heard {text}.', pack, ref, text))
            audio = encode_audio(np.zeros(1600), 16000)
            write_cached(path, audio)
            self.assertEqual(read_cached(path), audio)
            self.assertNotIn('Please', path.name)
            ref.write_bytes(b'new permitted reference')
            self.assertNotEqual(path, static_prompt_path(root, 'Please repeat.', pack, ref, text))

    def test_corrupt_or_missing_cache_is_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'corrupt.wav';path.write_bytes(b'not a wave')
            self.assertIsNone(read_cached(path))
            self.assertIsNone(read_cached(None))


if __name__ == '__main__': unittest.main()

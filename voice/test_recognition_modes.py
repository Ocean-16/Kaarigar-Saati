import unittest
from unittest.mock import Mock, patch
import numpy as np
from voice.audio import encode_audio
from voice.speech import transcribe_details


class RecognitionModeTests(unittest.TestCase):
    def setUp(self):
        self.audio = encode_audio(np.sin(np.arange(16000)*0.1)*0.2,16000)

    def test_fast_mixed_is_one_decode_with_explicit_readback(self):
        model=Mock();model.transcribe.return_value=['यह handmade basket है']
        with patch('voice.speech._load_model',return_value=model), patch('voice.speech._whisper_result') as second:
            result=transcribe_details(self.audio,'en',mixed_language=True)
        second.assert_not_called()
        self.assertEqual(result['provider'],'sravaani')
        self.assertTrue(result['requires_readback'])
        self.assertFalse(result['cross_check_performed'])
        self.assertIsNone(result['disagreement'])
        self.assertIsNone(result['detected_language'])
        self.assertEqual(model.transcribe.call_count,1)

    def test_independent_mixed_decode_keeps_disagreement(self):
        model=Mock();model.transcribe.return_value=['पाँच सौ रुपये']
        alternative={'text':'पचास रुपये','detected_language':'hi','provider':'test-double'}
        with patch('voice.speech._load_model',return_value=model), patch('voice.speech._whisper_result',return_value=alternative):
            result=transcribe_details(self.audio,'hi',mixed_language=True,cross_check=True)
        self.assertTrue(result['cross_check_performed'])
        self.assertTrue(result['disagreement'])
        self.assertEqual(result['text'],'पाँच सौ रुपये')
        self.assertEqual(result['alternatives'][0]['text'],'पचास रुपये')


if __name__=='__main__':unittest.main()

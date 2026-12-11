import unittest
from voice.challenge import spoken_digits, validate_challenge
from voice.schemas import ChallengeSpec


class ChallengeTests(unittest.TestCase):
    def setUp(self):
        self.challenge = ChallengeSpec("trusted-id", "0729", 100, 160)

    def test_english_and_leading_zero(self):
        for text in ("zero seven two nine", "oh seven two nine", "0 7 2 9", "0729", "The code is zero seven two nine."):
            with self.subTest(text=text):
                self.assertTrue(validate_challenge(text, self.challenge, "en", now=120).matched)

    def test_indic_digits_and_mixed_words(self):
        for text, language in [("०७२९", "hi"), ("শূন্য সাত দুই ন", "as"),
                               ("শূন্য সাত দুই নয়", "as"), ("जीरो सात two नौ", "hi"), ("০৭২৯", "as")]:
            with self.subTest(text=text):
                self.assertEqual(spoken_digits(text, language), "0729")

    def test_unknown_words_are_not_discarded(self):
        for text in ("do not use zero seven two nine", "zero seven two nine approve", "seventy two nine", "zero seven too nine"):
            self.assertIsNone(spoken_digits(text, "en"))

    def test_length_order_and_repetition_must_match(self):
        for text in ("729", "0792", "00729", "07290", "zero seven two two nine"):
            result = validate_challenge(text, self.challenge, "en", now=120)
            self.assertFalse(result.matched)
            self.assertEqual(result.status, "mismatch")

    def test_expiry_boundary_and_future_issue(self):
        self.assertEqual(validate_challenge("0729", self.challenge, "en", now=160).status, "expired")
        self.assertEqual(validate_challenge("0729", self.challenge, "en", now=99).reason, "not_yet_issued")

    def test_empty_is_unclear_not_mismatch(self):
        result = validate_challenge("", self.challenge, "hi", now=120)
        self.assertIsNone(result.matched)
        self.assertEqual(result.status, "unclear")

    def test_untrusted_or_malformed_challenge_rejected(self):
        for challenge in ({"digits": "0729"}, ChallengeSpec("x", "729", 100, 160),
                          ChallengeSpec("x", "०७२९", 100, 160), ChallengeSpec("x", "0729", 160, 100),
                          ChallengeSpec("x", "0729", float("nan"), 160)):
            with self.subTest(challenge=challenge):
                with self.assertRaises(ValueError):
                    validate_challenge("0729", challenge, "en", now=120)

    def test_result_does_not_echo_expected_secret(self):
        result = validate_challenge("1111", self.challenge, "en", now=120)
        self.assertNotIn("0729", repr(result))


if __name__ == "__main__":
    unittest.main()

import asyncio
import threading
import unittest
from voice.schemas import LanguageInfo, VoiceResult
from voice.service import VoiceService, VoiceBusyError, VoiceTimeoutError


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_event_loop_stays_responsive_and_queue_is_bounded(self):
        entered, release = threading.Event(), threading.Event()
        class BlockingProcessor:
            def process(self, *args, **kwargs):
                entered.set();release.wait(2)
                return VoiceResult('ok', LanguageInfo('hi'), transcript='test double')
        service = VoiceService(processor=BlockingProcessor(), max_pending=1)
        try:
            first = asyncio.create_task(service.process(b'fixture', 'hi'))
            await asyncio.to_thread(entered.wait, 1)
            with self.assertRaises(VoiceBusyError): await service.process(b'fixture', 'hi')
            release.set()
            self.assertEqual((await first).transcript, 'test double')
        finally:
            release.set();service.close()

    async def test_timeout_keeps_running_slot_reserved(self):
        entered, release = threading.Event(), threading.Event()
        class BlockingProcessor:
            def process(self, *args, **kwargs):
                entered.set();release.wait(2)
                return VoiceResult('ok', LanguageInfo('en'))
        service = VoiceService(processor=BlockingProcessor(), max_pending=1)
        try:
            with self.assertRaises(VoiceTimeoutError):
                await service.process(b'fixture', 'en', timeout_seconds=0.03)
            self.assertTrue(entered.is_set())
            with self.assertRaises(VoiceBusyError): await service.process(b'fixture', 'en')
        finally:
            release.set();service.close()

    async def test_invalid_audio_and_closed_service(self):
        service = VoiceService(processor=object())
        with self.assertRaises(ValueError): await service.process(b'', 'en')
        service.close()
        with self.assertRaises(RuntimeError): await service.process(b'fixture', 'en')


if __name__ == '__main__': unittest.main()

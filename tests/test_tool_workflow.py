"""Offline workflow regression tests: no external service, seller or model required."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch
from pathlib import Path
from tempfile import TemporaryDirectory
from io import BytesIO
from PIL import Image
from fastapi.testclient import TestClient
from backend.api import app, agent_factory
from backend.agent_adapter import make_chatbot
from backend.database import db
from agent.llm import LLMError


class ToolWorkflowTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict('os.environ', {'KAARIGAR_DB': str(Path(temp.name) / 'demo.sqlite3')})
        env.start()
        self.addCleanup(env.stop)
        self.pricing = Mock(return_value={'recommended_price': 450, 'simulated': True})
        def factory(owner, market=None, language=None):
            client = Mock()
            client.generate_json.side_effect = LLMError('No model needed for fixture')
            routing = Mock()
            def route(message, *args, **kwargs):
                action = {'take photo': 'capture_photo', 'retake photo': 'retake_photo',
                          'suggest price': 'recommend_price', 'pause': 'pause',
                          'human please': 'escalate', 'resume': 'resume'}.get(message, 'publish_listing')
                return {'route': 'agent_action', 'action': action,
                        'marketplace': '', 'language': language or 'en'}
            routing.route.side_effect = route
            bot = make_chatbot(owner, market, language, client=client, routing=routing)
            bot.extractor = lambda *_: {'name': 'Basket', 'material': 'Bamboo',
                'description': 'Handwoven basket', 'price': 350, 'quantity': 3, 'category': 'Basketry'}
            bot.toolset = replace(bot.toolset, recommend_price=self.pricing)
            return bot
        app.dependency_overrides[agent_factory] = lambda: factory
        self.addCleanup(app.dependency_overrides.pop, agent_factory, None)
        self.http = self.enterContext(TestClient(app))
        self.headers = {'Authorization': 'Bearer ' + self.http.post('/sessions').json()['token']}
        self.other = {'Authorization': 'Bearer ' + self.http.post('/sessions').json()['token']}

    def say(self, message):
        response = self.http.post('/conversation', headers=self.headers, json={
            'message': message, 'market': 'Amazon Karigar', 'language': 'en'})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def upload(self, size=300, color='red', headers=None):
        jpeg = BytesIO()
        Image.new('RGB', (size, size), color=color).save(jpeg, format='JPEG')
        return self.http.post('/images', headers=headers or self.headers, content=jpeg.getvalue()).json()['image_id']

    def attach(self, image, request=None, headers=None):
        payload = {'image_id': image}
        if request is not None:
            payload['request_id'] = request
        return self.http.post('/conversation/photo', headers=headers or self.headers, json=payload)

    def camera(self, response):
        result = response['agent_result']
        self.assertEqual(result['action'], 'upload_image')
        self.assertTrue(result['data']['camera']['user_gesture_required'])
        return result['data']['camera']['request_id']

    def test_full_amazon_demo(self):
        self.assertEqual(self.say('List three baskets: ₹350 each, 3 available')['agent_result']['action'], 'confirm_details')
        price = self.say('suggest price')
        self.assertIn('Demo price', price['reply'])
        self.assertEqual(price['agent_result']['data']['recommended_price'], 450)
        request = self.camera(self.say('yes'))
        photo = self.upload()
        self.assertEqual(self.attach(photo, request, self.other).status_code, 409)
        self.assertEqual(self.attach(photo, request).json()['agent_result']['action'], 'approve_image')
        self.assertEqual(self.say('yes')['agent_result']['action'], 'generate_listing')
        self.assertEqual(self.say('yes')['agent_result']['action'], 'approve_listing')
        proposal = self.say('yes')['agent_result']
        self.assertEqual(proposal['action'], 'submit_listing')
        self.assertEqual(proposal['data']['price'], 350)
        with db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM products').fetchone()[0], 0)
        completed = self.say('yes')['agent_result']
        self.assertEqual(completed['action'], 'completed')
        self.assertTrue(completed['data']['simulated'])
        self.assertFalse(completed['data']['publication_verified'])
        self.assertNotIn('listing_url', completed['data'])
        self.assertEqual(self.say('yes')['agent_result']['data'], completed['data'])
        self.assertEqual(self.attach(self.upload()).status_code, 409)
        with db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM products').fetchone()[0], 1)

    def test_retake_requires_replacement(self):
        request = self.camera(self.say('take photo'))
        old = self.upload()
        self.assertEqual(self.attach(old, request).status_code, 200)
        self.assertEqual(self.say('yes')['agent_result']['action'], 'photo_ready')
        request2 = self.camera(self.say('retake photo'))
        self.assertNotEqual(request, request2)
        self.assertEqual(self.attach(old, request).status_code, 409)
        self.assertEqual(self.attach(old, request2).status_code, 409)
        self.assertEqual(self.camera(self.say('resume')), request2)
        new = self.upload(color='blue')
        self.assertEqual(self.attach(new, request2).json()['agent_result']['action'], 'approve_image')
        self.assertEqual(self.say('yes')['agent_result']['action'], 'photo_ready')

    def test_small_image_and_pause(self):
        request = self.camera(self.say('take photo'))
        small = self.upload(size=20)
        response = self.attach(small, request).json()
        retry = self.camera(response)
        self.assertEqual(response['agent_result']['data']['camera']['mode'], 'retake')
        self.assertEqual(self.attach(small, retry).status_code, 409)
        self.say('pause')
        self.assertEqual(self.attach(self.upload(), retry).status_code, 409)

    def test_rejection_blocks_submission(self):
        self.say('List three baskets: ₹350 each, 3 available')
        request = self.camera(self.say('yes'))
        self.attach(self.upload(), request)
        for _ in range(3):
            self.say('yes')
        self.assertEqual(self.say('no')['agent_result']['action'], 'paused')
        with db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM products').fetchone()[0], 0)
        self.assertEqual(self.say('human please')['agent_result']['action'], 'human_escalation')
        self.assertEqual(self.attach(self.upload()).status_code, 409)

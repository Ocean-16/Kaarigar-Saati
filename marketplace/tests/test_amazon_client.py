import unittest
from unittest.mock import Mock
from urllib.parse import urlparse, parse_qs
from marketplace.amazon_client import AmazonClient
from marketplace.seller_authorization import SellerAuthorization

class TestAmazonClient(unittest.TestCase):
    def test_disabled(self):
        self.assertEqual(AmazonClient('seller').get_listing('sku')['status'], 'live_disabled')
    def test_read(self):
        transport = Mock(return_value=(200, {'summaries': []}))
        result = AmazonClient('seller', mock_transport=transport).get_listing('a/b')
        self.assertTrue(result['success'])
        self.assertTrue(result['simulated'])
        self.assertIn('a%2Fb', transport.call_args.args[1])
        self.assertIsNone(result['product_url'])
    def test_rejection(self):
        client = AmazonClient('seller', mock_transport=Mock(return_value=(200, {'status':'INVALID'})))
        self.assertFalse(client.validate_preview('sku', {'productType':'PRODUCT','attributes':{}})['success'])
    def test_transport_failure(self):
        self.assertFalse(AmazonClient('seller', mock_transport=Mock(side_effect=TimeoutError)).get_listing('sku')['success'])
    def test_schema(self):
        transport = Mock(return_value=(200, {}))
        AmazonClient('seller', mock_transport=transport).product_type_definition('BASKET')
        self.assertIn('/definitions/2020-09-01/productTypes/BASKET', transport.call_args.args[1])
    def test_prepare_never_submits(self):
        transport = Mock()
        result = AmazonClient('seller', mock_transport=transport).prepare_change('sku','PATCH',{'productType':'PRODUCT','patches':[]})
        self.assertFalse(result['executed'])
        transport.assert_not_called()
    def test_state_binding_and_replay(self):
        auth = SellerAuthorization('example')
        state = parse_qs(urlparse(auth.begin('session')).query)['state'][0]
        with self.assertRaises(PermissionError): auth.consume_state('other',state)
        self.assertFalse(auth.consume_state('session',state)['seller_linked'])
        with self.assertRaises(PermissionError): auth.consume_state('session',state)

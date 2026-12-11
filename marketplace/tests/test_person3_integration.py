import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from marketplace.integration import SellerMarketplace, prepare_simulated_listing
from marketplace.simulated_marketplace import SimulatedMarketplace

class TestPerson3Integration(unittest.TestCase):
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.sqlite'
            backend = SimulatedMarketplace(path)
            seller = SellerMarketplace(path, 'test-seller')
            product = SimpleNamespace(name='Test basket', description='Woven basket', category='Home', material='Bamboo', image_path='fixture.jpg', price=500, quantity=3)
            draft = prepare_simulated_listing(product, 'TEST-1')
            self.assertTrue(draft['validation']['valid'])
            self.assertFalse(draft['ready_for_publication'])
            listing = draft['listing']
            with self.assertRaises(PermissionError):
                seller.submit(listing, 'invalid')
            approval = backend.record_approval('test-seller', 'submit', listing, confirmed=True)
            submitted = seller.submit(listing, approval)
            self.assertEqual(submitted['status'], 'submitted')
            backend.simulate_review('test-seller', 'TEST-1', accepted=True)
            self.assertEqual(seller.status('TEST-1')['status'], 'published')
            changes = {'quantity': 2, 'price': 550}
            approval = backend.record_approval('test-seller', 'update', {'sku':'TEST-1','changes':changes}, confirmed=True)
            updated = seller.update('TEST-1', changes, approval)
            self.assertEqual(updated['product']['price'], 550)
            self.assertIsNone(updated['product_url'])
            self.assertEqual(seller.statistics()['published_inventory'], 2)
            with self.assertRaises(KeyError):
                SellerMarketplace(path, 'other').status('TEST-1')
    def test_incomplete_draft(self):
        product = SimpleNamespace(name=None, description=None, category=None, material=None, image_path=None, price=None, quantity=None)
        self.assertFalse(prepare_simulated_listing(product, 'TEST')['validation']['valid'])

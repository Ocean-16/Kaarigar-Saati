import tempfile
import unittest
from pathlib import Path
from marketplace.simulated_marketplace import SimulatedMarketplace
from marketplace.listing_validator import validate_listing

class MarketplaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'test.sqlite'
        self.m = SimulatedMarketplace(self.path)
        self.p = dict(sku='B1', title='Basket', description='Woven basket', category='Home', material='Bamboo', image_path='sample.jpg', price='500.00', quantity=5)
    def submit(self):
        t = self.m.record_approval('seller1','submit',self.p,confirmed=True)
        return self.m.submit_listing('seller1',self.p,t)
    def test_validation(self):
        self.assertTrue(validate_listing(self.p)['valid'])
        self.assertFalse(validate_listing(dict(self.p,quantity=True,price='NaN'))['valid'])
    def test_approval_required(self):
        with self.assertRaises(PermissionError): self.m.submit_listing('seller1',self.p,'missing')
        with self.assertRaises(PermissionError): self.m.record_approval('seller1','submit',self.p)
    def test_snapshot_and_replay(self):
        t = self.m.record_approval('seller1','submit',self.p,confirmed=True)
        with self.assertRaises(PermissionError): self.m.submit_listing('seller1',dict(self.p,price=600),t)
        self.m.submit_listing('seller1',self.p,t)
        with self.assertRaises(PermissionError): self.m.submit_listing('seller1',self.p,t)
    def test_publish_and_persistence(self):
        self.assertEqual(self.submit()['status'],'submitted')
        r = self.m.simulate_review('seller1','B1',accepted=True)
        self.assertEqual(r['status'],'published'); self.assertIsNone(r['product_url'])
        self.assertEqual(SimulatedMarketplace(self.path).get_listing('seller1','B1')['status'],'published')
    def test_rejection(self):
        self.submit(); r = self.m.simulate_review('seller1','B1',accepted=False,reason='Test rejection')
        self.assertEqual(r['status'],'rejected'); self.assertEqual(r['rejection_reason'],'Test rejection')
    def test_update_and_statistics(self):
        self.submit(); self.m.simulate_review('seller1','B1',accepted=True)
        changes = {'price':'550.00','quantity':8}
        t = self.m.record_approval('seller1','update',{'sku':'B1','changes':changes},confirmed=True)
        self.assertEqual(self.m.update_listing('seller1','B1',changes,t)['product']['quantity'],8)
        self.assertEqual(self.m.get_statistics('seller1')['published_inventory'],8)
        self.assertIsNone(self.m.get_statistics('seller1')['sales'])
    def test_seller_isolation(self):
        self.submit()
        with self.assertRaises(KeyError): self.m.get_listing('seller2','B1')
        self.assertEqual(self.m.get_statistics('seller2')['total_listings'],0)
    def test_duplicate(self):
        self.submit(); self.assertEqual(self.submit()['status'],'duplicate_sku')

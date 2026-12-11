import unittest
from datetime import date
from unittest.mock import Mock, patch
from intelligence.market_research import find_comparable_products
from intelligence.material_research import research_material_price
from intelligence.competitor_analysis import analyse_competitors
from intelligence.pricing_engine import recommend_price

class TestMarketPricing(unittest.TestCase):
    def test_price(self):
        r = recommend_price(materials=[{'quantity':2,'unit_price':50}], labour=50, packaging=10, transport=20, fixed_fee=20, fee_percent=10, margin_percent=20)
        self.assertEqual(r['recommended_price'], '285.72')
        self.assertEqual(r['break_even_price'], '222.23')
    def test_invalid(self):
        for fee, margin in [(80,20),(-1,20),('NaN',20)]:
            with self.assertRaises(ValueError):
                recommend_price(materials=[], labour=100, packaging=0, transport=0, fixed_fee=0, fee_percent=fee, margin_percent=margin)
    def test_search(self):
        client=Mock()
        client.search.return_value={'results':[{'url':'https://example.com/item','content':'INR 100'},{'url':'https://example.com.evil.test/item'}]}
        with patch.dict('os.environ', {'SAATI_OFFLINE':'0'}):
            r=find_comparable_products('basket',['example.com'],client=client)
            self.assertEqual(len(r['leads']),1)
            self.assertFalse(r['leads'][0]['verified'])
            self.assertEqual(research_material_price('bamboo','kg',['example.com'],client=client)['status'],'review_required')
    def test_offline(self):
        client=Mock()
        with patch.dict('os.environ', {'SAATI_OFFLINE':'1'}):
            self.assertEqual(find_comparable_products('basket',['example.com'],client=client)['status'],'unavailable')
            client.search.assert_not_called()
    def test_competitors(self):
        q={'url':'https://example.com/a','price':100,'reviewed':True,'comparable':True,'currency':'INR','unit':'item','observed_on':'2026-12-10'}
        r=analyse_competitors([q,q,dict(q,url='https://example.com/b',price=200),dict(q,url='https://example.com/c',reviewed=False)],today=date(2026,12,11))
        self.assertEqual(r['median'],'150')
        self.assertEqual(r['excluded_count'],2)
    def test_empty(self):
        self.assertIsNone(analyse_competitors([])['median'])

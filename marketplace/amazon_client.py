"""Offline SP-API request preparation. No live transport is implemented."""
from urllib.parse import quote
from copy import deepcopy

MARKETPLACE_ID = 'A21TJRUUN4KGV'
ENDPOINT = 'https://sellingpartnerapi-eu.amazon.com'

class AmazonClient:
    def __init__(self, seller_id, *, mock_transport=None):
        if not isinstance(seller_id, str) or not seller_id.strip():
            raise ValueError('Seller ID required')
        self.seller_id = seller_id
        self._transport = mock_transport

    def _request(self, method, path, params, body=None):
        if self._transport is None:
            return {'success': False, 'status': 'live_disabled', 'simulated': False, 'product_url': None}
        try:
            response = self._transport(method, ENDPOINT + path, deepcopy(params), deepcopy(body))
            code, data = response
            accepted = isinstance(data, dict) and data.get('status') != 'INVALID'
            return {'success': 200 <= code < 300 and accepted, 'simulated': True,
                    'http_status': code, 'status': 'mock_response', 'response': data,
                    'product_url': None, 'verified_product_url': False}
        except Exception:
            return {'success': False, 'simulated': True, 'status': 'transport_error', 'product_url': None}

    def _listing_path(self, sku):
        if not isinstance(sku, str) or not sku.strip():
            raise ValueError('SKU required')
        return '/listings/2021-08-01/items/' + quote(self.seller_id, safe='') + '/' + quote(sku, safe='')

    def get_listing(self, sku):
        return self._request('GET', self._listing_path(sku), {'marketplaceIds': MARKETPLACE_ID, 'includedData': 'summaries,issues,offers,fulfillmentAvailability'})

    def product_type_definition(self, product_type):
        return self._request('GET', '/definitions/2020-09-01/productTypes/' + quote(product_type, safe=''), {'marketplaceIds': MARKETPLACE_ID, 'sellerId': self.seller_id, 'requirements': 'LISTING', 'requirementsEnforced': 'ENFORCED'})

    def validate_preview(self, sku, payload):
        if not isinstance(payload, dict) or not isinstance(payload.get('attributes'), dict) or not payload.get('productType'):
            raise ValueError('Amazon productType and attributes required')
        return self._request('PUT', self._listing_path(sku), {'marketplaceIds': MARKETPLACE_ID, 'mode': 'VALIDATION_PREVIEW'}, payload)

    def prepare_change(self, sku, method, payload):
        """Prepare only; does not submit or authorize any commercial change."""
        if method not in ('PUT', 'PATCH') or not isinstance(payload, dict) or not payload.get('productType'):
            raise ValueError('Invalid listing change')
        if method == 'PUT' and not isinstance(payload.get('attributes'), dict):
            raise ValueError('Attributes required')
        if method == 'PATCH' and not isinstance(payload.get('patches'), list):
            raise ValueError('Patches required')
        return {'seller_id': self.seller_id, 'method': method, 'path': self._listing_path(sku), 'params': {'marketplaceIds': MARKETPLACE_ID}, 'body': deepcopy(payload), 'executed': False, 'requires_approval': True}

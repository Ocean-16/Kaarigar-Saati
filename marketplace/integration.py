"""Person 3 boundary. Call only from a trusted, authenticated backend."""
from marketplace.listing_validator import validate_listing
from marketplace.simulated_marketplace import SimulatedMarketplace


def prepare_simulated_listing(product, sku):
    """Convert a confirmed shared ProductData to a local listing draft."""
    listing = {'title': product.name, 'description': product.description,
               'category': product.category, 'material': product.material,
               'image_path': product.image_path, 'price': product.price,
               'quantity': product.quantity, 'sku': sku, 'currency': 'INR'}
    validation = validate_listing(listing)
    return {'listing': listing, 'validation': validation, 'simulated': True,
            'requires_approval': True, 'ready_for_publication': False}


class SellerMarketplace:
    """Seller-bound simulator adapter; seller identity must come from backend.

    Approval IDs must be issued by the trusted backend after explicit consent.
    This wrapper deliberately cannot grant approvals or conduct live operations.
    """
    def __init__(self, database_path, authenticated_seller_id):
        if not isinstance(authenticated_seller_id, str) or not authenticated_seller_id.strip():
            raise ValueError('Authenticated seller ID required')
        self._seller = authenticated_seller_id
        self._market = SimulatedMarketplace(database_path)

    def submit(self, listing, approval_id):
        return self._market.submit_listing(self._seller, listing, approval_id)

    def update(self, sku, changes, approval_id):
        return self._market.update_listing(self._seller, sku, changes, approval_id)

    def status(self, sku):
        return self._market.get_listing(self._seller, sku)

    def statistics(self):
        return self._market.get_statistics(self._seller)

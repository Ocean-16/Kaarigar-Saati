"""Local simulator rules only; not Amazon product-type requirements."""
from decimal import Decimal, InvalidOperation


def validate_listing(listing):
    errors = []
    if not isinstance(listing, dict):
        return {'valid': False, 'errors': ['listing must be a dictionary'], 'scope': 'simulator'}
    for key in ('title', 'description', 'category', 'material', 'image_path', 'sku'):
        if not isinstance(listing.get(key), str) or not listing[key].strip():
            errors.append(f'{key} is required')
    try:
        price = Decimal(str(listing.get('price')))
        if not price.is_finite() or price <= 0 or price != price.quantize(Decimal('0.01')):
            raise ValueError()
    except (InvalidOperation, ValueError, TypeError):
        errors.append('price must be positive INR with at most two decimals')
    if type(listing.get('quantity')) is not int or listing['quantity'] < 0:
        errors.append('quantity must be a nonnegative integer')
    if listing.get('currency', 'INR') != 'INR':
        errors.append('currency must be INR')
    return {'valid': not errors, 'errors': errors, 'scope': 'simulator'}

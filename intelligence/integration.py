"""Read-only agent adapters; no implicit confirmation or publication."""
from intelligence.image_quality import check_image_quality
from intelligence.product_analyser import analyse_product
from intelligence.pricing_engine import recommend_price


def analyse_image(image):
    result = analyse_product(image)
    return {'attributes': {}, 'image_path': str(image), 'simulated': False,
            'status': result['status'], 'analysis': result,
            'requires_confirmation': True}


def recommend_product_price(product_data, *, cost_inputs=None):
    # The shared ProductData does not contain sufficient production costs.
    if cost_inputs is None:
        return {'recommended_price': None, 'reason': 'Confirmed production costs and fees required',
                'requires_confirmation': True, 'simulated': False}
    result = recommend_price(**cost_inputs)
    return {**result, 'simulated': False}

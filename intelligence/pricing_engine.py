from decimal import Decimal, InvalidOperation, ROUND_CEILING


def amount(value):
    try:
        x = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError('Expected a decimal number') from exc
    if not x.is_finite() or x < 0:
        raise ValueError('Expected a finite nonnegative number')
    return x


def recommend_price(*, materials, labour, packaging, transport, fixed_fee, fee_percent, margin_percent, overhead=0):
    """INR per item, margin and percentage fees based on selling price.
    Inputs must be supplied by caller; no assumed marketplace fees or taxes.
    """
    cost = sum((amount(row['quantity']) * amount(row['unit_price']) for row in materials), Decimal(0))
    cost += sum(map(amount, [labour, packaging, transport, fixed_fee, overhead]))
    fee, margin = amount(fee_percent)/100, amount(margin_percent)/100
    if fee + margin >= 1 or cost <= 0:
        raise ValueError('Positive costs and fee + margin below 100% required')
    price = (cost / (1-fee-margin)).quantize(Decimal('0.01'), rounding=ROUND_CEILING)
    break_even = (cost / (1-fee)).quantize(Decimal('0.01'), rounding=ROUND_CEILING)
    return {'currency': 'INR', 'cost_including_fixed_fee': str(cost), 'break_even_price': str(break_even), 'recommended_price': str(price), 'estimated_profit': str(price*(1-fee)-cost), 'fee_percent': str(fee*100), 'target_margin_percent': str(margin*100), 'requires_confirmation': True, 'assumptions': 'Per item; caller must include applicable taxes, returns and other charges in effective costs/fees. Not an official marketplace fee quote.'}

from statistics import median
from datetime import date
from urllib.parse import urlsplit
from .pricing_engine import amount


def analyse_competitors(quotes, *, max_age_days=30, today=None):
    """Only human-reviewed, comparable INR per-item quotes enter statistics."""
    today = today or date.today()
    accepted, excluded, seen = [], [], set()
    for q in quotes:
        try:
            url = urlsplit(q['url'])
            age = (today - date.fromisoformat(q['observed_on'])).days
            price = amount(q['price'])
            if not (q.get('reviewed') is True and q.get('comparable') is True and q.get('currency') == 'INR' and q.get('unit') == 'item' and url.scheme == 'https' and url.hostname and not url.username and not url.password and 0 <= age <= max_age_days and price > 0 and q['url'] not in seen):
                raise ValueError('Not an eligible comparable quote')
            seen.add(q['url'])
            accepted.append((price, q['url']))
        except (ValueError, TypeError, KeyError):
            excluded.append(q)
    prices = [p for p, _ in accepted]
    return {'status': 'available' if prices else 'insufficient_evidence', 'count': len(prices), 'excluded_count': len(excluded), 'minimum': str(min(prices)) if prices else None, 'median': str(median(prices)) if prices else None, 'maximum': str(max(prices)) if prices else None, 'sources': [u for _, u in accepted], 'currency': 'INR', 'note': 'Observed asking prices only; not sales or demand data.'}

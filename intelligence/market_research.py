"""Search discovery only: snippets are leads, not verified prices."""
import os
from datetime import datetime, timezone
from urllib.parse import urlsplit


def search_market(query, allowed_domains, *, client=None):
    domains = tuple(dict.fromkeys(d.lower().strip() for d in allowed_domains if d.strip()))
    if not query.strip() or not domains or any('/' in d or ':' in d for d in domains):
        raise ValueError('Supply a query and permitted source hostnames')
    result = {'status': 'unavailable', 'query': query, 'leads': [], 'error': None}
    if os.getenv('SAATI_OFFLINE') == '1':
        result['error'] = 'Offline mode enabled'
        return result
    try:
        if client is None:
            key = os.getenv('TAVILY_API_KEY')
            if not key:
                raise ValueError('TAVILY_API_KEY is not configured')
            from tavily import TavilyClient
            client = TavilyClient(api_key=key)
        response = client.search(query=query, include_domains=list(domains), max_results=5, search_depth='basic', include_answer=False, timeout=15)
        for item in response.get('results', []):
            url = item.get('url', '')
            parsed = urlsplit(url)
            host = parsed.hostname or ''
            if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.port not in (None, 443):
                continue
            if not any(host == d or host == 'www.' + d for d in domains):
                continue
            result['leads'].append({'title': item.get('title', ''), 'url': url, 'excerpt': item.get('content', ''), 'retrieved_at': datetime.now(timezone.utc).isoformat(), 'verified': False})
        result['status'] = 'review_required' if result['leads'] else 'no_evidence'
    except Exception as exc:
        result['error'] = type(exc).__name__ + ': research unavailable; check provider configuration'
    return result


def find_comparable_products(product, allowed_domains, *, client=None):
    if not product.strip():
        raise ValueError('Product is required')
    return search_market(f'{product} comparable retail product selling price INR India specifications', allowed_domains, client=client)

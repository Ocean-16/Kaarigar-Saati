from .market_research import search_market


def research_material_price(material, unit, allowed_domains, *, region='India', client=None):
    if not material.strip() or not unit.strip():
        raise ValueError('Material and unit are required')
    return search_market(f'{material} supplier price INR per {unit} {region} grade minimum order', allowed_domains, client=client)

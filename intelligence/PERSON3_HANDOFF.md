# Karigari Saati — Person 3 handoff

## Installation
From repository root, activate the existing virtual environment and install `intelligence/requirements.txt`. For local vision, start Ollama and install `qwen3-vl:2b-instruct`. For permitted online search, supply TAVILY_API_KEY through a secure environment and a reviewed domain allowlist. Do not commit secrets or personal images.

## Integration contracts
- `intelligence.integration.check_image_quality(image)` returns the existing quality dictionary.
- `intelligence.integration.analyse_image(image)` returns the combined analysis under `analysis`; `attributes` remains empty deliberately so unconfirmed attributes are not silently applied to shared ProductData. Read status and present confirmation questions to the artisan.
- `intelligence.integration.recommend_product_price(product_data, cost_inputs=...)` takes explicit per-item costs using the keyword arguments of `pricing_engine.recommend_price`. Missing cost inputs yield no recommendation. Confirm taxes, fees, units and costs before use.
- `material_research.research_material_price` and `market_research.find_comparable_products` return search leads, not verified quotations. Review URLs, dates, currency, units and comparability before passing reviewed quotes to `competitor_analysis.analyse_competitors`.
- `marketplace.integration.prepare_simulated_listing(product, sku)` accepts a confirmed shared ProductData and stable SKU. Draft validation is local only, not Amazon compliance. Do not automatically treat valid drafts as approved.
- `marketplace.integration.SellerMarketplace(database_path, authenticated_seller_id)` binds simulator operations to a seller ID supplied by the trusted backend, not by an LLM or arbitrary user input. The backend must authenticate and collect explicit snapshot-bound consent before invoking `SimulatedMarketplace.record_approval`. Submit/update then use the resulting single-use approval ID. `simulate_review` is a test harness, never a real publication event.
- AmazonClient is offline request preparation and mock transport only. SellerAuthorization provides temporary OAuth state handling only. No live token exchange, credential storage, authorized submission, real statistics, or verified links are implemented. Do not enable live calls based on these scaffolds.

## Team integration
In the original reference archive, `agent.tools.AgentTools` supports injectable callables. The agent owner can inject the read-only quality and image adapters after checking current interfaces. The agent must handle failure statuses and ask for confirmation rather than automatically applying model predictions. Existing capture, approval and submission orchestration needs coordinated integration; the seller-scoped wrapper is intentionally not a drop-in replacement for `submit_listing(payload, approval_id)`. It requires authenticated seller context and a trusted approval bridge. No agent or shared files are changed by this batch.

## Tests
```
python -m unittest discover -s intelligence/tests -v
python -m unittest discover -s marketplace/tests -v
```
Expected 24 intelligence and 17 marketplace tests if all prior files are present. The marketplace tests use temporary SQLite databases and mock Amazon responses. The two new lifecycle tests use synthetic product records, not live listings.

## Known limitations
Initial local evaluation used five photos of one bottle: 5/5 successful vision responses, not 100% recognition accuracy. Crop detection failed in the vision model and GrabCut overflagged complete products. Combined pipeline skipped three low-quality images, average latency 14.68 seconds versus 34.21 seconds in vision-only testing. These are observed sample results, not generalized benchmarks. Category normalization, broad craft evaluation, actual price/source verification, offline research cache, and main agent integration remain pending. No authorized Amazon seller account or registered application is available. Secure account linking and real marketplace functions cannot be claimed complete. Sales/revenue/views and product URLs remain unavailable rather than fabricated. The latest local checkout was not available for full regression execution in the packaging environment.

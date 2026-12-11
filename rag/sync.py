
from datetime import datetime, timezone

from rag.source_registry import registry
from rag.web_loader import web_loader, WebLoaderError
from rag.cache import cache


class KnowledgeSynchronizer:

    def __init__(self, loader=None, knowledge_cache=None):

        self.loader = (
            loader if loader is not None
            else web_loader
        )

        self.cache = (
            knowledge_cache if knowledge_cache is not None
            else cache
        )

    def sync_source(self, source_id, force=False):

        source = registry.get_source(source_id)

        if source is None:
            raise ValueError("Unknown source")

        existing = None
        cache_error = None
        fresh = False

        try:

            existing = self.cache.load(source_id)

            if existing is not None:

                retrieved = datetime.fromisoformat(
                    existing["retrieved_at"]
                )

                age = (
                    datetime.now(timezone.utc) - retrieved
                ).total_seconds() / 3600

                fresh = 0 <= age < source.refresh_hours

        except (ValueError, OSError, KeyError,
                TypeError, AttributeError) as error:

            existing = None
            cache_error = str(error)

        if not force and fresh:

            return {
                "source_id": source_id,
                "status": "cache_hit",
                "network_used": False,
                "content_changed": False,
                "knowledge_available": True
            }

        try:

            document = self.loader.download(source_id)

            if document["source_id"] != source_id:
                raise ValueError("Source identity mismatch")

            changed = (
                existing is None
                or existing["content_hash"]
                != document["content_hash"]
            )

            self.cache.save(document)

            return {
                "source_id": source_id,
                "status": (
                    "recovered" if cache_error else
                    "updated" if changed else
                    "unchanged"
                ),
                "network_used": True,
                "download_bytes": document["download_bytes"],
                "content_changed": changed,
                "knowledge_available": True
            }

        except (WebLoaderError, OSError, ValueError,
                KeyError, TypeError, AttributeError) as error:

            return {
                "source_id": source_id,
                "status": (
                    "stale_cache"
                    if existing is not None
                    else "unavailable"
                ),
                "network_used": True,
                "content_changed": False,
                "knowledge_available": existing is not None,
                "cache_error": cache_error,
                "error": str(error)
            }

    def sync_all(self, force=False):

        return [
            self.sync_source(source.source_id, force)
            for source in registry.list_sources()
        ]


synchronizer = KnowledgeSynchronizer()

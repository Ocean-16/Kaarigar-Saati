
import json
import hashlib
import os
import tempfile
import logging

from pathlib import Path
from datetime import datetime, timezone

from rag.source_registry import registry


CACHE_PATH = Path(__file__).parent / "cache_data"

logger = logging.getLogger(__name__)

CACHE_ERRORS = (
    ValueError,
    OSError,
    KeyError,
    TypeError,
    AttributeError
)


class KnowledgeCache:

    def __init__(self, directory=CACHE_PATH):

        self.directory = Path(directory)

        self.directory.mkdir(
            parents=True,
            exist_ok=True
        )

    def get_path(self, source_id):

        if (
            not source_id.isidentifier()
            or registry.get_source(source_id) is None
        ):
            raise ValueError("Unknown source")

        return self.directory / f"{source_id}.json"

    def get_backup_path(self, source_id):

        path = self.get_path(source_id)

        return path.with_suffix(".backup.json")

    def validate(self, document):

        source = registry.get_source(
            document["source_id"]
        )

        if source is None:
            raise ValueError("Unknown source")

        if not registry.is_allowed(
            source, document["url"]
        ):
            raise ValueError("Unapproved source URL")

        if not document["text"].strip():
            raise ValueError("Empty document")

        actual_hash = hashlib.sha256(
            document["text"].encode("utf-8")
        ).hexdigest()

        if actual_hash != document["content_hash"]:
            raise ValueError("Content hash mismatch")

        retrieved = datetime.fromisoformat(
            document["retrieved_at"]
        )

        if retrieved.tzinfo is None:
            raise ValueError("Missing timezone")

    def _atomic_write(self, path, document):

        temporary_path = None

        try:

            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.directory,
                delete=False
            ) as file:

                temporary_path = Path(file.name)

                json.dump(
                    document,
                    file,
                    ensure_ascii=False,
                    indent=2
                )

                file.flush()
                os.fsync(file.fileno())

            os.replace(temporary_path, path)

        finally:

            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def _read_valid(self, path, source_id):

        if not path.exists():
            return None

        document = json.loads(
            path.read_text(encoding="utf-8")
        )

        self.validate(document)

        if document["source_id"] != source_id:
            raise ValueError("Source identity mismatch")

        return document

    def save(self, document):

        self.validate(document)

        source_id = document["source_id"]

        primary = self.get_path(source_id)
        backup = self.get_backup_path(source_id)

        try:
            existing = self._read_valid(
                primary, source_id
            )
        except CACHE_ERRORS:
            existing = None

        if existing is not None:

            # Preserve the previous valid version.
            self._atomic_write(backup, existing)

        else:

            try:
                valid_backup = self._read_valid(
                    backup, source_id
                )
            except CACHE_ERRORS:
                valid_backup = None

            if valid_backup is None:

                # Initialize a valid backup.
                self._atomic_write(backup, document)

        self._atomic_write(primary, document)

        return primary

    def load(self, source_id):

        primary = self.get_path(source_id)
        backup = self.get_backup_path(source_id)

        primary_error = None

        try:

            document = self._read_valid(
                primary, source_id
            )

            if document is not None:
                return document

        except CACHE_ERRORS as error:

            primary_error = error

        try:

            recovered = self._read_valid(
                backup, source_id
            )

        except CACHE_ERRORS as error:

            raise ValueError(
                "No valid cache backup available"
            ) from error

        if recovered is not None:

            logger.warning(
                "Recovering cache from backup: %s",
                source_id
            )

            try:
                self._atomic_write(primary, recovered)

            except OSError as error:

                logger.warning(
                    "Could not restore primary: %s",
                    error
                )

            return recovered

        if primary_error is not None:

            raise ValueError(
                "Cache corrupted and backup unavailable"
            ) from primary_error

        return None

    def is_fresh(self, source_id):

        document = self.load(source_id)

        if document is None:
            return False

        source = registry.get_source(source_id)

        retrieved = datetime.fromisoformat(
            document["retrieved_at"]
        )

        age = (
            datetime.now(timezone.utc) - retrieved
        ).total_seconds() / 3600

        return 0 <= age < source.refresh_hours


cache = KnowledgeCache()

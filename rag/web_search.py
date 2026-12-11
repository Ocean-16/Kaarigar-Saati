
"""Tavily discovery and persistent authoritative knowledge caching."""

import hashlib
from html import unescape
import json
import logging
import os
from pathlib import Path
import re
import sqlite3

from contextlib import contextmanager, closing
from datetime import datetime, timezone
from time import sleep
from urllib.parse import (
    parse_qsl,
    urlencode,
    urlsplit,
    urlunsplit
)

from bs4 import BeautifulSoup

from rag.embeddings import embedding_engine
from rag.topics import mentioned_topics, normalize
from rag.hybrid_ranker import hybrid_ranker


DB_PATH = Path(__file__).parent / "cache_data" / "web.db"

TRUSTED_DOMAINS = (
    "sell.amazon.in",
    "sellercentral.amazon.in",
    "pib.gov.in",
    "msme.gov.in",
    "pmvishwakarma.gov.in",
    "handicrafts.nic.in",
    "ondc.org",
    "resources.ondc.org",
    "seller.flipkart.com",
)

MAX_DOCS = 64


class WebSearchError(Exception):
    pass


def classify_source(url):

    try:

        parsed = urlsplit(url)
        host = parsed.hostname

        if (
            parsed.scheme != "https"
            or not host
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in (None, 443)
        ):
            return "untrusted"

    except (TypeError, ValueError):
        return "untrusted"

    if (
        host not in TRUSTED_DOMAINS
        and not any(
            host == f"www.{domain}"
            for domain in TRUSTED_DOMAINS
        )
    ):
        return "untrusted"

    path = parsed.path.lower().rstrip("/")

    if re.search(
        r"/(?:seller-forums|forums?|community|discussions)(?:/|$)",
        path
    ):
        return "community"

    if host == "seller.flipkart.com":

        if path in {
            "/sell-online/terms-of-use",
            "/seller-blog/terms-of-use"
        }:
            return "policy"

        if path in {
            "/sell-online",
            "/api-docs/fmplatoverview.html"
        }:
            return "program_documentation"

    if (
        host in {"ondc.org", "www.ondc.org"}
        and path == "/pages/seller-network-participants.html"
    ):
        return "program_documentation"

    if (
        host == "resources.ondc.org"
        and path in {
            "/guidanceandgoodpractices",
            "/ondc-network-policy"
        }
    ):
        return "policy"

    if re.search(
        r"/(?:blog|seller-blog|newsroom)(?:/|$)",
        path
    ):
        return "marketing"

    if (
        host == "sell.amazon.in"
        and re.fullmatch(
            r"/(?:[a-z]{2}/)?grow-your-business/amazon-karigar",
            path
        )
    ):
        return "program_documentation"

    if (
        host == "sellercentral.amazon.in"
        and re.fullmatch(
            r"/help/hub/reference/[a-z0-9]+",
            path
        )
    ):
        return "policy"

    if (
        host in {"pib.gov.in", "www.pib.gov.in"}
        and path in {
            "/pressreleasedetailm.aspx",
            "/pressreleasedetail.aspx",
            "/pressnotedetails.aspx"
        }
    ):
        return "announcement"

    if host in {
        "pmvishwakarma.gov.in",
        "www.pmvishwakarma.gov.in"
    }:

        if path in {
            "",
            "/home",
            "/home/faq",
            "/home/guidelines",
            "/faq",
            "/guidelines"
        }:
            return "program_documentation"

    return "official_unclassified"


AUTHORITATIVE = {
    "program_documentation",
    "policy",
    "announcement"
}


def clean_content(content):

    content = unescape(content)

    if re.search(
        r"<(?:html|body|main|article|p|h[1-6]|ul|ol)(?:\s|>)",
        content,
        re.I
    ):

        page = BeautifulSoup(content, "html.parser")

        # Preserve form containers because some
        # government websites place content inside them.

        for element in page.select(
            "script, style, nav, header, footer, aside, "
            "input, button, select, textarea"
        ):
            element.decompose()

        main = page.find(["main", "article"]) or page

        for item in main.find_all("li"):
            item.insert(0, "- ")

        content = main.get_text("\n", strip=True)

    lines = [
        " ".join(line.split())
        for line in content.splitlines()
    ]

    return "\n".join(
        line for line in lines
        if line and normalize(line) not in {
            "skip to main content",
            "accept cookies",
            "cookie preferences",
            "privacy notice",
            "all rights reserved"
        }
    )


class WebSearch:

    def __init__(
        self,
        path=None,
        embedder=None,
        client_factory=None
    ):

        self.path = Path(
            path or os.getenv("SAATI_WEB_DB", DB_PATH)
        )

        self.backup = self.path.with_suffix(".backup.db")

        self.embedder = embedder or embedding_engine

        self.client_factory = client_factory

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.initialize()

    @contextmanager
    def connection(self):

        with closing(
            sqlite3.connect(self.path, timeout=10)
        ) as db, db:

            yield db

    def initialize(self):

        try:

            with self.connection() as db:

                if db.execute(
                    "PRAGMA quick_check"
                ).fetchone() != ("ok",):

                    raise sqlite3.DatabaseError(
                        "Web cache failed integrity check"
                    )

                db.execute("""
                    CREATE TABLE IF NOT EXISTS web_documents (
                        url TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        content TEXT NOT NULL,
                        content_hash TEXT NOT NULL,
                        retrieved_at TEXT NOT NULL,
                        published_date TEXT,
                        passages TEXT NOT NULL,
                        embedding_model TEXT NOT NULL
                    )
                """)

        except sqlite3.DatabaseError as error:

            if (
                not self.backup.is_file()
                or isinstance(
                    error,
                    sqlite3.OperationalError
                )
            ):
                raise

            backup_uri = (
                self.backup.resolve().as_uri()
                + "?mode=ro"
            )

            with closing(
                sqlite3.connect(backup_uri, uri=True)
            ) as source:

                if source.execute(
                    "PRAGMA quick_check"
                ).fetchone() != ("ok",):

                    raise sqlite3.DatabaseError(
                        "Web cache backup failed integrity check"
                    ) from error

                self.path.rename(
                    self.path.with_suffix(
                        f".corrupt-{os.getpid()}.db"
                    )
                )

                with self.connection() as destination:

                    source.backup(destination)

    @staticmethod
    def trusted_url(url):

        return classify_source(url) in AUTHORITATIVE

    @staticmethod
    def canonical_url(url):

        parsed = urlsplit(url)

        params = [
            (key, value)
            for key, value in parse_qsl(parsed.query)
            if not key.casefold().startswith("utm_")
            and key.casefold() not in {
                "tag", "ref", "gclid", "fbclid"
            }
        ]

        return urlunsplit((
            "https",
            parsed.hostname,
            parsed.path.rstrip("/") or "/",
            urlencode(sorted(params)),
            ""
        ))

    @staticmethod
    def chunk_content(content):

        units = re.split(
            r"(?<=[.!?।]) +(?=[^\W\d])|\n(?=[#A-Za-z]|$)",
            content
        )

        chunks = []
        group = []
        expanded = []
        for unit in units:
            if len(unit) <= 1800:
                expanded.append(unit)
                continue
            # Split at word boundaries, with modest overlap. No invented text.
            words = unit.split()
            current = []
            size = 0
            for word in words:
                if current and size + len(word) + 1 > 1600:
                    expanded.append(" ".join(current))
                    current = current[-10:]
                    size = sum(len(w) + 1 for w in current)
                current.append(word)
                size += len(word) + 1
            if current:
                expanded.append(" ".join(current))
        for unit in expanded:

            unit = unit.strip()

            if not unit:
                continue

            if len(unit) > 2200:

                if group:

                    chunks.append("\n".join(group))
                    group = []

                continue

            if (
                group
                and sum(map(len, group)) + len(unit) > 1800
            ):

                chunks.append("\n".join(group))

                group = (
                    group[-1:]
                    if len(group[-1]) + len(unit) < 1800
                    else []
                )

            group.append(unit)

        if group:

            chunks.append("\n".join(group))

        return chunks[:30]

    def remove_duplicates(self, results):

        documents = {}
        hashes = set()
        shingles = []

        for item in results:

            if (
                not isinstance(item, dict)
                or not self.trusted_url(item.get("url"))
            ):
                continue

            raw = item.get("raw_content")

            if not isinstance(raw, str):
                continue

            url = self.canonical_url(item["url"])

            content = clean_content(raw[:32000])

            words = normalize(content).split()

            signature = set(
                zip(words, words[1:], words[2:])
            )

            digest = hashlib.sha256(
                normalize(content).encode()
            ).hexdigest()

            if (
                not signature
                or url in documents
                or digest in hashes
                or any(
                    len(signature & old)
                    / len(signature | old) >= .85
                    for old in shingles
                )
            ):
                continue

            hashes.add(digest)
            shingles.append(signature)

            documents[url] = {
                **item,
                "url": url,
                "raw_content": content
            }

        return list(documents.values())

    def compatible_passages(
        self,
        stored_passages,
        stored_model,
        expected_chunks
    ):

        if stored_model != self.embedder.model:

            return None

        try:

            passages = json.loads(stored_passages)

            if not isinstance(passages, list):

                return None

            if len(passages) != len(expected_chunks):

                return None

            for passage, expected in zip(
                passages,
                expected_chunks,
                strict=True
            ):

                if not isinstance(passage, dict):

                    return None

                if passage.get("text") != expected:

                    return None

                vector = passage.get("embedding")

                if not isinstance(vector, list) or not vector:

                    return None

            return passages

        except (ValueError, TypeError):

            return None

    def build_passages(self, chunks):

        if not chunks:

            raise ValueError("No valid passages found")

        vectors = []

        for start in range(0, len(chunks), 32):

            vectors.extend(
                self.embedder.embed_batch(
                    chunks[start:start + 32]
                )
            )

        return [
            {
                "text": chunk,
                "embedding": vector
            }
            for chunk, vector in zip(
                chunks,
                vectors,
                strict=True
            )
        ]

    def repair_cached_document(
        self,
        url,
        content,
        digest,
        stored_passages,
        stored_model,
        retrieved_at
    ):

        expected_chunks = self.chunk_content(content)

        passages = self.compatible_passages(
            stored_passages,
            stored_model,
            expected_chunks
        )

        if passages is not None:

            return passages, False

        if not self.trusted_url(url):

            raise ValueError("Non-authoritative source")

        if hashlib.sha256(
            content.encode()
        ).hexdigest() != digest:

            raise ValueError("Content integrity failure")

        passages = self.build_passages(expected_chunks)

        encoded = json.dumps(
            passages,
            ensure_ascii=False
        )

        with self.connection() as db:

            result = db.execute("""
                UPDATE web_documents
                SET passages = ?,
                    embedding_model = ?
                WHERE url = ?
                  AND content_hash = ?
                  AND passages = ?
                  AND embedding_model = ?
                  AND retrieved_at = ?
            """, (
                encoded,
                self.embedder.model,
                url,
                digest,
                stored_passages,
                stored_model,
                retrieved_at
            ))

            if result.rowcount != 1:

                raise ValueError(
                    "Document changed during repair"
                )

        logging.info(
            "Rebuilt incompatible cached passages"
        )

        return passages, True

    def save_document(self, item):

        if not self.trusted_url(item["url"]):

            raise ValueError(
                "Source cannot be used as policy evidence"
            )

        url = self.canonical_url(item["url"])

        content = item["raw_content"][:32000]

        digest = hashlib.sha256(
            content.encode()
        ).hexdigest()

        now = datetime.now(timezone.utc)

        expected_chunks = self.chunk_content(content)

        with self.connection() as db:

            existing = db.execute("""
                SELECT content_hash,
                       passages,
                       embedding_model,
                       published_date
                FROM web_documents
                WHERE url = ?
            """, (url,)).fetchone()

        passages = None

        if existing and existing[0] == digest:

            passages = self.compatible_passages(
                existing[1],
                existing[2],
                expected_chunks
            )

        model = self.embedder.model
        status = "unchanged" if existing and existing[0] == digest else "updated" if existing else "new"
        published_date = item.get("published_date")
        if not isinstance(published_date, str):
            published_date = existing[3] if status == "unchanged" else None

        if passages is None:
            try:
                passages = self.build_passages(expected_chunks)
            except (OSError, RuntimeError, KeyError, TypeError, ValueError):
                if not expected_chunks:
                    raise ValueError("No valid passages found")
                passages = [{"text": chunk} for chunk in expected_chunks]
                model = "lexical-only"

        encoded = json.dumps(
            passages,
            ensure_ascii=False
        )

        with self.connection() as db:

            db.execute("""
                INSERT INTO web_documents
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)

                ON CONFLICT(url) DO UPDATE SET
                    title = excluded.title,
                    content = excluded.content,
                    content_hash = excluded.content_hash,
                    retrieved_at = excluded.retrieved_at,
                    published_date = excluded.published_date,
                    passages = excluded.passages,
                    embedding_model = excluded.embedding_model

                WHERE web_documents.retrieved_at
                    <= excluded.retrieved_at
            """, (
                url,
                str(item.get("title") or url)[:240],
                content,
                digest,
                now.isoformat(),
                published_date,
                encoded,
                model
            ))

            db.execute("""
                DELETE FROM web_documents
                WHERE url IN (
                    SELECT url FROM web_documents
                    ORDER BY retrieved_at DESC, url
                    LIMIT -1 OFFSET ?
                )
            """, (MAX_DOCS,))

        return {
            "url": url,
            "status": status,
            "content_length": len(content),
            "chunks": len(passages)
        }

    def checkpoint(self):

        with self.connection() as db, closing(
            sqlite3.connect(self.backup, timeout=10)
        ) as destination:

            db.backup(destination)

    def search(self, query, *, topic=None):

        if os.getenv("SAATI_OFFLINE") == "1":

            raise WebSearchError("Offline mode enabled")

        api_key = os.getenv("TAVILY_API_KEY")

        if not api_key:

            raise WebSearchError("Missing Tavily key")

        factory = self.client_factory

        # Tavily is only imported for online searches.

        if factory is None:

            try:

                from tavily import TavilyClient

                factory = TavilyClient

            except ImportError as error:

                raise WebSearchError(
                    "Tavily package unavailable"
                ) from error

        client = factory(api_key=api_key)

        for attempt in range(2):

            try:

                response = client.search(
                    query=query,
                    search_depth="basic",
                    include_domains=list({
                        "ONDC": (
                            "ondc.org",
                            "resources.ondc.org"
                        ),
                        "Amazon Karigar": (
                            "sell.amazon.in",
                            "sellercentral.amazon.in"
                        ),
                        "Flipkart": (
                            "seller.flipkart.com",
                        ),
                        "PM Vishwakarma": (
                            "pmvishwakarma.gov.in",
                            "pib.gov.in",
                            "msme.gov.in"
                        ),
                        "Development Commissioner Handicrafts": (
                            "handicrafts.nic.in",
                            "pib.gov.in"
                        )
                    }.get(topic, TRUSTED_DOMAINS)),
                    include_raw_content="text",
                    include_answer=False,
                    max_results=5,
                    timeout=12
                )

                break

            except Exception as error:

                status = getattr(
                    getattr(error, "response", None),
                    "status_code",
                    None
                )

                retryable = (
                    status in {500, 502, 503, 504}
                    or isinstance(error, TimeoutError)
                )

                if attempt or not retryable:

                    raise WebSearchError(
                        "Internet search unavailable"
                    ) from error

                sleep(.5)

        if (
            not isinstance(response, dict)
            or not isinstance(
                response.get("results"),
                list
            )
        ):

            raise WebSearchError(
                "Search response was invalid"
            )

        saved = []

        for item in self.remove_duplicates(
            response["results"]
        ):

            subject_text = (
                f"{item.get('title', '')} "
                f"{item['raw_content']} "
                f"{item['url']}"
            )

            if (
                topic
                and topic not in mentioned_topics(
                    subject_text.replace("-", " ")
                )
            ):
                continue

            try:

                saved.append(
                    self.save_document(item)["url"]
                )

            except (
                OSError,
                ValueError,
                sqlite3.Error
            ):

                logging.warning(
                    "Could not index approved search result"
                )

        if saved:

            try:

                self.checkpoint()

            except sqlite3.Error:

                logging.warning(
                    "Could not checkpoint web cache"
                )

        return saved

    def retrieve(
        self,
        query,
        top_k=5,
        urls=None,
        *,
        topic=None
    ):

        with self.connection() as db:

            rows = db.execute("""
                SELECT * FROM web_documents
                ORDER BY retrieved_at DESC, url
                LIMIT ?
            """, (MAX_DOCS,)).fetchall()

        matches = []
        query_vector = None
        repaired = False
        embedding_attempted = False

        for row in rows:

            (
                url,
                title,
                content,
                digest,
                retrieved,
                published,
                passages,
                model
            ) = row

            if urls is not None and url not in urls:

                continue

            if not self.trusted_url(url):

                continue

            if hashlib.sha256(
                content.encode()
            ).hexdigest() != digest:

                continue

            subject_text = (
                f"{title} {content} {url}"
            ).replace("-", " ")

            if (
                topic
                and topic not in mentioned_topics(
                    subject_text
                )
            ):

                continue

            try:
                if not embedding_attempted:
                    embedding_attempted = True
                    try:
                        query_vector = self.embedder.embed(query)
                    except (OSError, ValueError, RuntimeError, KeyError, TypeError):
                        logging.warning("Embeddings unavailable; using lexical web retrieval")
                if query_vector is None:
                    candidates = [{"text": chunk} for chunk in self.chunk_content(content)]
                else:
                    try:
                        candidates, changed = self.repair_cached_document(
                            url, content, digest, passages, model, retrieved
                        )
                        repaired = repaired or changed
                    except (OSError, ValueError, RuntimeError, KeyError, TypeError, sqlite3.Error):
                        # Source text is independently hash checked above. A failed
                        # embedding repair must not erase usable lexical evidence.
                        candidates = [{"text": chunk} for chunk in self.chunk_content(content)]

                for passage in candidates:

                    normalized_passage = normalize(passage["text"])
                    if not normalized_passage.strip() or normalized_passage not in normalize(content):

                        continue

                    similarity = -1.0
                    if query_vector is not None and "embedding" in passage:
                        try:
                            similarity = float(self.embedder.similarity(query_vector, passage["embedding"]))
                        except (ValueError, TypeError, OverflowError):
                            pass

                    matches.append({
                        "text": passage["text"],
                        "title": title,
                        "url": url,
                        "similarity": similarity,
                        "retrieved_at": retrieved,
                        "published_date": published,
                        "content_hash": digest,
                        "authority": classify_source(url)
                    })

            except (
                ValueError,
                KeyError,
                TypeError,
                sqlite3.Error
            ):

                logging.warning(
                    "Skipped invalid cached passages"
                )

        if repaired:

            try:

                self.checkpoint()

            except sqlite3.Error:

                logging.warning(
                    "Could not checkpoint repaired cache"
                )

        return hybrid_ranker.rank(
            query,
            matches,
            top_k=top_k
        )

    def count(self):

        with self.connection() as db:

            return db.execute(
                "SELECT COUNT(*) FROM web_documents"
            ).fetchone()[0]


def __getattr__(name):

    if name == "web_search":

        instance = WebSearch()

        globals()[name] = instance

        return instance

    raise AttributeError(name)

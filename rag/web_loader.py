
import hashlib
import requests

from datetime import datetime, timezone
from urllib.parse import urljoin
from bs4 import BeautifulSoup

from rag.source_registry import registry


class WebLoaderError(Exception):
    pass


class WebLoader:

    def __init__(self):

        self.connect_timeout = 5
        self.read_timeout = 10
        self.max_redirects = 3

        self.session = requests.Session()
        self.session.trust_env = False

        self.session.headers.update({
            "User-Agent": "Karigari-Saati/0.1",
            "Accept": "text/html",
            "Accept-Encoding": "identity"
        })

    def download(self, source_id):

        source = registry.get_source(source_id)

        if source is None:
            raise WebLoaderError("Unknown knowledge source")

        url = source.url

        try:

            for _ in range(self.max_redirects + 1):

                if not registry.is_allowed(source, url):
                    raise WebLoaderError("Unapproved URL")

                with self.session.get(
                    url,
                    timeout=(
                        self.connect_timeout,
                        self.read_timeout
                    ),
                    stream=True,
                    allow_redirects=False
                ) as response:

                    if response.is_redirect:

                        location = response.headers.get(
                            "Location"
                        )

                        if not location:
                            raise WebLoaderError(
                                "Invalid redirect"
                            )

                        url = urljoin(url, location)
                        continue

                    response.raise_for_status()

                    content_type = response.headers.get(
                        "Content-Type", ""
                    ).lower()

                    if "text/html" not in content_type:
                        raise WebLoaderError(
                            "Unsupported content type"
                        )

                    content = bytearray()

                    for chunk in response.iter_content(
                        chunk_size=8192
                    ):

                        if not chunk:
                            continue

                        if (
                            len(content) + len(chunk)
                            > source.max_download_bytes
                        ):
                            raise WebLoaderError(
                                "Download size limit exceeded"
                            )

                        content.extend(chunk)

                    text = self.extract_text(bytes(content))

                    if not text.strip():
                        raise WebLoaderError(
                            "No readable content found"
                        )

                    return {
                        "source_id": source.source_id,
                        "title": source.name,
                        "url": url,
                        "category": source.category,
                        "text": text,
                        "retrieved_at": datetime.now(
                            timezone.utc
                        ).isoformat(),
                        "content_hash": hashlib.sha256(
                            text.encode("utf-8")
                        ).hexdigest(),
                        "download_bytes": len(content),
                        "etag": response.headers.get("ETag"),
                        "last_modified": response.headers.get(
                            "Last-Modified"
                        )
                    }

            raise WebLoaderError("Too many redirects")

        except requests.RequestException as error:

            raise WebLoaderError(
                f"Download failed: {error}"
            ) from error

    @staticmethod
    def extract_text(html):

        soup = BeautifulSoup(html, "html.parser")

        for element in soup([
            "script",
            "style",
            "nav",
            "footer",
            "header",
            "iframe",
            "noscript",
            "input",
            "button",
            "select",
            "textarea"
        ]):
            element.decompose()

        main_content = (
            soup.find("main")
            or soup.find("article")
            or soup.body
            or soup
        )

        lines = main_content.get_text(
            separator="\n",
            strip=True
        ).splitlines()

        return "\n".join(
            line.strip()
            for line in lines
            if line.strip()
        )


web_loader = WebLoader()

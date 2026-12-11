"""Constrain model transport in offline mode."""
import os
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener, urlopen
from urllib.parse import urlsplit


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def model_urlopen(request, timeout):
    if os.getenv("SAATI_OFFLINE") != "1":
        return urlopen(request, timeout=timeout)
    url = urlsplit(request.full_url)
    if url.scheme not in {"http", "https"} or url.hostname not in {
        "localhost", "127.0.0.1", "::1",
    }:
        raise OSError("Offline inference requires a loopback Ollama endpoint.")
    return build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=timeout)

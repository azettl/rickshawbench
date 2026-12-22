"""Read-only image search. Clients can observe results, never fetch arbitrary URLs."""

import http.client
import json
import re
from urllib.parse import urlencode, urlsplit

from .isolation import Fault

AGENT = "RickshawBench/1.0 (https://rickshawbench.com)"
MAX_BYTES = 3_000_000


def fetch(url, budget):
    budget.check()
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc not in {
        "api.openverse.org",
        "commons.wikimedia.org",
        "upload.wikimedia.org",
        "live.staticflickr.com",
    }:
        raise Fault("forbidden_tool")
    conn = http.client.HTTPSConnection(parts.netloc, timeout=15)
    try:
        conn.request(
            "GET",
            parts.path + ("?" + parts.query if parts.query else ""),
            headers={"User-Agent": AGENT},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise OSError("Search service returned " + str(response.status))
        data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise OSError("Response too large")
        budget.check()
        return data
    finally:
        conn.close()


class VisualSearch:
    def __init__(self):
        self.items = {}
        self.cache = {}

    def openverse(self, query):
        args = urlencode(dict(q=query, page_size=10))
        body = fetch("https://api.openverse.org/v1/images/?" + args, self.budget)
        for row in json.loads(body)["results"]:
            if not re.fullmatch(r"[a-f0-9-]{36}", row["id"]):
                continue
            original = row.get("url") or ""
            links = []
            if re.fullmatch(
                r"https://live[.]staticflickr[.]com/[0-9]+/[a-zA-Z0-9_.-]+[.]jpg",
                original,
            ):
                links.append(original)
            links.append("https://api.openverse.org/v1/images/" + row["id"] + "/thumb/")
            yield (
                row.get("foreign_landing_url"),
                row.get("creator"),
                row.get("title"),
                links,
            )

    def commons(self, query):
        args = urlencode(
            dict(
                action="query",
                generator="search",
                gsrnamespace=6,
                gsrsearch=query,
                gsrlimit=15,
                prop="imageinfo",
                iiprop="url|user|mime",
                iiurlwidth=800,
                format="json",
            )
        )
        body = fetch("https://commons.wikimedia.org/w/api.php?" + args, self.budget)
        for row in json.loads(body).get("query", {}).get("pages", {}).values():
            info = row.get("imageinfo", [{}])[0]
            thumb = info.get("thumburl", "")
            if info.get("mime") == "image/jpeg" and thumb.startswith(
                "https://upload.wikimedia.org/"
            ):
                yield info["descriptionurl"], info["user"], row["title"], [thumb]

    def search(self, query, budget):
        self.budget = budget
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 200:
            raise ValueError("Provide a short image search")
        if query in self.cache:
            return self.cache[query]
        urls = []
        for search in (self.commons, self.openverse):
            try:
                for url, creator, title, links in search(query):
                    if (
                        not creator
                        or not url
                        or not url.startswith("https://")
                        or urlsplit(url).netloc
                        not in {"commons.wikimedia.org", "www.flickr.com", "flickr.com"}
                    ):
                        continue
                    self.items[url] = (creator.strip(), (title or "")[:160], links)
                    urls.append(url)
            except (
                OSError,
                http.client.HTTPException,
                ValueError,
                KeyError,
                IndexError,
            ):
                continue
        if urls:
            self.cache[query] = list(dict.fromkeys(urls))
        return self.cache.get(query, [])

    def observe(self, url, budget):
        if url not in self.items:
            raise Fault("forbidden_tool")
        creator, _, links = self.items[url]
        for link in links:
            try:
                data = fetch(link, budget)
                if data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
                    return creator.casefold(), data
            except (OSError, http.client.HTTPException):
                pass
        raise ValueError("Photo unavailable. Try another result.")

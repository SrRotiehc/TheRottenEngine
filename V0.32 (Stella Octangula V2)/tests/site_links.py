"""Offline link and anchor checks for the local documentation landing page."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=[]
        self.ids=[]

    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if "href" in attrs:
            self.links.append(attrs["href"])
        if "id" in attrs:
            self.ids.append(attrs["id"])


def verify(path):
    page=Page()
    page.feed(path.read_text(encoding="utf-8"))
    assert len(set(page.ids))==len(page.ids)
    for link in page.links:
        url=urlsplit(link)
        if url.scheme:
            # Do not access the network during an offline check.
            assert url.scheme=="https",link
        elif not url.path:
            assert url.fragment in page.ids,link
        else:
            assert (path.parent/unquote(url.path)).resolve().exists(),link
    print("TRE_SITE_LINKS_OK",len(page.links))


if __name__=="__main__":
    verify(Path(__file__).resolve().parents[1]/"tools"/"site"/"index.html")

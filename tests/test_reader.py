import pytest
from fetcher import Failed, Manual, Reader, Response, normalize, request

root = "https://news.example.com"
ARTICLE = b'<html lang="en"><title>Announcement</title><article><h1>Opening</h1><time datetime="2025-09-10"></time><p>Public report</p></article></html>'
RSS = b"<rss><channel><language>en</language><item><title>Press release</title><link>/news</link><description>Public details</description><pubDate>Fri, 05 Jun 2026 01:00:00 GMT</pubDate></item></channel></rss>"


def fixture(contents, robots=b"User-agent: *\nDisallow: /private"):
    def send(url, headers):
        if url == root + "/robots.txt":
            return Response(url, 200, robots)
        data = contents[url[len(root) :]]
        if isinstance(data, Response):
            return data
        if callable(data):
            return data(url, headers)
        return Response(url, 200, data)

    return Reader(None, send)


def test_safety(monkeypatch):
    assert normalize("HTTPS://NEWS.Example.Com:443/report#fragment") == root + "/report"
    for bad in [
        "file:///no",
        "https://user:pass@news.example.com",
        "http://127.0.0.1",
        "http://localhost",
        "http://news.example.com:5432",
        "https://news.example.com/?token=key",
    ]:
        with pytest.raises(ValueError):
            normalize(bad)
    monkeypatch.setattr(
        "socket.getaddrinfo", lambda *a, **k: [(0, 0, 0, 0, ("10.0.0.4", 80))]
    )
    with pytest.raises(Manual):
        request(root, {})
    for endpoint in ["/private/info", "/subscribe", "/paywall", "/denied", "/redirect"]:
        r = fixture(
            {
                "/paywall": b"<p>Subscribe to continue reading</p>",
                "/denied": Response(root + "/denied", 403, b""),
                "/redirect": Response(
                    root + "/redirect", 302, b"", {"location": "/private/info"}
                ),
            }
        )
        with pytest.raises(Manual):
            r.read(root + endpoint)
        assert not any("/private/" in h["url"] for h in r.trace)
    r = fixture({})
    with pytest.raises(Manual):
        r.read("https://www.linkedin.com/company/demo/")
    assert not r.trace


def test_parsers():
    atom = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Launch</title><link href="/story"/><summary>New facility</summary></entry></feed>'
    for data, kind in [
        (RSS, "RSS"),
        (atom, "Atom"),
        (ARTICLE, "Article"),
        (b'{"items":[{"title":"Update","text":"Details"}]}', "JSON"),
    ]:
        r = fixture({"/a": data})
        rows, _ = r.read(root + "/a")
        assert len(rows) == 1 and rows[0]["body"] and r.kind == kind
        if kind == "RSS":
            assert (
                rows[0]["published"] == "2026-06-05"
                and rows[0]["url"] == root + "/news"
            )
        if kind == "Article":
            assert rows[0]["language"] == "en" and rows[0]["published"] == "2025-09-10"
    r = fixture(
        {
            "/": b'<html><head><link type="application/rss+xml" href="feed"></head><body><p>Home</p><a href="/press">Newsroom</a></body></html>'
        }
    )
    r.read(root + "/")
    assert set(r.offers) == {root + "/feed", root + "/press", root + "/sitemap.xml"}
    with pytest.raises(Failed):
        fixture({"/a": Response(root, 500, b"")}).read(root + "/a")


def test_links():
    links = "".join(f'<h2><a href="/post/{i}">Title</a></h2>' for i in range(15))
    data = {
        "/list": (
            links + '<a href="https://other.example.com/x">External</a>'
        ).encode(),
        **{"/post/" + str(i): ARTICLE for i in range(15)},
    }
    r = fixture(data)
    assert len(r.read(root + "/list")[0]) == 10 and r.kind == "Listing"
    assert all(h["url"].startswith(root) for h in r.trace)
    data["/map"] = (
        b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://news.example.com/post/0</loc></url></urlset>'
    )
    r = fixture(data)
    assert r.read(root + "/map")[0][0]["title"] == "Opening" and r.kind == "Sitemap"


def test_html_browser():
    r = fixture(
        {
            "/app": b'<html><body><div id="app"></div><script>document.getElementById("app").innerHTML="<article><h1>Rendered</h1><p>Dynamic content</p></article>"</script></body></html>'
        }
    )
    assert r.read(root + "/app")[0][0]["title"] == "Rendered" and r.method == "Browser"


def test_pdf():
    # Small standalone PDF fixture, including a real cross-reference table.
    stream = "BT /F1 14 Tf 20 100 Td (Public bulletin) Tj ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
    ]
    pdf = "%PDF-1.4\n"
    xref = "xref\n0 6\n0000000000 65535 f \n"
    for i, obj in enumerate(objects):
        xref += f"{len(pdf):010} 00000 n \n"
        pdf += f"{i + 1} 0 obj\n{obj}\nendobj\n"
    pdf += xref + f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{len(pdf)}\n%%EOF"
    assert (
        fixture({"/doc": pdf.encode()}).read(root + "/doc")[0][0]["body"]
        == "Public bulletin"
    )

"""Offline tests: run with --noconftest to avoid application/settings/.env imports."""

import asyncio
import gzip
import json
import socket

import httpx
import pytest
import pytest_asyncio

from app.agent.tools import web_evidence


PUBLIC_IP = "93.184.216.34"
PUBLIC_IPV6 = "2606:4700:4700::1111"
HTML = b"<html><title>Original title</title><article>Original evidence.</article></html>"


class BodyStream(httpx.AsyncByteStream):
    def __init__(self, chunks):
        self.chunks = chunks
        self.reads = 0
        self.closed = False

    async def __aiter__(self):
        for chunk in self.chunks:
            self.reads += 1
            yield chunk

    async def aclose(self):
        self.closed = True


@pytest_asyncio.fixture(autouse=True)
async def network(monkeypatch):
    original_client = httpx.AsyncClient
    state = {"dns": [], "requests": [], "clients": [], "addresses": [PUBLIC_IP]}

    async def resolve(host, port, **kwargs):
        state["dns"].append((host, port, kwargs))
        addresses = state["addresses"]
        if isinstance(addresses, dict):
            addresses = addresses[host]
        return [
            (socket.AF_INET6 if ":" in ip else socket.AF_INET,
             socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (ip, port))
            for ip in addresses
        ]

    def no_real_dns(*args, **kwargs):
        raise AssertionError("Real DNS is forbidden in these tests")

    async def respond(request):
        state["requests"].append(request)
        if "error" in state:
            raise state["error"]
        if "responder" in state:
            return await state["responder"](request)
        if "responses" in state:
            return state["responses"].pop(0)
        return httpx.Response(
            200, headers={"content-type": "text/html; charset=utf-8"},
            stream=BodyStream([state.get("html", HTML)]),
        )

    def client(**kwargs):
        state["clients"].append(kwargs.copy())
        return original_client(transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", no_real_dns)
    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", resolve)
    monkeypatch.setattr(web_evidence.httpx, "AsyncClient", client)
    return state


@pytest.mark.asyncio
@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://example.com/file", "gopher://example.com/",
    "data:text/html,body", "javascript:alert(1)", "//example.com/story", "",
    "https://user:secret@example.com/", "https://user@example.com/", "https://@example.com/",
    "https://example.com:8443/", "http://example.com:8080/",
    "https://example.com:80/", "http://example.com:443/", "https://example.com:/",
    "https://example.com:bad/", "https://[broken/", "https://[2606:4700::1111]evil/",
    "https://example.com/\nsecret", "\thttps://example.com/", "https://example.com/\x00",
    "https://example.com/\x7f", "https://example.com\\@127.0.0.1/",
    "https://example.com/%0d%0asecret", "https://example.com/%5csecret",
    "https://%31%32%37.0.0.1/", "https://[fe80::1%25eth0]/",
    "https://localhost/", "https://LOCALHOST./", "https://service.local/",
    "https://service.localhost/", "https://service.internal/", "http://metadata/",
    "http://2130706433/", "http://0x7f000001/",
])
async def test_reject_unsafe_url_before_network(network, url):
    with pytest.raises(ValueError):
        await web_evidence.fetch_web_evidence(url)
    assert network["dns"] == network["requests"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.1.1", "169.254.169.254",
    "0.0.0.0", "100.64.0.1", "192.0.2.1", "198.18.0.1", "224.0.0.1", "240.0.0.1",
    "::1", "::", "fc00::1", "fe80::1", "ff02::1", "2001:db8::1", "::ffff:127.0.0.1",
])
async def test_reject_nonpublic_literal_and_dns(network, ip):
    literal = f"[{ip}]" if ":" in ip else ip
    with pytest.raises(ValueError):
        await web_evidence.fetch_web_evidence(f"https://{literal}/")
    assert network["dns"] == []
    network["addresses"] = [ip]
    with pytest.raises(ValueError):
        await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert network["requests"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("addresses", [
    [PUBLIC_IP, "127.0.0.1"], ["10.0.0.1", PUBLIC_IP],
    [PUBLIC_IP, "::1"], [PUBLIC_IPV6, "fc00::1"], [],
])
async def test_reject_every_mixed_or_empty_dns_answer(network, addresses):
    network["addresses"] = addresses
    with pytest.raises(ValueError):
        await web_evidence.fetch_web_evidence("https://news.example.com/")
    assert network["requests"] == []


@pytest.mark.asyncio
async def test_dns_errors_are_value_errors_without_logging_secrets(network, monkeypatch, caplog):
    async def failed_dns(*args, **kwargs):
        raise socket.gaierror("mock-secret")

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", failed_dns)
    with pytest.raises(ValueError, match="DNS lookup failed") as error:
        await web_evidence.fetch_web_evidence("https://news.example.com/?token=mock-secret")
    assert "mock-secret" not in str(error.value)
    assert "mock-secret" not in caplog.text
    assert network["requests"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("ip", [PUBLIC_IP, PUBLIC_IPV6])
async def test_pins_verified_ip_preserving_host_tls_sni_and_safe_url(network, monkeypatch, ip):
    network["addresses"] = [ip, PUBLIC_IP]
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9999")
    url = "https://news.example.com:443/a%20story?q=finance#top"
    result = await web_evidence.fetch_web_evidence(url)
    request, = network["requests"]
    assert request.url.host == ip
    assert request.url.raw_path == b"/a%20story?q=finance"
    assert request.headers["host"] == "news.example.com"
    assert request.extensions["sni_hostname"] == "news.example.com"
    assert all(timeout <= 8 for timeout in request.extensions["timeout"].values())
    options, = network["clients"]
    assert options["trust_env"] is False
    assert options["follow_redirects"] is False
    assert options["verify"] is True
    assert options["timeout"] <= 8
    assert result["url"] == "https://news.example.com/a%20story?q=finance"
    assert result["title"] == "Original title"
    assert len(network["dns"]) == 1
    assert network["dns"][0][2]["family"] == socket.AF_UNSPEC


@pytest.mark.asyncio
@pytest.mark.parametrize("url,host", [
    (f"http://{PUBLIC_IP}:80/story", PUBLIC_IP),
    (f"https://[{PUBLIC_IPV6}]:443/story", f"[{PUBLIC_IPV6}]"),
])
async def test_public_ip_literals_do_not_need_dns(network, url, host):
    await web_evidence.fetch_web_evidence(url)
    assert network["dns"] == []
    assert network["requests"][0].headers["host"] == host
    assert network["requests"][0].extensions["sni_hostname"] == host.strip("[]")


@pytest.mark.asyncio
async def test_idna_host_used_for_host_header_and_sni(network):
    result = await web_evidence.fetch_web_evidence("https://bücher.de/story")
    request, = network["requests"]
    assert network["dns"][0][0] == "xn--bcher-kva.de"
    assert request.headers["host"] == "xn--bcher-kva.de"
    assert request.extensions["sni_hostname"] == "xn--bcher-kva.de"
    assert result["url"] == "https://xn--bcher-kva.de/story"


@pytest.mark.asyncio
@pytest.mark.parametrize("location", [
    "http://127.0.0.1/private", "http://[::1]/private", "https://private.example.com/",
    "file:///etc/passwd", "https://user:secret@example.com/", "https://example.com:8443/",
    "/safe\nsecret", "/%5csecret",
])
async def test_redirect_revalidates_target(network, location):
    network["addresses"] = {"news.example.com": [PUBLIC_IP], "private.example.com": ["10.0.0.1"]}
    stream = BodyStream([b"redirect body must not be read"])
    network["responses"] = [httpx.Response(302, headers={"location": location}, stream=stream)]
    # httpx may reject malformed Location syntax before returning the response.
    with pytest.raises((ValueError, httpx.HTTPError)):
        await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert len(network["requests"]) == 1
    assert stream.closed and stream.reads == 0


@pytest.mark.asyncio
async def test_redirect_re_resolves_same_hostname_against_rebinding(network):
    async def redirect(request):
        network["addresses"] = ["127.0.0.1"]
        return httpx.Response(302, headers={"location": "/next"})

    network["responder"] = redirect
    with pytest.raises(ValueError):
        await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert len(network["dns"]) == 2
    assert len(network["requests"]) == 1


@pytest.mark.asyncio
async def test_relative_and_cross_origin_redirects_keep_original_url_and_isolate_clients(network):
    network["responses"] = [
        httpx.Response(301, headers={"location": "/relative", "set-cookie": "secret=one; Path=/"}),
        httpx.Response(307, headers={"location": "//other.example.com/final"}),
        httpx.Response(308, headers={"location": "?view=full#body"}),
        httpx.Response(200, headers={"content-type": "application/xhtml+xml"}, content=HTML),
    ]
    result = await web_evidence.fetch_web_evidence("https://news.example.com/start")
    assert result["url"] == "https://other.example.com/final?view=full"
    assert [entry[0] for entry in network["dns"]] == [
        "news.example.com", "news.example.com", "other.example.com", "other.example.com",
    ]
    assert len(network["clients"]) == 4
    assert all(request.url.host == PUBLIC_IP for request in network["requests"])
    assert all("cookie" not in request.headers for request in network["requests"])
    assert [request.extensions["sni_hostname"] for request in network["requests"]] == [
        "news.example.com", "news.example.com", "other.example.com", "other.example.com",
    ]


@pytest.mark.asyncio
async def test_redirect_limit_and_missing_location(network):
    network["responses"] = [httpx.Response(302, headers={"location": "/next"}) for _ in range(4)]
    with pytest.raises(ValueError, match="Too many"):
        await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert len(network["requests"]) == 4
    network["responses"] = [httpx.Response(302)]
    with pytest.raises(ValueError):
        await web_evidence.fetch_web_evidence("https://news.example.com/story")


@pytest.mark.asyncio
@pytest.mark.parametrize("compressed", [False, True])
async def test_stream_cap_counts_decompressed_bytes_and_closes_early(network, compressed):
    payload = b"x" * (1024 * 1024 + 1)
    if compressed:
        chunks = [gzip.compress(payload), b"unread"]
    else:
        chunks = [b"x" * 65536] * 17 + [b"unread"]
    stream = BodyStream(chunks)
    headers = {"content-type": "text/html", "content-length": "1"}
    if compressed:
        headers["content-encoding"] = "gzip"
    network["responses"] = [httpx.Response(200, headers=headers, stream=stream)]
    with pytest.raises(ValueError, match="uncompressed" if compressed else "too large"):
        await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert stream.closed
    assert stream.reads < len(chunks)


@pytest.mark.asyncio
async def test_exact_size_limit_and_excerpt_limit(network):
    prefix, suffix = b"<article>", b"</article>"
    payload = prefix + b"x" * (1024 * 1024 - len(prefix) - len(suffix)) + suffix
    stream = BodyStream([payload])
    network["responses"] = [httpx.Response(200, headers={"content-type": "text/html"}, stream=stream)]
    result = await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert result["content_excerpt"] == "x" * 5000
    assert stream.closed


@pytest.mark.asyncio
@pytest.mark.parametrize("content_type", [None, "text/plain", "application/json", "image/svg+xml", "text/html-fake"])
async def test_only_html_types_are_allowed(network, content_type):
    headers = {"content-type": content_type} if content_type is not None else {}
    stream = BodyStream([HTML])
    network["responses"] = [httpx.Response(200, headers=headers, stream=stream)]
    with pytest.raises(ValueError, match="not HTML"):
        await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert stream.closed and stream.reads == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("container", ["article", "main", 'div itemprop="articleBody"'])
async def test_body_is_original_plain_text_without_chrome_or_subresources(network, container):
    closing = container.split()[0]
    network["html"] = f"""<html><head><title>Fallback</title>
        <meta property="og:title" content="原站标题">
        <meta property="og:site_name" content="原站媒体">
        <meta property="article:published_time" content="2026-11-20T10:30:00+08:00">
        <script src="http://127.0.0.1/script"></script></head><body>
        <div>Unrelated outside content</div><{container}>
        <header>Header</header><nav>Menu</nav><p>原始 <b>正文</b> &amp; facts.</p>
        <script>Fake model summary</script><style>Hidden style</style>
        <footer>Footer</footer><form>Form</form><aside>Aside</aside>
        <div hidden>Invisible</div><iframe src="http://127.0.0.1/">Frame</iframe>
        <img src="http://127.0.0.1/image"><a href="http://127.0.0.1/">Link text</a>
        </{closing}></body></html>""".encode()
    result = await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert result == {
        "title": "原站标题", "source": "原站媒体",
        "content_excerpt": "原始 正文 & facts. Link text",
        "published_at_raw": "2026-11-20T10:30:00+08:00",
        "url": "https://news.example.com/story",
    }
    assert len(network["requests"]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("markup,date", [
    ('<meta name="datePublished" content="2026年11月20日">', "2026年11月20日"),
    ('<meta itemprop="datePublished" content="Nov 20, 2026">', "Nov 20, 2026"),
    ('<meta name="pubdate" content="20261120">', "20261120"),
    ('<time itemprop="datePublished" datetime="2026-11-20">Visible date</time>', "2026-11-20"),
    ('<time pubdate>November 20, 2026</time>', "November 20, 2026"),
    ('<span itemprop="datePublished"> 2026-11-20 </span>', "2026-11-20"),
])
async def test_explicit_html_publication_dates_are_returned_raw(network, markup, date):
    network["html"] = (markup + "<article>Original body.</article>").encode()
    result = await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert result["published_at_raw"] == date


@pytest.mark.asyncio
@pytest.mark.parametrize("data", [
    {"datePublished": "2026-11-20T08:00:00Z", "dateModified": "2026-11-21"},
    [{"dateModified": "2026-11-21"}, {"datePublished": "2026-11-20T08:00:00Z"}],
    {"@graph": [{"@type": "WebSite"}, {"@type": "NewsArticle", "datePublished": "2026-11-20T08:00:00Z"}]},
    {"mainEntity": {"datePublished": "2026-11-20T08:00:00Z"}},
])
async def test_json_ld_dates_include_lists_graphs_and_nested_objects(network, data):
    network["html"] = (
        '<script type="application/ld+json">broken JSON</script>'
        f'<script type="application/ld+json">{json.dumps(data)}</script>'
        '<article>Original body.</article>'
    ).encode()
    result = await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert result["published_at_raw"] == "2026-11-20T08:00:00Z"
    assert result["content_excerpt"] == "Original body."


@pytest.mark.asyncio
async def test_json_ld_depth_is_bounded_and_malformed_deep_json_is_ignored(network):
    data = {"datePublished": "2026-11-20"}
    for _ in range(30):
        data = {"child": data}
    excessive = "[" * 2000 + "0" + "]" * 2000
    network["html"] = (
        f'<script type="application/ld+json">{json.dumps(data)}</script>'
        f'<script type="application/ld+json">{excessive}</script>'
        '<article>Original body.</article>'
    ).encode()
    result = await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert result["published_at_raw"] is None


@pytest.mark.asyncio
async def test_missing_publication_date_never_uses_modified_crawled_or_http_date(network):
    network["responses"] = [httpx.Response(
        200, headers={"content-type": "text/html", "date": "Fri, 20 Nov 2026 08:00:00 GMT",
                      "last-modified": "Fri, 20 Nov 2026 08:00:00 GMT"},
        content=b'''<meta property="article:modified_time" content="2026-11-20">
        <meta name="dateLastCrawled" content="2026-11-20"><meta name="date" content="2026-11-20">
        <script type="application/ld+json">{"dateModified":"2026-11-20","datePublished":42}</script>
        <article><time datetime="2026-11-20">Updated 2026-11-20</time>Original body.</article>''',
    )]
    result = await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert result["published_at_raw"] is None
    assert result["source"] is None
    assert result["title"] == ""


@pytest.mark.asyncio
async def test_empty_html_is_a_read_failure(network):
    network["html"] = b"<html><head><title>Only title</title></head><body><script>text</script></body></html>"
    with pytest.raises(ValueError, match="no readable body"):
        await web_evidence.fetch_web_evidence("https://news.example.com/story")


@pytest.mark.asyncio
async def test_http_and_transport_errors_propagate_without_application_logging(network, caplog):
    network["responses"] = [httpx.Response(403)]
    with pytest.raises(httpx.HTTPStatusError):
        await web_evidence.fetch_web_evidence("https://news.example.com/story")
    network["error"] = httpx.ConnectError("mock-secret")
    with pytest.raises(httpx.ConnectError):
        await web_evidence.fetch_web_evidence("https://news.example.com/?token=mock-secret")
    assert "mock-secret" not in caplog.text


@pytest.mark.asyncio
async def test_request_wall_clock_deadline_covers_streaming(network, monkeypatch):
    class StalledStream(BodyStream):
        async def __aiter__(self):
            yield b"<article>"
            await asyncio.Event().wait()

    stream = StalledStream([])
    network["responses"] = [httpx.Response(200, headers={"content-type": "text/html"}, stream=stream)]
    monkeypatch.setattr(web_evidence, "_REQUEST_TIMEOUT", 0.02)
    with pytest.raises(httpx.TimeoutException):
        await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert stream.closed


@pytest.mark.asyncio
async def test_total_deadline_includes_dns(network, monkeypatch):
    async def stalled_dns(*args, **kwargs):
        await asyncio.Event().wait()

    assert web_evidence._TOTAL_TIMEOUT <= 15
    assert web_evidence._REQUEST_TIMEOUT <= 8
    monkeypatch.setattr(web_evidence, "_TOTAL_TIMEOUT", 0.02)
    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", stalled_dns)
    with pytest.raises(httpx.TimeoutException):
        await web_evidence.fetch_web_evidence("https://news.example.com/story")
    assert network["requests"] == []

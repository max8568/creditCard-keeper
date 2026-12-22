import hashlib
import ipaddress
import json
import re
import socket
from email.utils import parsedate_to_datetime
from functools import lru_cache
from io import BytesIO
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from .catalog import BANKS, CUBE_EATS, CUBE_LIST, EXTRA, RICH
from .model import TZ, clean, store

BLOCKED = "網站擋下程式讀取"


def public(url):
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.port not in (None, 443)
        or u.username
        or "\\" in url
    ):
        raise ValueError("僅支援公開 HTTPS 網址")
    if any(
        not ipaddress.ip_address(a[4][0]).is_global
        for a in socket.getaddrinfo(u.hostname, 443)
    ):
        raise ValueError("禁止私人網段")


def fetch(url):
    with httpx.Client(timeout=15, trust_env=False) as client:
        for _ in range(5):
            public(url)
            with client.stream("GET", url) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                # Some banks answer automated reads with 202 and a challenge page.
                if r.status_code in (202, 403):
                    raise ValueError(BLOCKED)
                r.raise_for_status()
                buf = bytearray()
                for chunk in r.iter_bytes():
                    buf.extend(chunk)
                    if len(buf) > 8000000:
                        raise ValueError("檔案超過 8 MB")
                return bytes(buf)
    raise ValueError("轉址次數過多")


def webpage(url, dynamic=False):
    if dynamic:
        if url not in BANKS + [RICH, EXTRA[3][1], CUBE_LIST, CUBE_EATS]:
            raise ValueError("動態載入只支援預設銀行及 PChome 網站")
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome", headless=True)
            page = b.new_page(service_workers="block")

            def safe(route):
                try:
                    public(route.request.url)
                    if (
                        route.request.method == "GET"
                        and route.request.resource_type
                        not in ("image", "media", "font")
                    ):
                        return route.continue_()
                except (OSError, ValueError):
                    return route.abort()
                route.abort()

            page.route("**/*", safe)
            page.goto(url, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(2000)
            doc = page.content()
            b.close()
    else:
        buf = fetch(url)
        if buf.startswith(b"%PDF"):
            return attachment(buf)
        try:
            doc = buf.decode("utf8")
        except UnicodeDecodeError:
            doc = buf.decode("cp950", "replace")
    soup = BeautifulSoup(doc, "html.parser")
    for el in soup.select("script,style,footer,nav,header,noscript,svg"):
        el.decompose()
    body = clean(re.sub(r"\s+", " ", soup.get_text(" ", strip=True)))[:180000]
    if body.startswith("Block..."):  # E.SUN sends its refusal with status 200
        raise ValueError(BLOCKED)
    if url in (CUBE_LIST, CUBE_EATS) and not all(
        term in body for term in ("樂饗購", "Uber Eats", "Level 2")
    ):
        raise ValueError("未完整取得 CUBE 權益條款")
    return body


def product(url):
    soup = BeautifulSoup(fetch(url), "html.parser")
    tag = soup.select_one('meta[property="product:price:amount"],meta[itemprop=price]')
    cur = soup.select_one(
        'meta[property="product:price:currency"],meta[itemprop=priceCurrency]'
    )
    if tag and cur:
        return float(tag["content"].replace(",", "")), cur["content"]
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            row = json.loads(script.string)
            a = row["offers"]
            if isinstance(a, list):
                a = a[0]
            return float(a["price"]), a["priceCurrency"]
        except (ValueError, KeyError, TypeError, IndexError):
            continue
    return 0, ""


@lru_cache
def ocr():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)


def scan(buf):
    import numpy as np
    from PIL import Image

    image = Image.open(BytesIO(buf))
    if image.width * image.height > 24000000:
        raise ValueError("圖片過大")
    image.thumbnail((2200, 2200))
    result, _ = ocr()(np.asarray(image.convert("RGB"))[:, :, ::-1])
    return "\n".join(x[1] for x in result or [])


def attachment(buf):
    if len(buf) > 8000000:
        raise ValueError("附件上限 8 MB")
    if buf.startswith(b"%PDF"):
        import pymupdf

        with pymupdf.open(stream=buf, filetype="pdf") as pdf:
            if len(pdf) > 20:
                raise ValueError("PDF 上限 20 頁")
            body = []
            for p in pdf:
                if p.rect.width * p.rect.height > 4000000:
                    raise ValueError("PDF 尺寸過大")
                body.append(
                    p.get_text().strip() or scan(p.get_pixmap(dpi=125).tobytes())
                )
            return clean("\n".join(body))[:50000]
    return clean(scan(buf))[:50000]


def forex():
    r = json.loads(fetch("https://open.er-api.com/v6/latest/TWD"))
    if r.get("base_code") != "TWD":
        raise ValueError("匯率缺少台幣基準")
    s = store.settings()
    s.rates = {k: round(1 / v, 8) for k, v in r["rates"].items() if v > 0}
    s.fxdate = (
        parsedate_to_datetime(r["time_last_update_utc"])
        .astimezone(TZ)
        .date()
        .isoformat()
    )
    store.put("settings", s)
    return s.fxdate


def signature(body):
    core = [
        re.sub(r"\s+", "", x)
        for x in re.split("[。；\n]", body)
        if re.search(
            r"%|％|回饋|消費|加碼|登錄|折抵|現金|滿額|上限|信用卡|限量|點數", x
        )
    ]
    if (
        len(body) < 80
        or not core
        or not re.search(r"\d+\s*[%％]|\d+\s*(元|點)|滿\s*[0-9,]+", body)
    ):
        raise ValueError("未辨識到優惠內容")
    return hashlib.sha256("".join(core).encode()).hexdigest()

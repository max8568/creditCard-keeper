import asyncio
import json
import logging
import re
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from telegram.error import TelegramError

from . import bot, collect, discovery
from .catalog import MERCHANTS, seed
from .engine import identify, quote, status
from .extract import parse
from .model import (
    DATA,
    ROOT,
    TZ,
    Card,
    Offer,
    Settings,
    Source,
    Subscription,
    clean,
    now,
    stamp,
    store,
)
from .sources import attachment, forex, product, webpage

logging.getLogger("httpx").setLevel(logging.WARNING)
credentials = DATA / "telegram.bin"
scheduler = AsyncIOScheduler(timezone=TZ)
tasks = set()


def launch(work):
    task = asyncio.create_task(work)
    tasks.add(task)
    task.add_done_callback(tasks.discard)


async def daily():
    await collect.refresh(send=bot.send)


def schedule():
    h, m = map(int, store.settings().schedule.split(":"))
    scheduler.add_job(
        daily,
        "cron",
        hour=h,
        minute=m,
        second=0,
        timezone=TZ,
        misfire_grace_time=1,
        coalesce=True,
        id="daily",
        replace_existing=True,
    )


async def connect():
    if not credentials.exists():
        return
    try:
        import win32crypt

        d = json.loads(
            win32crypt.CryptUnprotectData(
                credentials.read_bytes(), None, None, None, 0
            )[1]
        )
        await bot.start(d["token"], d["user"])
    except Exception as e:  # noqa: BLE001 - a broken local credential must not block web startup
        store.log("Telegram", "連線失敗 " + type(e).__name__)


@asynccontextmanager
async def lifespan(app):
    seed(store)
    discovery.resume(store)
    schedule()
    scheduler.start()
    launch(connect())
    yield
    scheduler.shutdown(wait=False)
    for task in list(tasks):
        task.cancel()
    await bot.stop()


api = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
api.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)


@api.middleware("http")
async def protect(request, call_next):
    if request.url.path.startswith("/api") and (
        request.headers.get("x-keeper") != "local"
        or request.headers.get("sec-fetch-site", "same-origin")
        not in ("same-origin", "none")
    ):
        return JSONResponse({"detail": "僅限本機同源操作"}, 403)
    r = await call_next(request)
    r.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
    )
    r.headers["Cache-Control"] = "no-store"
    return r


@api.exception_handler(RequestValidationError)
async def bad_input(req, e):
    error = e.errors()[0]
    message = error["msg"]
    if error["type"] == "value_error":
        message = message.removeprefix("Value error, ")
    else:
        message = "欄位錯誤 " + message
    return JSONResponse({"detail": message[:160]}, 422)


@api.exception_handler(ValueError)
async def invalid(req, e):
    return JSONResponse(
        {
            "detail": str(e)[:160]
            if type(e) == ValueError
            else "資料格式錯誤，請檢查日期與數值"
        },
        400,
    )


@api.get("/api/state")
def state():
    t = now()
    return {
        "cards": store.rows("cards")[::-1],
        "discovery": {
            j["id"]: j for j in store.rows("discovery") if store.get("cards", j["id"])
        },
        "offers": [{**o.model_dump(), "status": status(o, t)} for o in store.offers()],
        "subs": store.rows("subs")[::-1],
        "sources": store.rows("sources")[::-1],
        "settings": store.settings(),
        "logs": store.rows("logs", 200),
        "versions": store.rows("versions", 200),
        "merchants": list(MERCHANTS),
        "running": collect.running,
        "searching": bool(discovery.active),
        "bot": bool(bot.app and bot.app.running and bot.app.updater.running),
        "now": stamp(),
        "advice": collect.switches(),
    }


class Query(BaseModel):
    q: str = Field(min_length=1, max_length=500)
    amount: float = Field(default=0, ge=0, le=1e9)
    currency: str = ""
    area: Literal["", "國內", "海外"] = ""
    graph: bool = False
    limit: int = Field(default=100000, ge=100, le=10000000)
    kind: Literal["normal", "registered", "switch"] = "normal"
    method: str = ""


@api.post("/api/quote")
def calculate(q: Query):
    if q.q.startswith("https://") and not q.amount and not identify(q.q)[1]:
        try:
            q.amount, q.currency = product(q.q.split()[0])
        except (ValueError, KeyError, OSError, httpx.HTTPError, TypeError):
            store.log("商品", "無法取得公開售價，改由使用者輸入")
    return quote(store, **q.model_dump())


@api.post("/api/matrix")
def matrix(q: Query):
    return {
        m: quote(
            store,
            m,
            q.amount or 1000,
            q.currency,
            q.area or "國內",
            annual=False,
            method=q.method,
        )[q.kind]
        for m in MERCHANTS
    }


@api.post("/api/cards")
async def card(c: Card):
    if clean(c.name + c.tags + c.plan) != c.name + c.tags + c.plan:
        raise ValueError("請移除私人資訊")
    old = store.get("cards", c.id)
    if old and old["plan"] != c.plan:
        c.changed = stamp()
    saved = store.savecard(c)
    if not old or (old["name"] != c.name and c.group == c.id):
        discovery.enqueue(store, saved)
    return saved


@api.post("/api/cards/{i}/discover")
async def discover(i: str, choice: str | None = None):
    saved = store.get("cards", i)
    if not saved:
        raise ValueError("找不到卡片")
    discovery.enqueue(store, saved, choice)
    return True


@api.post("/api/drop/{i}")
def drop(i: str, body: dict):
    old = store.get("cards", i)
    if not old or old["name"] != body.get("confirm"):
        raise ValueError("請確認卡片名稱")
    store.remove(i)
    return True


@api.post("/api/subs")
def sub(s: Subscription):
    if s.card and not store.get("cards", s.card):
        raise ValueError("找不到卡片")
    return store.put("subs", s)


@api.post("/api/offers")
def offer(o: Offer):
    if o.group not in {c.group for c in store.cards()} and o.state == "已確認":
        raise ValueError("請選擇持有卡片")
    o.note = clean(o.note)
    o.title = clean(o.title)
    if (
        o.source
        and not any(s["url"] == o.source for s in store.rows("sources"))
        and (
            clean(o.source.split("?")[0]) != o.source.split("?")[0]
            or re.search(r"(?i)[?&](token|key|password|session)=", o.source)
        )
    ):
        raise ValueError("來源包含敏感資訊")
    o.verified = stamp()
    o.manual = True
    if (
        o.state == "已確認"
        and not o.personal
        and o.id.startswith("auto-")
        and store.get("offers", o.id)
    ):
        with store.lock:
            discovery.add_source(store, o.title + " · 官方條款", o.source, "其他")
    return store.put("offers", o, "手動修正")


@api.post("/api/sources")
def source(s: Source):
    old = store.get("sources", s.id) or {}
    if old.get("url") != s.url:
        s.digest = s.checked = s.error = ""
    return store.put("sources", s)


@api.post("/api/sources/{i}/confirm")
def confirm(i: str):
    """Renew what was already confirmed. Offers awaiting review still need a look each."""
    src = store.get("sources", i)
    if not src:
        raise ValueError("找不到來源")
    count = 0
    with store.lock:
        for o in store.offers():
            if (
                o.source == src["url"]
                and o.state == "已確認"
                and not o.personal
                and status(o, now()) != "已到期"
            ):
                o.verified = stamp()
                o.manual = True
                store.put("offers", o)
                count += 1
    store.log("核對", f"{src['name']} · 整頁確認 {count} 筆")
    return count


@api.get("/api/text/{i}")
def evidence(i: str):
    return (store.get("drafts", i) or {}).get("body", "尚未擷取到條款")


@api.post("/api/settings")
async def settings(s: Settings):
    store.put("settings", s)
    schedule()
    return True


@api.post("/api/telegram")
async def configure(body: dict):
    import win32crypt

    token, user = body.get("token", ""), str(body.get("user", ""))
    if not re.fullmatch(r"[0-9]+:[\w-]{24,}", token) or not re.fullmatch(
        r"[1-9]\d{4,15}", user
    ):
        raise ValueError("請檢查 Bot Token 及數字 User ID")
    await bot.stop()
    try:
        await bot.start(token, user)
    except (TelegramError, ValueError, RuntimeError, OSError):
        await bot.stop()
        await connect()
        raise ValueError("無法連線，請確認 Token")
    credentials.write_bytes(
        win32crypt.CryptProtectData(
            json.dumps({"token": token, "user": user}).encode(),
            "Keeper",
            None,
            None,
            None,
            0,
        )
    )
    return True


@api.post("/api/fx")
def fx():
    try:
        return forex()
    except (ValueError, KeyError, TypeError, OSError, httpx.HTTPError):
        raise ValueError("匯率更新失敗，保留上次結果")


@api.post("/api/refresh")
async def refresh(body: dict):
    if collect.running:
        raise ValueError("已有更新執行中")
    launch(collect.refresh(body.get("id", ""), bot.send, 0 if body.get("id") else 3))
    return True


@api.post("/api/upload")
def upload(file: UploadFile):
    try:
        return attachment(file.file.read(8000001))
    except Exception:  # noqa: BLE001 - normalize errors from all native decoders
        raise ValueError("附件解析失敗，請確認是 8 MB 內的圖片或 PDF")


@api.post("/api/preview")
def preview(body: dict):
    s = body["text"].strip()
    url = s if s.startswith("https://") else ""
    try:
        return parse(webpage(url) if url else s, url)
    except Exception:  # noqa: BLE001 - do not expose private input in parser failures
        raise ValueError("無法解析，請改貼條款文字或關閉 AI 後重試")


api.mount("/", StaticFiles(directory=ROOT / "dist", html=True, check_dir=False))

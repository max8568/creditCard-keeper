import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import httpx
import pytest

from backend import bot, collect, server
from backend import discovery as d
from backend.engine import quote
from backend.model import Card, Offer, Source, Store

CATALOG = """
<a data-card-item href="/cards/ctbc_lol.html"><p>中國信託</p><h2>英雄聯盟信用卡</h2></a>
<a data-card-item href="/cards/a.html"><p>中國信託</p><h2>LINE Pay 經典</h2></a>
<a data-card-item href="/cards/b.html"><p>中國信託</p><h2>LINE Pay 旗艦</h2></a>
<a data-card-item href="https://invalid.example"><p>其他</p><h2>英雄聯盟信用卡</h2></a>
"""
PRODUCT = """
<main><div><p>中國信託</p><h1>英雄聯盟信用卡 回饋整理</h1></div>
<h2>回饋方案</h2><div>
<article><span>國外實體商店 2.5%</span><span>2.5%</span><p>含基本回饋</p></article>
<article><span>國內外一般消費 1%</span><span>1%</span></article>
<article><span>限時 8%</span><span>8%</span></article>
</div><p>國外實體商店 2.5%（至 2099-12-31）限時 8%（至 2020-01-01）</p></main>
"""


@pytest.fixture
def db(tmp_path, monkeypatch):
    db = Store(tmp_path / "cards.sqlite")
    for module in (server, collect, bot):
        monkeypatch.setattr(module, "store", db)
    pages = {
        d.INDEX: CATALOG,
        d.INDEX + "ctbc_lol.html": PRODUCT,
        d.INDEX + "b.html": PRODUCT.replace("英雄聯盟信用卡", "LINE Pay 旗艦"),
    }
    monkeypatch.setattr(d, "fetch", lambda url: pages[url].encode())
    return db


async def finish():
    while d.tasks:
        await asyncio.gather(*list(d.tasks))


def test_web_and_review(db):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=server.api),
            base_url="http://testserver",
            headers={"x-keeper": "local"},
        ) as client:
            res = await client.post("/api/cards", json={"name": "中信 LOL"})
            i = res.json()["id"]
            await finish()
            state = (await client.get("/api/state")).json()
            assert state["discovery"][i]["state"] == "done" and not state["searching"]
            assert len(db.offers()) == 2 and len(db.rows("sources")) == 2
            assert not quote(db, "momo 1000")["normal"]
            physical, base = sorted(db.offers(), key=lambda o: -o.rate)
            assert (physical.method, physical.area, physical.end) == (
                "實體刷卡",
                "海外",
                "2099-12-31",
            )
            assert base.merchant == "*" and not base.end
            row = {**base.model_dump(), "state": "已確認"}
            for start, end, fields in [
                ("", "", "開始日期和截止日期"),
                ("", "2099-12-31", "開始日期"),
                ("2025-01-01", "", "截止日期"),
            ]:
                missing = await client.post(
                    "/api/offers", json={**row, "start": start, "end": end}
                )
                assert missing.status_code == 422
                assert missing.json()["detail"] == (
                    f"請依官方條款填寫{fields}，或先儲存為「待確認」。"
                )
            assert db.get("offers", base.id)["state"] == "待確認"
            row.update(start="2025-01-01", end="2099-12-31", origin="")
            assert (await client.post("/api/offers", json=row)).status_code == 422
            row.update(
                source="https://example.org/terms", note="人工核對", locked=["rate"]
            )
            assert base.unit == "待核對"
            assert (await client.post("/api/offers", json=row)).status_code == 422
            row.update(unit="現金")
            assert (await client.post("/api/offers", json=row)).status_code == 200
            assert any(s["url"] == row["source"] for s in db.rows("sources"))
            assert quote(db, "momo 1000")["normal"][0]["net"] == 10
            await client.post(f"/api/cards/{i}/discover")
            await finish()
            assert (
                len(db.offers()) == 2
                and db.get("offers", base.id)["note"] == "人工核對"
            )
            card = db.get("cards", i)
            await client.post("/api/cards", json={**card, "name": "尚未收錄"})
            await finish()
            assert db.get("discovery", i)["state"] == "missing"

    asyncio.run(run())


def test_telegram_choice(db, monkeypatch):
    monkeypatch.setattr(bot, "owner", 123)
    ctx = Obj(user_data={})
    msg = Obj(text="新增 中信 LINE Pay", reply_text=AsyncMock())
    update = Obj(
        effective_user=Obj(id=123),
        effective_chat=Obj(id=123, type="private"),
        effective_message=msg,
        callback_query=None,
    )

    async def run():
        await bot.handler(update, ctx)
        await finish()
        buttons = msg.reply_text.await_args.kwargs["reply_markup"].inline_keyboard
        assert len(buttons) == 2 and not db.offers()
        # A callback from an earlier message must still identify the same product.
        job = db.rows("discovery")[0]
        job["choices"].reverse()
        db.put("discovery", job)
        update.callback_query = Obj(
            data=buttons[1][0].callback_data, answer=AsyncMock()
        )
        await bot.handler(update, ctx)
        await finish()
        assert "尚未列入排名" in msg.reply_text.await_args.args[0]
        assert len(db.offers()) == 2 and all(
            o.source.endswith("/b.html") for o in db.offers()
        )
        with pytest.raises(ValueError):
            d.enqueue(
                db, db.rows("cards")[0], buttons[0][0].callback_data.split(":")[-1]
            )

    asyncio.run(run())


def test_backfill_and_daily(db, monkeypatch):
    card = db.savecard(Card(name="中信LOL"))
    db.put(
        "offers",
        Offer(
            title="中信 LOL 國外實體商店（含基本回饋）",
            area="海外",
            group=card["group"],
            end="2099-12-31",
            rate=2.5,
            source=d.LOL,
            note="參考 " + d.INDEX + "ctbc_lol.html",
        ),
    )

    async def run():
        d.resume(db)
        await finish()
        d.resume(db)
        assert not d.active

    asyncio.run(run())
    assert len(db.offers()) == 2
    job = db.get("discovery", card["id"])
    src = Source(**db.get("sources", job["source"]))
    assert collect.read_source(src) == []
    monkeypatch.setattr(
        d, "fetch", lambda _: PRODUCT.replace("中國信託", "玉山").encode()
    )
    with pytest.raises(ValueError, match="發卡行"):
        collect.read_source(src)
    assert db.get("discovery", card["id"])["state"] == "failed"
    monkeypatch.setattr(d, "fetch", lambda _: PRODUCT.replace("1%", "3%").encode())
    assert "新增 1 筆" in collect.read_source(src)[0]
    assert len(db.offers()) == 3
    assert collect.read_source(src) == []
    db.remove(card["id"])
    monkeypatch.setattr(d, "fetch", lambda _: pytest.fail("已移除的卡不應繼續抓取"))
    assert collect.read_source(src) == []


def test_confirmed_offer_is_not_imported_again(db, monkeypatch):
    base = "<article><span>國內外一般消費 1%</span><span>1%</span></article>"
    page = PRODUCT.replace(base, base.replace("國內外", "大大：國內外") + base)
    monkeypatch.setattr(d, "fetch", lambda _: page.encode())
    card = db.savecard(Card(name="中信 LOL"))
    entry = {"bank": "中國信託", "name": "英雄聯盟信用卡", "slug": "ctbc_lol"}
    job = d.lookup(db, {"id": card["id"], "name": card["name"], "entry": entry})
    assert len(db.offers()) == 2
    # 確認時依規定補上日期、單位，並換成官方網址。
    o = next(o for o in db.offers() if o.title.startswith("大大"))
    confirmed = {"state": "已確認", "unit": "現金", "source": d.LOL}
    dates = {"start": "2026-07-01", "end": "2099-12-31"}
    db.put("offers", Offer(**{**o.model_dump(), **confirmed, **dates}))
    src = Source(**db.get("sources", job["source"]))
    assert collect.read_source(src) == []
    assert len(db.offers()) == 2
    # 比較網站列出新的截止日，仍視為新一期活動。
    page = page.replace("2099-12-31", "2100-12-31")
    assert "新增 1 筆" in collect.read_source(src)[0]


def test_no_source_recovery(db, monkeypatch):
    card = db.savecard(Card(name="中信 LOL"))

    async def run():
        with monkeypatch.context() as m:
            m.setattr(d, "fetch", lambda _: b"empty")
            d.resume(db)
            await finish()
        assert db.get("discovery", card["id"])["state"] == "failed"
        monkeypatch.setattr(collect, "forex", lambda: None)
        send = AsyncMock()
        await collect.refresh(send=send, retries=0)
        assert "新增 2 筆待確認" in send.await_args.args[0]
        assert db.get("discovery", card["id"])["state"] == "done"

    asyncio.run(run())


def test_disabled_source(db, monkeypatch):
    card = db.savecard(Card(name="中信 LOL"))
    src = Source(name="自行停用", url=d.INDEX + "ctbc_lol.html", enabled=False)
    db.put("sources", src)
    d.directory(db)
    monkeypatch.setattr(d, "fetch", lambda _: pytest.fail("不應連線"))

    async def run():
        await d.enqueue(db, card)

    asyncio.run(run())
    assert db.get("discovery", card["id"])["state"] == "paused"
    assert not db.offers() and not db.get("sources", src.id)["enabled"]


def test_points_monitor_never_revalidates_bank(db, monkeypatch):
    card = db.savecard(Card(name="星展饗樂", group="dbs"))
    bank = d.BANKS[4]
    o = Offer(
        title="一般消費積分",
        group="dbs",
        rate=100 / 30,
        rounded=True,
        unit="星展活利積分",
        source=bank,
        state="已確認",
        end="2099-12-31",
    )
    db.put("offers", o)
    db.put("sources", Source(id="dbs", name="星展饗樂", url=bank, error="HTTP 403"))
    entry = {"bank": "星展銀行", "name": "饗樂生活卡", "slug": "dbs_live_fresh"}
    product = """<main><div><p>星展銀行</p><h1>饗樂生活卡 回饋整理</h1></div>
      <h2>回饋方案</h2><div>
      <article><span>一般消費</span><span>詳見來源</span><p>每 30 元 1 點活利積分</p></article>
      <article><span>指定餐廳</span><span>詳見來源</span><p>雙倍積分</p></article>
      </div></main>"""
    monkeypatch.setattr(d, "fetch", lambda _: product.encode())
    job = d.lookup(db, {"id": card["id"], "name": card["name"], "entry": entry})
    assert "2 筆積分條款僅追蹤異動" in job["message"]
    src = Source(**db.get("sources", job["source"]))
    assert "30 元" in db.get("drafts", src.id)["body"]
    assert collect.read_source(src) == []
    product = product.replace("30 元", "50 元")
    assert "條件異動" in collect.read_source(src)[0]
    assert collect.read_source(src) == []
    assert db.get("sources", "dbs")["error"] == "HTTP 403"
    assert db.offers() == [o]


def test_parallel_rename(db, monkeypatch):
    card = db.savecard(Card(name="中信 LOL"))

    def renamed(_):
        db.savecard(Card(**{**card, "name": "中信 LINE Pay"}))
        return PRODUCT.encode()

    d.directory(db)
    monkeypatch.setattr(d, "fetch", renamed)

    async def run():
        d.enqueue(db, card)
        await finish()

    asyncio.run(run())
    job = db.get("discovery", card["id"])
    assert job["name"] == "中信 LINE Pay" and job["state"] == "choose"
    assert not db.offers()

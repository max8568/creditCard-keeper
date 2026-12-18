import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest

from backend import bot, extract
from backend.catalog import seed
from backend.engine import quote
from backend.model import Card, Store

from .test_keeper import T, rule


def test_telegram(tmp_path, monkeypatch):
    monkeypatch.setattr(bot.discovery, "enqueue", lambda *args, **kwargs: None)
    db = Store(tmp_path / "bot.sqlite")
    seed(db)
    monkeypatch.setattr(bot, "store", db)
    monkeypatch.setattr(extract, "store", db)
    monkeypatch.setattr(bot, "owner", 123)
    monkeypatch.setattr(bot, "quote", lambda *a, **kw: quote(*a, **kw, t=T))
    ctx = Obj(user_data={})
    msg = Obj(reply_text=AsyncMock(), photo=None, document=None)
    update = Obj(
        effective_user=Obj(id=123),
        effective_chat=Obj(id=123, type="private"),
        effective_message=msg,
        callback_query=None,
    )

    def run(s):
        msg.text = s
        asyncio.run(bot.handler(update, ctx))
        return msg.reply_text.await_args.args[0]

    assert "360" in run("momo 12000")
    assert "已新增" in run("新增 測試卡")
    assert "確認刪除" in run("刪除 測試卡")
    assert len(db.cards()) == 11
    assert "已綁定" in run("Netflix 綁定 國泰CUBE")
    assert "已更新" in run("台新目前是數趣刷")
    assert db.get("cards", "c2")["plan"] == "數趣刷"
    assert "金額區間" in run("蝦皮")
    assert "前三名" not in run("2000")
    assert "已加入" not in run("新增優惠 滿2000 回饋 5%")


def test_price(tmp_path):
    db = Store(tmp_path / "test.sqlite")
    db.savecard(Card(name="A", group="a"))
    db.put("offers", rule(rate=2))
    db.put("offers", rule(rate=5, method="LINE Pay", cost=40))
    db.put("offers", rule(rate=20, method="禮物卡"))
    x = quote(db, "蝦皮 1000", t=T)
    assert x["normal"][0]["net"] == 20
    assert x["extra"][0]["net"] == 200
    assert quote(db, "蝦皮 5000", t=T)["normal"][0]["method"] == "LINE Pay"


def test_ai_off(tmp_path, monkeypatch):
    db = Store(tmp_path / "test.sqlite")
    monkeypatch.setattr(extract, "store", db)
    monkeypatch.setattr(extract, "cli", lambda *args: pytest.fail("AI must be off"))
    assert extract.parse("現金回饋 2%")[0].state == "待確認"


def test_no_stacking(tmp_path):
    db = Store(tmp_path / "test.sqlite")
    db.savecard(Card(name="A", group="a"))
    db.put("offers", rule(rate=2))
    db.put("offers", rule(rate=3))
    db.put("offers", rule(rate=9, reg=True, minimum=1000))
    db.put("offers", rule(rate=15, state="待確認"))
    assert quote(db, "蝦皮 999", t=T)["registered"] == []
    q = quote(db, "蝦皮 1000", t=T)
    assert q["normal"][0]["net"] == 30 and q["registered"][0]["net"] == 90

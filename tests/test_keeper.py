import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace as Obj

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import bot, collect, extract, server, sources
from backend.catalog import BANKS, IDS, MERCHANTS, seed
from backend.engine import identify, quote, status
from backend.extract import parse
from backend.model import TZ, Card, Offer, Settings, Source, Store
from backend.sources import attachment, public, signature

T = datetime(2026, 12, 18, 15, tzinfo=TZ)


@pytest.fixture
def db(tmp_path, monkeypatch):
    d = Store(tmp_path / "test.sqlite")
    seed(d)
    for module in (server, bot, collect, extract):
        monkeypatch.setattr(module, "store", d)
    return d


def rule(g="a", **kw):
    params = {
        "group": g,
        "title": "例",
        "end": "2026-12-31",
        "verified": T.isoformat(),
        "rate": 1,
        "source": "https://example.org",
        "state": "已確認",
    }
    return Offer(**{**params, **kw})


def test_catalog(db):
    assert len(db.cards()) == 10 and len(db.rows("subs")) == 5 and len(MERCHANTS) == 12
    for name in MERCHANTS:
        assert identify(name + " 1000") == (name, 1000, "TWD")
        result = quote(db, name + " 1000", t=T)
        assert len(result["normal"]) >= 3
        assert all(
            db.get("offers", id)["source"]
            for a in result["normal"]
            for id in a["items"]
        )
    assert identify("https://shopee.tw/item.1234?ref=1") == ("蝦皮", 0, "TWD")
    assert identify("Claude USD 20") == ("Claude", 20, "USD")


def test_shared(db):
    c = Card(**db.get("cards", "c1"))
    c.tags = "台新自扣升級已生效"
    c.plan = "數趣刷"
    db.savecard(c)
    assert db.get("cards", "c2")["plan"] == c.plan
    r = quote(db, "ChatGPT 1000", t=T)
    assert r["normal"][0]["net"] == 33
    assert sum(a["group"] == "richart" for a in r["normal"]) == 1
    assert r["year"][0]["months"] == 1
    assert "需登錄" in bot.format_result(r)


def test_local(db):
    r = quote(db, "momo 12000", t=T)
    assert r["normal"][0]["net"] == 360
    assert not r["registered"]
    r = quote(db, "momo 100000", t=T)
    assert r["normal"][0]["net"] == 2000
    assert r["registered"][0]["net"] == 1600
    assert not any(
        a["group"] == "momo" for a in quote(db, "Google One 100", t=T)["normal"]
    )


def test_fx(db):
    db.put("settings", Settings(rates={"TWD": 1, "USD": 32}))
    q = quote(db, "Claude USD 20", t=T)
    assert q["area"] == "海外" and q["amount"] == 640 and q["normal"][0]["net"] == 3.2
    assert quote(db, "Netflix 390", t=T)["alt"]["area"] == "海外"


def test_thresholds(tmp_path):
    d = Store(tmp_path / "ranges.sqlite")
    for g, r, c in [("A", 10, 100), ("B", 5, 500), ("C", 3, 0)]:
        d.savecard(Card(name=g, group=g))
        d.put("offers", rule(g, rate=r, cap=c))
    q = quote(d, "momo 20000", graph=True, t=T)
    assert [a["net"] for a in q["normal"]] == [600, 500, 100]
    assert [z["card"] for z in q["zones"]] == ["A", "B", "C"]
    assert q["zones"][1]["lo"] == 2001
    assert q["regZones"] == []


def test_time():
    assert status(rule(), T + timedelta(hours=72)) == "已確認"
    assert status(rule(), T + timedelta(hours=73)) == "待確認"
    assert status(rule(end="2026-12-17"), T) == "已到期"
    assert status(rule(start="2026-12-19"), T) == "尚未開始"
    assert status(rule(state="待確認"), T) == "待確認"


def test_manual_time():
    o = rule(manual=True, end="2027-01-10")
    assert status(o, T + timedelta(days=20)) == "已確認"
    assert status(o, T + timedelta(days=24)) == "已到期"
    o = rule(manual=True, end="2027-12-31")
    assert status(o, T + timedelta(days=30)) == "已確認"
    assert status(o, T + timedelta(days=31)) == "待確認"


def test_cube_dining_level_two(db):
    card = Card(**db.get("cards", "c6"))
    card.plan = "樂饗購"
    db.savecard(card)

    def cube(q, section="normal", area="國內", t=T):
        return next(
            (x for x in quote(db, q, area=area, t=t)[section] if x["group"] == "cube"),
            None,
        )

    assert cube("Uber Eats 1000")["net"] == 3
    card.tags = "Level 2"
    db.savecard(card)
    seed(db)
    assert cube("UberEats 1000")["net"] == 30
    assert cube("Uber Eats 1000", "registered")["net"] == 70
    assert cube("Uber Eats 3000", "registered")["net"] == 190
    assert cube("Uber Eats 1000", "registered", t=T + timedelta(days=3)) is None
    assert cube("Uber Eats 1000", area="海外")["net"] == -12
    assert cube("Uber 1000")["net"] == 3
    assert cube("momo 1000")["net"] == 3
    assert cube("麥當勞 1000")["net"] == 30
    assert cube("麥當勞 1000", "registered") is None
    card.plan = "玩數位"
    db.savecard(card)
    assert cube("Uber Eats 1000")["net"] == 3
    assert cube("Uber Eats 1000", "registered") is None


def test_cube_plan_registered(db):
    card = Card(**db.get("cards", "c6"))
    card.plan, card.tags = "樂饗購", "Level 2"
    db.savecard(card)
    seed(db)
    q = quote(db, "Uber Eats 1000", t=T)
    cube = q["registered"][0]
    assert cube["group"] == "cube" and not cube["joined"]
    assert "須成功登錄" in cube["reasons"][0]
    assert any(x["group"] == "cube" for x in q["normal"])
    card.tags = "Level 2,樂饗購已登錄"
    db.savecard(card)
    q = quote(db, "Uber Eats 1000", t=T)
    cube = q["registered"][0]
    assert cube["group"] == "cube" and cube["net"] == 70 and cube["joined"]
    assert "已登錄「樂饗購」" in cube["reasons"][0]
    assert "須成功登錄" not in cube["reasons"][0]
    # 已登錄的回饋比較多，CUBE 不在一般優惠重複列出。
    assert all(x["group"] != "cube" for x in q["normal"])
    assert cube["plan"] == "樂饗購"
    # PChome 單筆滿額不限方案：不顯示方案名，也不算樂饗購已登錄。
    q = quote(db, "PChome 5000", t=T)["registered"]
    pchome = next(x for x in q if x["group"] == "cube")
    assert pchome["plan"] == "" and not pchome["joined"]


def test_quote_reasons(db):
    result = quote(db, "momo 12000", t=T)
    top, second, third = result["normal"][:3]
    assert "360 mo幣" in " ".join(top["reasons"])
    assert "多 240 元" in top["reasons"][-1]
    assert all("相同" in a["reasons"][-1] for a in [second, third])
    assert top["reasons"][0] in bot.format_result(result)
    capped = quote(db, "momo 100000", t=T)
    assert "已達上限 2,000 mo幣" in " ".join(capped["normal"][0]["reasons"])
    registered = " ".join(capped["registered"][0]["reasons"])
    assert (
        "登錄" in registered and "滿 20,000 元" in registered and "可併用" in registered
    )
    assert "切換" in " ".join(result["switch"][0]["reasons"])


def test_dbs_points_display(tmp_path, monkeypatch):
    db = Store(tmp_path / "points.sqlite")
    monkeypatch.setattr(bot, "store", db)
    db.savecard(Card(name="星展饗樂", group="dbs"))
    db.put("offers", rule("dbs", unit="星展活利積分", rate=100 / 30, rounded=True))
    assert not quote(db, "momo 3000", t=T)["normal"]
    settings = db.settings()
    settings.points["星展活利積分"] = 0.04
    db.put("settings", settings)
    result = quote(db, "momo 3000", t=T)
    assert result["normal"][0]["net"] == 4
    lines = bot.format_result(result)
    assert "每 30 元累積 1 點" in lines and "3.3333%" not in lines


def test_subscription_reasons(db):
    q = quote(db, "Netflix", t=T)
    assert all(z["reasons"] for z in q["zones"] + q["regZones"])
    assert "一般消費估算" in bot.format_result(q)
    assert "海外手續費" in " ".join(q["alt"]["zones"][0]["reasons"])
    assert "海外手續費" not in " ".join(q["zones"][0]["reasons"])


def test_access(db, monkeypatch):
    monkeypatch.setattr(server.discovery, "enqueue", lambda *args: None)
    monkeypatch.setattr(bot, "owner", 888)
    u = Obj(effective_chat=Obj(id=888, type="private"), effective_user=Obj(id=888))
    assert bot.authorized(u)
    u.effective_chat.type = "group"
    assert not bot.authorized(u)
    u.effective_user.id = 999
    u.effective_chat.type = "private"
    assert not bot.authorized(u)
    client = TestClient(server.api)
    assert client.get("/api/state").status_code == 403
    client.headers.update({"x-keeper": "local"})
    assert (
        client.get("/api/state", headers={"sec-fetch-site": "cross-site"}).status_code
        == 403
    )
    assert client.get("/api/state").status_code == 200
    assert client.post("/api/drop/c1", json={}).status_code == 400
    assert (
        client.post("/api/drop/c1", json={"confirm": "台新 @GoGo"}).status_code == 200
    )
    assert len(db.cards()) == 9
    assert client.post("/api/cards", json={"name": "新卡"}).status_code == 200
    assert (
        client.post("/api/cards", json={"name": "4000 1234 1234 0000"}).status_code
        == 400
    )


def test_ingest(db):
    with pytest.raises(ValueError):
        public("https://127.0.0.1/bad")
    with pytest.raises(ValueError):
        signature("不可用")
    o = parse("momo 滿 3000 回饋 5% 最高 300 需登錄")[0]
    assert (o.rate, o.minimum, o.cap, o.reg, o.state) == (5, 3000, 300, True, "待確認")
    import pymupdf

    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((30, 50), "CreditCard 10%")
        assert "10%" in attachment(pdf.tobytes())


def test_refresh(db, monkeypatch):
    source = Source(**db.get("sources", "momo"))
    body = "消費回饋 3% " * 30
    monkeypatch.setattr(collect, "webpage", lambda *args: body)
    assert collect.read_source(source) == []
    body = "消費回饋 4% " * 30
    assert collect.read_source(source)
    assert db.get("offers", "rule16")["state"] == "待確認"
    assert db.rows("versions", 1)[0]["before"]["state"] == "已確認"
    attempts = []

    async def sleep(sec):
        assert sec == 600

    def fail(s):
        attempts.append(s.id)
        raise TimeoutError

    monkeypatch.setattr(collect.asyncio, "sleep", sleep)
    monkeypatch.setattr(collect, "read_source", fail)
    assert asyncio.run(collect.refresh("momo"))
    assert len(attempts) == 4


MOMO_PAGE = "momo 購物網回饋 3%。店外一般消費回饋 1%。消費活動至 2026/12/31。" * 5


def read_twice(db, monkeypatch, before, after):
    pages = iter([before, after])
    monkeypatch.setattr(collect, "webpage", lambda *args: next(pages))
    collect.read_source(Source(**db.get("sources", "momo")))
    return collect.read_source(Source(**db.get("sources", "momo")))


@pytest.mark.parametrize(
    "old, new, states",
    [
        # 只改文案，回饋率和截止日都沒動。
        ("momo 購物網回饋", "momo 購物網刷卡享回饋", ("已確認", "已確認")),
        # 其他段落也有 1%，仍要發現這裡少了一處。
        ("店外一般消費回饋 1%", "店外一般消費回饋 0.5%", ("已確認", "待確認")),
        ("2026/12/31", "2026/11/30", ("待確認", "待確認")),
    ],
)
def test_page_change_reopens_only_affected_offers(db, monkeypatch, old, new, states):
    count = -1 if old.startswith("2026") else 1
    notes = read_twice(db, monkeypatch, MOMO_PAGE, MOMO_PAGE.replace(old, new, count))
    assert tuple(db.get("offers", i)["state"] for i in ("rule16", "rule17")) == states
    assert ("維持已確認" in notes[0]) == ("待確認" not in states)


def test_page_change_checks_fixed_amount(db, monkeypatch):
    db.put("offers", rule("momo", id="gift", rate=0, fixed=1500, source=BANKS[8]))
    page = MOMO_PAGE + "滿額回饋 1,500 mo幣。"
    read_twice(db, monkeypatch, page, page.replace("1,500", "1,000"))
    assert db.get("offers", "gift")["state"] == "待確認"
    assert db.get("offers", "rule16")["state"] == "已確認"


def test_unchanged_page_refreshes_rows_saved_before_a_field_existed(db, monkeypatch):
    row = db.get("offers", "rule16")
    del row["floor"]
    db.put("offers", row)
    read_twice(db, monkeypatch, MOMO_PAGE, MOMO_PAGE)
    assert db.get("offers", "rule16")["verified"] > row["verified"]


def test_ai_repeat_keeps_confirmed_offer(db, monkeypatch):
    db.put("settings", Settings(ai=True))
    o = Offer(**db.get("offers", "rule16"))
    monkeypatch.setattr(
        collect, "parse", lambda *a: [o.model_copy(update={"state": "待確認"})]
    )
    read_twice(db, monkeypatch, MOMO_PAGE, "全新版面。" + MOMO_PAGE)
    assert db.get("offers", "rule16")["state"] == "已確認"


def test_manual_confirmation_lasts_until_page_is_read(db, monkeypatch):
    monkeypatch.setattr(server.discovery, "enqueue", lambda *args: None)
    client = TestClient(server.api, headers={"x-keeper": "local"})
    row = {**db.get("offers", "rule16"), "state": "已確認"}
    assert client.post("/api/offers", json=row).status_code == 200
    saved = Offer(**db.get("offers", "rule16"))
    later = datetime.fromisoformat(saved.verified) + timedelta(days=5)
    assert status(saved, later) == "已確認"
    # 官網讀得到之後，恢復每天自動核對的 72 小時期限。
    read_twice(db, monkeypatch, MOMO_PAGE, MOMO_PAGE)
    assert status(Offer(**db.get("offers", "rule16")), later) == "待確認"


@pytest.mark.parametrize(
    "status_code, html, blocked",
    [
        (403, "", True),
        (202, "<script>challenge()</script>", True),
        (200, "<h1>Block...</h1><p>很抱歉，您所連結的這個網頁不存在</p>", True),
        (200, "<p>消費回饋 3%</p>", False),
    ],
)
def test_blocked_page_is_recognized(monkeypatch, status_code, html, blocked):
    monkeypatch.setattr(sources, "public", lambda url: None)
    transport = httpx.MockTransport(lambda _: httpx.Response(status_code, html=html))
    client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: client(transport=transport))
    if blocked:
        with pytest.raises(ValueError, match=sources.BLOCKED):
            sources.webpage("https://example.org")
    else:
        assert sources.webpage("https://example.org") == "消費回饋 3%"


def test_blocked_source_is_not_retried(db, monkeypatch):
    reads, waits, messages = [], [], []

    def page(url, dynamic):
        reads.append(url)
        if url == BANKS[8]:
            raise ValueError(sources.BLOCKED)
        raise TimeoutError

    async def sleep(seconds):
        waits.append(seconds)

    async def send(text):
        messages.append(text)

    monkeypatch.setattr(collect, "webpage", page)
    monkeypatch.setattr(collect, "forex", lambda: None)
    monkeypatch.setattr(collect.asyncio, "sleep", sleep)
    asyncio.run(collect.refresh(send=send))
    assert reads.count(BANKS[8]) == 1 and reads.count(BANKS[0]) == 4
    assert "富邦 momo 更新失敗 · " + sources.BLOCKED in messages[0]


def test_confirm_whole_page(db, monkeypatch):
    monkeypatch.setattr(server.discovery, "enqueue", lambda *args: None)
    client = TestClient(server.api, headers={"x-keeper": "local"})
    today = server.now()
    old = (today - timedelta(days=40)).isoformat()
    ends = {"end": "2099-12-31", "source": BANKS[8], "verified": old}
    for o in [
        rule("momo", id="stale", **ends),
        rule("momo", id="changed", **{**ends, "state": "待確認"}),
        rule("momo", id="mine", personal=True, **ends),
        rule("momo", id="over", **{**ends, "end": "2020-12-31", "start": "2020-01-01"}),
        rule("momo", id="elsewhere", **{**ends, "source": BANKS[0]}),
    ]:
        db.put("offers", o)
    for key in ("rule16", "rule17"):
        db.put("offers", {**db.get("offers", key), "state": "停用"})
    before = {o.id: o for o in db.offers()}
    res = client.post("/api/sources/momo/confirm", json={})
    assert res.status_code == 200 and res.json() == 1
    after = {o.id: o for o in db.offers()}
    assert {i for i in after if after[i] != before[i]} == {"stale"}
    assert status(after["stale"], today + timedelta(days=29)) == "已確認"
    assert client.post("/api/sources/none/confirm", json={}).status_code == 400


def test_schedule(db):
    server.schedule()
    job = server.scheduler.get_job("daily")
    assert job.misfire_grace_time == 1
    assert job.trigger.get_next_fire_time(None, T).hour == 0
    assert job.trigger.get_next_fire_time(None, T).day == 19


def test_locked(db, monkeypatch):
    src = Source(**db.get("sources", "momo"))
    body = "確認回饋 5% " * 46
    src.digest = "old"
    o = Offer(**db.get("offers", "rule16"))
    o.locked = ["rate"]
    db.put("offers", o)
    db.put("settings", Settings(ai=True))
    monkeypatch.setattr(collect, "webpage", lambda *a: body)
    monkeypatch.setattr(
        collect,
        "parse",
        lambda *a: [rule("momo", title=o.title, rate=5, source=src.url)],
    )
    collect.read_source(src)
    updated = db.get("offers", "rule16")
    assert updated["rate"] == 3 and updated["state"] == "待確認"


def test_notify(db, monkeypatch):
    messages = []

    async def send(text):
        messages.append(text)

    monkeypatch.setattr(collect, "read_source", lambda s: ["新優惠"])
    asyncio.run(collect.refresh("uni", send))
    asyncio.run(collect.refresh("uni", send))
    assert len(messages) == 1 and "新優惠" in messages[0]


def test_proof(db, monkeypatch):
    db.put("settings", Settings(ai=True))

    def model(name, prompt):
        if name == "claude":
            raise ValueError("unavailable")
        return [
            {
                "group": "momo",
                "rate": 5,
                "title": "測試",
                "note": "指定消費享5%",
                "end": "2026-12-31",
            }
        ]

    monkeypatch.setattr(extract, "cli", model)
    rows = extract.parse(
        "指定消費享5% 至 2026-12-31", db.get("sources", "momo")["url"], False
    )
    assert len(rows) == 1 and rows[0].state == "待確認"


def test_unicard(db):
    c = Card(**db.get("cards", "c8"))
    c.tags = "電子帳單,自扣成功"
    c.plan = "簡單選"
    db.savecard(c)
    assert quote(db, "Uber Eats 1000", area="國內", t=T)["normal"][0]["net"] == 30


def test_travel_base(db):
    card = Card(**db.get("cards", "c7"))

    def travel(amount, area="國內", at=T):
        rows = quote(db, "momo", amount, area=area, t=at)["normal"]
        return next((r for r in rows if r["group"] == "travel"), None)

    row = travel(1299)
    assert row["gross"] == 12 and row["items"] == ["travel-epoint-2026"]
    assert "無上限" in " ".join(row["reasons"])
    assert "暫按玉山 e point" in " ".join(row["reasons"])
    assert travel(1000000)["gross"] == 10000
    assert travel(1000, "海外")["net"] == -5
    card.tags = "自扣成功"
    db.savecard(card)
    assert travel(1000)["gross"] == 10
    settings = db.settings()
    settings.points["玉山點"] = 0.8
    db.put("settings", settings)
    assert travel(1000)["gross"] == 8

    card.tags = "玉山簽約單位且具補助資格"
    db.savecard(card)
    assert travel(1299)["gross"] == 12
    assert travel(1000)["items"] == ["rule10"]
    card.tags += ",自扣成功"
    db.savecard(card)
    assert travel(1000)["gross"] == 11.6
    assert set(travel(1000)["items"]) == {"rule10", "rule11"}

    jan = T.replace(year=2027, month=1, day=1)
    for o in db.offers():
        if o.group == "travel":
            o.verified = jan.isoformat()
            db.put("offers", o)
    assert travel(1000, at=jan)["gross"] == 11.6
    card.tags = ""
    db.savecard(card)
    assert travel(1000, at=jan) is None


def test_travel_upgrade(tmp_path):
    db = Store(tmp_path / "upgrade.sqlite")
    db.put("meta", {"id": "init"})
    tag = "玉山簽約單位且具補助資格"
    db.savecard(Card(name="玉山公務國旅", group="travel", tags=tag))
    old = rule(
        "travel",
        id="rule10",
        title="一般消費",
        tags=tag,
        floor=True,
        stack="國旅",
        source=BANKS[IDS.index("travel")],
    )
    db.put("offers", old)
    edited = rule(
        "travel", id="rule11", title="個人修正", locked=["title"], state="停用"
    )
    db.put("offers", edited)
    seed(db)
    assert db.get("offers", "rule10")["end"] == "2028-12-31"
    assert db.get("offers", "rule11") == edited.model_dump()
    assert db.get("offers", "travel-epoint-2026")["cap"] == 0
    assert db.cards()[0].tags == tag
    versions = db.rows("versions")
    seed(db)
    assert db.rows("versions") == versions

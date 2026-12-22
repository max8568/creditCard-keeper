"""Look up card products locally and import unverified offers for review."""

import asyncio
import hashlib
import re
import unicodedata
from datetime import date, datetime, timedelta
from threading import Lock
from urllib.parse import unquote

import httpx
from bs4 import BeautifulSoup

from .catalog import BANKS, MERCHANTS
from .model import Offer, Source, clean, now, stamp
from .sources import fetch

INDEX = "https://cardli.app/cards/"
LOL = "https://www.ctbcbank.com/twrbo/zh_tw/cc_index/cc_product/cc_introduction_index/B_LOL.html"
OFFICIAL = {
    "ctbc_lol": LOL,
    "ctbc_uniopen聯名卡(世界卡)": BANKS[3],
    "ctbc_uniopen聯名卡(鈦金卡)": BANKS[3],
    "esun_unicard": BANKS[7],
    "dbs_live_fresh": BANKS[4],
    "fubon_momo": BANKS[8],
    "ubot_jihe": BANKS[2],
    "cathay_cube卡(jcb)": BANKS[5],
    "sinopac_dawho現金回饋信用卡": BANKS[0],
    "taishin_richart_visa": BANKS[1],
    "taishin_richart_原gogo": BANKS[1],
    "taishin_richart_原flygo": BANKS[1],
}
ALIASES = {
    "中國信託": "中信",
    "台北富邦": "富邦",
    "國泰世華": "國泰",
    "台灣企銀": "台企銀",
    "滙豐": "匯豐",
    "英雄聯盟": "lol",
    "灰狗": "flygo",
    "黑狗": "gogo",
    "大戶": "dawho",
}
index_lock = Lock()
active = set()
tasks = set()


def key(s):
    s = re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s).casefold()).replace(
        "臺", "台"
    )
    for old, new in ALIASES.items():
        s = s.replace(old, new)
    return re.sub(r"(?:聯名信用卡|信用卡|聯名卡|卡)$", "", s.replace("銀行", ""))


def directory(db):
    with index_lock:
        cached = db.get("meta", "card-directory")
        if cached and now() - datetime.fromisoformat(cached["at"]) < timedelta(days=1):
            return cached["entries"]
        try:
            doc = BeautifulSoup(fetch(INDEX).decode(), "html.parser")
            entries = {}
            for a in doc.select("a[data-card-item][href]"):
                m = re.fullmatch(r"/cards/([^/?#]+)\.html", a["href"])
                if not m or not a.h2 or not a.p:
                    continue
                slug = unquote(m[1])
                if not re.fullmatch(r"[\w()（）.+& -]+", slug):
                    continue
                entries[slug] = {
                    "slug": slug,
                    "name": a.h2.get_text(strip=True),
                    "bank": a.p.get_text(strip=True),
                }
            if not entries:
                raise ValueError("卡庫清單格式變更")
        except (httpx.HTTPError, OSError, ValueError):
            if cached:
                return cached["entries"]
            raise
        rows = list(entries.values())
        db.put("meta", {"id": "card-directory", "entries": rows, "at": stamp()})
        return rows


def match(name, entries):
    q = key(name)
    banks = {key(e["bank"]) for e in entries}
    bank = max((b for b in banks if b and q.startswith(b)), key=len, default="")
    term = q[len(bank) :]
    if len(term) < 2:
        return [], False
    exact, partial = [], []
    for e in entries:
        b = key(e["bank"])
        if bank and b != bank:
            continue
        name = key(e["name"]).removeprefix(b)
        if term == name:
            exact.append(e)
        elif term in name:
            partial.append(e)
    return (exact or partial), len(exact) == 1


def parse_product(html, entry):
    doc = BeautifulSoup(html, "html.parser")
    heading = doc.select_one("main h1")
    if not heading or key(heading.get_text(strip=True).removesuffix("回饋整理")) != key(
        entry["name"]
    ):
        raise ValueError("無法核對卡名")
    bank = heading.parent.find("p")
    if not bank or key(bank.get_text(strip=True)) != key(entry["bank"]):
        raise ValueError("無法核對發卡行")
    title = doc.find("h2", string=re.compile(r"^\s*回饋方案\s*$"))
    section = title.find_next_sibling() if title else None
    if not section:
        raise ValueError("找不到回饋方案")
    text = doc.main.get_text(" ", strip=True)
    results = []
    for article in section.select("article"):
        spans = article.select("span")
        if len(spans) < 2:
            continue
        label = spans[0].get_text(strip=True)
        m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[%％]", spans[1].get_text(strip=True))
        note = clean(article.p.get_text(" ", strip=True)) if article.p else ""
        # Point and multiplier terms can be monitored without inventing a percentage.
        observe = (
            not m and "積分" in note and spans[1].get_text(strip=True) == "詳見來源"
        )
        if not observe and (not m or not 0 < float(m[1]) <= 100):
            continue
        rate = None if observe else float(m[1])
        until = re.search(
            re.escape(label) + r"\s*[（(]至\s*(\d{4}-\d\d-\d\d)[）)]", text
        )
        end = until[1] if until else ""
        if end and date.fromisoformat(end) < now().date():
            continue
        title = re.sub(r"\s*\d+(?:\.\d+)?[%％]$", "", label).strip() or label
        results.append(
            {"title": title[:150], "rate": rate, "end": end, "note": note[:500]}
        )
    if not results:
        raise ValueError("沒有可辨識的有效回饋，請核對來源")
    return results


def draft(card, src, entry, item):
    label = item["title"]
    text = label + " " + item["note"]
    physical = "實體" in label
    area = "不限"
    if "國內外" not in label:
        if "海外" in label or "國外" in label:
            area = "海外"
        elif "國內" in label:
            area = "國內"
    generic = bool(re.fullmatch(r"(?:國內外|國內|海外|國外)?一般消費", label))
    merchant = next(
        (
            m
            for m in sorted(MERCHANTS, key=len, reverse=True)
            if m.casefold() in label.casefold()
        ),
        None,
    )
    if not merchant:
        merchant = "*" if generic else label
    method = "實體刷卡" if physical else "直接刷卡"
    # A percentage alone does not tell us whether the reward is cash or points.
    units = [
        u
        for u in (
            "現金",
            "玉山點",
            "台新點",
            "mo幣",
            "OPENPOINT",
            "小樹點",
            "LINE POINTS",
        )
        if key(u) in key(text)
    ]
    note = "比較網站摘要，請核對官方期間、適用通路、門檻及上限。" + item["note"]
    official = OFFICIAL.get(entry["slug"].lower())
    if official:
        note += "\n銀行頁面 " + official
    identifier = hashlib.sha256(
        f"{card['group']}|{entry['slug']}|{label}|{item['rate']}|{item['end']}".encode()
    ).hexdigest()[:24]
    return Offer(
        id="auto-" + identifier,
        title=label,
        group=card["group"],
        source=src.url,
        merchant=merchant,
        method=method,
        area=area,
        rate=item["rate"],
        unit=units[0] if len(units) == 1 else "待核對",
        reg="登錄" in text and "免登錄" not in text,
        start="",
        end=item["end"],
        origin="Cardli",
        note=note,
    )


def same_offer(old, new):
    if old.id == new.id:
        return True
    if old.group != new.group or old.rate != new.rate:
        return False
    # Confirming an import fills in the end date and swaps in the bank's URL.
    if new.end and old.end != new.end:
        return False
    if not (
        old.id.startswith("auto-") or old.source == new.source or new.source in old.note
    ):
        return False
    return key(new.title) in key(old.title) and old.area == new.area


def add_source(db, name, url, kind):
    for row in db.rows("sources"):
        if row["url"] == url:
            return Source(**row)
    s = Source(name=name, url=url, kind=kind)
    db.put("sources", s)
    return s


def report(db, job, state, message):
    job.update(state=state, message=message, at=stamp())
    db.put("discovery", job)
    db.log("新卡優惠", job["name"] + " · " + message)
    return job


def linked(db, src):
    return [
        j
        for j in db.rows("discovery")
        if j.get("source") == src.id
        and j.get("url") == src.url
        and db.get("cards", j["id"])
    ]


def sync(db, src, jobs):
    """Never promote comparison data or replace a human edit."""
    notices = []
    try:
        html = fetch(src.url).decode()
        for job in jobs:
            items = parse_product(html, job["entry"])
            digest = hashlib.sha256(repr(items).encode()).hexdigest()
            with db.lock:
                card = db.get("cards", job["id"])
                current = db.get("discovery", job["id"])
                if (
                    not card
                    or card["name"] != job["name"]
                    or not current
                    or current.get("source") != src.id
                ):
                    continue
                saved = db.get("sources", src.id)
                if not saved or not saved["enabled"] or saved["url"] != src.url:
                    report(db, job, "paused", "來源已停用或變更，請核對後重新搜尋")
                    continue
                existing = [o for o in db.offers() if o.group == card["group"]]
                count = 0
                observed = 0
                for item in items:
                    if item["rate"] is None:
                        observed += 1
                        continue
                    o = draft(card, src, job["entry"], item)
                    if any(same_offer(old, o) for old in existing):
                        continue
                    db.put("offers", o, "新卡自動搜尋，等待官方核對")
                    existing.append(o)
                    count += 1
                name = job["entry"]["name"]
                if count:
                    notices.append(f"{name} 新增 {count} 筆待確認優惠")
                elif saved["digest"] and saved["digest"] != digest:
                    notices.append(name + " 比較網站條件異動，請核對")
                message = (
                    f"找到 {len(items)} 筆，新增 {count} 筆待確認"
                    if count
                    else f"已比對 {len(items)} 筆，無重複新增"
                )
                if observed:
                    message = (
                        "" if observed == len(items) else message + "。"
                    ) + f"{observed} 筆積分條款僅追蹤異動"
                report(
                    db,
                    job,
                    "done",
                    message,
                )
                db.put(
                    "drafts",
                    {
                        "id": src.id,
                        "body": "\n".join(
                            i["title"]
                            + (f" {i['rate']:g}%" if i["rate"] is not None else "")
                            + " "
                            + i["note"]
                            for i in items
                        ),
                        "hash": digest,
                    },
                )
                src.digest = digest
                src.error = ""
                src.checked = stamp()
                db.put(
                    "sources",
                    {**saved, "digest": digest, "error": "", "checked": src.checked},
                )
        return notices
    except (httpx.HTTPError, OSError, ValueError) as exc:
        src.error = str(exc)[:90] if type(exc) == ValueError else type(exc).__name__
        with db.lock:
            saved = db.get("sources", src.id)
            if saved and saved["url"] == src.url:
                db.put("sources", {**saved, "error": src.error})
            for job in jobs:
                current = db.get("discovery", job["id"]) or {}
                if db.get("cards", job["id"]) and current.get("source") == src.id:
                    report(db, job, "failed", "取得優惠失敗 · " + src.error)
        raise


def lookup(db, job):
    entry = job.get("entry")
    if not entry:
        choices, unique = match(job["name"], directory(db))
        if not unique:
            job["choices"] = [
                {**e, "token": hashlib.sha256(e["slug"].encode()).hexdigest()[:16]}
                for e in choices[:20]
            ]
            if choices:
                return report(
                    db, job, "choose", f"有 {len(choices)} 個相近版本，請選擇卡別"
                )
            return report(db, job, "missing", "查無卡片，請補上銀行和正式卡名")
        entry = choices[0]
    with db.lock:
        card = db.get("cards", job["id"])
        if not card or card["name"] != job["name"]:
            return None
        label = entry["bank"] + " " + entry["name"]
        src = add_source(
            db, label + " · Cardli", INDEX + entry["slug"] + ".html", "比較"
        )
        official = OFFICIAL.get(entry["slug"].lower())
        if official:
            add_source(db, label, official, "銀行")
        job.update(
            entry=entry, source=src.id, url=src.url, official=official, choices=[]
        )
        db.put("discovery", job)
        if not src.enabled:
            return report(db, job, "paused", "來源已停用")
    sync(db, src, [job])
    return db.get("discovery", job["id"])


def enqueue(db, card, choice=None, notify=None):
    """Record the job before returning. Both front ends share this path."""
    i = card["id"]
    if i in active:
        return
    old = db.get("discovery", i) or {}
    job = {"id": i, "name": card["name"], "choices": []}
    if choice is not None:
        selected = next(
            (e for e in old.get("choices", []) if e.get("token") == choice), None
        )
        if old.get("name") != card["name"] or not selected:
            raise ValueError("卡別選項已失效，請重新搜尋")
        job["entry"] = selected
    elif old.get("entry") and old["name"] == card["name"]:
        job["entry"] = old["entry"]
    active.add(i)
    report(db, job, "running", "搜尋優惠中")

    async def run():
        try:
            result = await asyncio.to_thread(lookup, db, job)
        except Exception as exc:  # noqa: BLE001 - isolate failures of background jobs
            result = db.get("discovery", i)
            if result and result["state"] == "running":
                result = report(db, job, "failed", "搜尋失敗 · " + type(exc).__name__)
        finally:
            active.discard(i)
        latest = db.get("cards", i)
        if latest and latest["name"] != card["name"]:
            enqueue(db, latest, notify=notify)
        elif notify and result and latest:
            try:
                await notify(result)
            except Exception as exc:  # noqa: BLE001 - keep background notifications private
                db.log("Telegram", "搜尋結果通知失敗 · " + type(exc).__name__)

    task = asyncio.create_task(run())
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return task


def resume(db, daily=False):
    scheduled = []
    for card in db.rows("cards"):
        if card["group"] != card["id"]:
            continue
        job = db.get("discovery", card["id"])
        if (
            not job
            or job["name"] != card["name"]
            or job["state"] == "running"
            or (
                daily
                and not job.get("source")
                and job["state"] in {"missing", "failed"}
            )
        ):
            task = enqueue(db, card)
            if task:
                scheduled.append((card["id"], task))
    return scheduled

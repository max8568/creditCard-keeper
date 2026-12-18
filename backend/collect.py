import asyncio
import time
from datetime import timedelta

import httpx

from . import discovery
from .engine import quote, status
from .extract import parse
from .model import Offer, Source, now, stamp, store
from .sources import forex, signature, webpage


def read_source(s):
    if s.url.startswith(discovery.INDEX):
        jobs = discovery.linked(store, s)
        if jobs:
            return discovery.sync(store, s, jobs)
        return []
    start = time.monotonic()
    notices = []
    try:
        body = webpage(s.url, s.dynamic)
        h = signature(body)
        changed = s.digest and s.digest != h
        affected = [o for o in store.offers() if o.source == s.url and not o.personal]
        if not store.get("evidence", h):
            store.put(
                "evidence", {"id": h, "source": s.url, "body": body, "at": stamp()}
            )
        if (
            changed
            or not s.digest
            or (store.settings().ai and not store.get("parsed", h))
        ):
            store.put("drafts", {"id": s.id, "body": body, "hash": h})
            if changed:
                for o in affected:
                    if store.get("offers", o.id) != o.model_dump():
                        continue
                    if o.state == "已確認":
                        o.state = "待確認"
                        store.put("offers", o, "原始條款異動，重新核對")
                notices.append(s.name + " 條款有變更，請核對")
            if store.settings().ai:
                found = parse(body, s.url, False)
                for o in found:
                    old = next(
                        (
                            a
                            for a in affected
                            if a.title == o.title and a.group == o.group
                        ),
                        None,
                    )
                    if old:
                        if (
                            old.state == "停用"
                            or store.get("offers", old.id) != old.model_dump()
                        ):
                            continue
                        o.id = old.id
                        for k in old.locked:
                            if k in Offer.model_fields:
                                setattr(o, k, getattr(old, k))
                        o.locked = old.locked
                        if old.locked:
                            o.state = "待確認"
                    store.put("offers", o, "來源解析")
                    notices.append(o.title + " · " + o.state)
                store.put("parsed", {"id": h})
        if not changed and s.digest:
            for o in affected:
                if o.state == "已確認" and store.get("offers", o.id) == o.model_dump():
                    o.verified = stamp()
                    store.put("offers", o)
        s.digest = h
        s.checked = stamp()
        s.error = ""
        return notices
    except Exception as e:
        s.error = (
            ("HTTP " + str(e.response.status_code))
            if isinstance(e, httpx.HTTPStatusError)
            else str(e)[:90]
            if type(e) == ValueError
            else type(e).__name__
        )
        raise
    finally:
        latest = store.get("sources", s.id)
        if latest and latest["url"] == s.url:
            s.enabled = latest["enabled"]
            store.put("sources", s)
        store.log(
            "抓取",
            s.name + " · " + (s.error or ("已更新" if notices else "核對完成")),
            (time.monotonic() - start) * 1000,
        )


def switches():
    results = {}
    for sub in store.rows("subs"):
        c = store.get("cards", sub["card"])
        if not c:
            continue
        q = quote(store, sub["name"])
        for z in [q, q["alt"]]:
            if not z:
                continue
            for r in z["zones"]:
                if any(
                    x.name == r["card"] and x.group == c["group"] for x in store.cards()
                ):
                    continue
                results.setdefault(sub["name"], []).append(
                    f"{z['area']} {r['lo']}–{r['hi']} 元 · {r['card']}"
                )
    return results


running = False


async def refresh(source="", send=None, retries=3):
    global running
    if running:
        return ["更新中"]
    running = True
    notes = []
    try:
        todo = [
            Source(**s)
            for s in store.rows("sources")
            if (s["id"] == source if source else s["enabled"])
        ]
        if not source:
            for card_id, task in discovery.resume(store, daily=True):
                await task
                result = store.get("discovery", card_id)
                if result and result["state"] in {"done", "choose"}:
                    notes.append(result["name"] + " · " + result["message"])
        needfx = not source
        for attempt in range(retries + 1):
            if attempt:
                await asyncio.sleep(600)
            failed = []
            if needfx:
                try:
                    await asyncio.to_thread(forex)
                    needfx = False
                except (ValueError, OSError, KeyError, TypeError, httpx.HTTPError):
                    store.log("匯率", "更新失敗")
            for s in todo:
                try:
                    notes.extend(await asyncio.to_thread(read_source, s))
                except Exception:  # noqa: BLE001 - read_source logged the failure; isolate each source
                    failed.append(s)
            todo = failed
            if not todo and not needfx:
                break
        notes.extend(x.name + " 更新失敗 · " + x.error for x in todo)
        if needfx:
            notes.append("匯率更新失敗")
        if not source:
            t = now()
            for o in store.offers():
                if status(o, t) == "已確認" and o.end in [
                    (t.date() + timedelta(days=i)).isoformat() for i in (1, 7)
                ]:
                    notes.append(o.end + " 到期 · " + o.title)
            before = store.get("meta", "advice") or {}
            advice = switches()
            if advice != before.get("data"):
                notes.extend(
                    k + " 可比較換卡 · " + "、".join(v) for k, v in advice.items()
                )
                store.put("meta", {"id": "advice", "data": advice})
        if notes and send and store.settings().notify:
            unique = list(dict.fromkeys(notes))
            last = store.get("meta", "sent") or {}
            if last.get("day") != now().date().isoformat():
                last = {"id": "sent", "day": now().date().isoformat(), "notes": []}
            fresh = [n for n in unique if n not in last["notes"]]
            if fresh:
                await send("信用卡更新\n" + "\n".join(fresh))
                last["notes"].extend(fresh)
                store.put("meta", last)
        store.log("排程", f"完成 · {len(notes)} 則提醒")
        return notes
    finally:
        running = False

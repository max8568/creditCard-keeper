import asyncio
import re

import httpx
from telegram import InlineKeyboardButton as Button
from telegram import InlineKeyboardMarkup as Keyboard
from telegram.ext import Application, CallbackQueryHandler, MessageHandler, filters

from . import collect, discovery
from .catalog import MERCHANTS
from .engine import identify, quote, rate_label, status
from .extract import parse
from .model import Card, clean, now, stamp, store, uid
from .sources import attachment, product, webpage

app = None
owner = 0


def authorized(update):
    return (
        owner > 0
        and update.effective_chat
        and update.effective_chat.type == "private"
        and update.effective_chat.id == owner
        and update.effective_user.id == owner
    )


async def send(body):
    if app and app.running:
        for i in range(0, len(body), 3980):
            await app.bot.send_message(
                owner, body[i : i + 3980], disable_web_page_preview=True
            )


def format_result(q, details=False):
    lines = []
    for r in [q, q["alt"]]:
        if not r:
            continue
        lines.append(
            f"{r['merchant']} · {r['area']}"
            + (f" NT$ {r['amount']:,.2f}" if r["amount"] else " · 金額區間估算")
        )
        if not r["amount"]:
            for key, title in [("zones", "一般"), ("regZones", "需登錄")]:
                lines.append(title + " · 新台幣")
                for a in r[key]:
                    lines.append(f"{a['lo']:,}–{a['hi']:,}　{a['card']}")
                    lines.append("推薦原因")
                    lines.extend("• " + reason for reason in a["reasons"])
                if not r[key]:
                    lines.append("無符合優惠")
            lines.append("回覆金額可看前三名")
        else:
            for key, title in [
                ("normal", "一般"),
                ("registered", "需登錄"),
                ("switch", "切換方案後"),
                ("extra", "其他方式"),
            ]:
                rows = r[key]
                if not rows and key in ("extra", "switch"):
                    continue
                lines.append("\n" + title)
                if not rows:
                    lines.append("沒有符合的優惠")
                for i, a in enumerate(rows if details else rows[:3], 1):
                    lines.append(
                        f"{i}. {a['card']} · {a['method']} {a['plan']}"
                        + (" 需登錄" if a["reg"] else "")
                        + f"\n淨回饋 {a['net']:g} 元 ({a['rate']:g}%) · 實付 {a['pay']:g}"
                    )
                    lines.append("推薦原因")
                    lines.extend("• " + reason for reason in a["reasons"])
                    if details:
                        lines.append(
                            f"回饋 {a['gross']} − 海外費 {a['fee']} − 額外成本 {a['cost']}"
                        )
                    for item in a["items"]:
                        o = store.get("offers", item)
                        cap = f"上限 {o['cap']:g} {o['unit']} · " if o["cap"] else ""
                        lines.append(cap + "有效至 " + o["end"])
                        if details:
                            lines.extend([o["title"], o["note"], o["source"]])
            if r["year"]:
                lines.append("未來 12 個月 · 只計已知月份")
                lines.extend(
                    f"{y['card']}　{y['months']} 個月 {y['net']:g} 元"
                    for y in r["year"][:3]
                )
    if q["bound"]:
        lines.append(
            "已綁定 " + (store.get("cards", q["bound"]) or {}).get("name", "已解除")
        )
    lines.append("\n以一般消費、當期額度尚未使用估算。剩餘額度未知。")
    lines.extend(dict.fromkeys(q["warnings"] + ((q["alt"] or {}).get("warnings", []))))
    if q["currency"] != "TWD":
        lines.append("參考匯率來源 https://www.exchangerate-api.com")
    return "\n".join(lines)


def findcard(name):
    key = name.lower().replace(" ", "").replace("@", "")
    key = {"灰狗": "flygo", "大戶": "dawho", "黑狗": "gogo", "國泰cube": "cube"}.get(
        key, key
    )
    matches = [
        c
        for c in store.cards()
        if key and key in c.name.lower().replace(" ", "").replace("@", "")
    ]
    if key in ("台新", "richart"):
        return next((x for x in matches or store.cards() if x.group == "richart"), None)
    return matches[0] if len(matches) == 1 else None


async def handler(update, ctx):
    if not authorized(update):
        return
    cb = update.callback_query
    if cb:
        await cb.answer()
    msg = update.effective_message

    async def reply(body, buttons=()):
        keyboard = (
            Keyboard([[Button(n, callback_data=k) for n, k in row] for row in buttons])
            if buttons
            else None
        )
        for i in range(0, len(body), 3900):
            await msg.reply_text(
                body[i : i + 3900],
                reply_markup=keyboard if i + 3900 >= len(body) else None,
                disable_web_page_preview=True,
            )

    data = ctx.user_data
    raw = (cb.data if cb else msg.text or msg.caption or "").strip()
    if not cb and clean(raw) != raw and not raw.startswith(("https://", "新增優惠")):
        return await reply("請移除私人資訊後再輸入")
    cards = store.cards()
    if raw in ("/start", "/help", "選單"):
        return await reply(
            "輸入商家、網址或金額，例如 momo 12000、Claude USD 20。\n首次使用請確認卡片資格，可跳過。輸入「新增 卡名」、「修改 卡名」、「刪除 卡名」、「Netflix 綁定 國泰CUBE」或「新增優惠 條款」。",
            [
                [("我的信用卡", "cards"), ("最新優惠", "offers")],
                [("到期提醒", "expiry"), ("更新優惠", "refresh")],
                [("訂閱服務", "subs")],
            ],
        )
    if raw in ("我的信用卡", "cards", "/cards"):
        return await reply(
            "我的信用卡 · 點選修改資格或方案",
            [[(c.name + "　" + (c.plan or "設定"), "edit:" + c.id)] for c in cards]
            + [[("跳過", "/help")]],
        )
    if raw in ("訂閱服務", "subs"):
        return await reply(
            "\n".join(
                s["name"]
                + " · "
                + (store.get("cards", s["card"]) or {}).get("name", "未綁定")
                for s in store.rows("subs")
            )
        )

    async def found(job):
        choices = [
            [(f"{e['bank']} {e['name']}", f"product:{job['id']}:{e['token']}")]
            for e in job.get("choices", [])
        ]
        offers = [
            o
            for o in store.offers()
            if o.group == (store.get("cards", job["id"]) or {}).get("group")
            and status(o, now()) == "待確認"
        ]
        lines = [job["name"] + " · " + job["message"]]
        if job.get("entry"):
            lines.append(job["entry"]["bank"] + " " + job["entry"]["name"])
        if offers:
            lines.append("待確認，尚未列入排名")
            lines.extend(f"• {o.title} {rate_label(o)}" for o in offers[:6])
        if job.get("url"):
            lines.append(job["url"])
        if job.get("official"):
            lines.append("銀行條款 " + job["official"])
        await reply("\n".join(lines), choices)

    if raw.startswith("新增 ") and not raw.startswith("新增優惠"):
        c = store.savecard(Card(name=raw[3:]))
        discovery.enqueue(store, c, notify=found)
        return await reply(
            "已新增 " + c["name"] + "，正在搜尋優惠。", [[("設定", "edit:" + c["id"])]]
        )
    if cb and raw.startswith(("discover:", "product:")):
        _, i, *choice = raw.split(":")
        card = store.get("cards", i)
        if not card:
            return await reply("卡片不存在")
        discovery.enqueue(store, card, choice[0] if choice else None, found)
        return await reply("正在搜尋優惠")
    if cb and raw.startswith("tag:"):
        _, i, n = raw.split(":")
        c = next((a for a in cards if a.id == i), None)
        if not c:
            return await reply("卡片不存在")
        tags = {
            k
            for o in store.offers()
            if o.group == c.group
            for k in o.tags.split(",")
            if k
        }
        if n not in tags:
            return await reply("資格清單已更新")
        values = {x for x in c.tags.split(",") if x}
        if n in values:
            values.remove(n)
        else:
            values.add(n)
        c.tags = ",".join(sorted(values))
        store.savecard(c)
        raw = "edit:" + c.id
        cards = store.cards()
    if raw.startswith(("修改 ", "edit:")):
        c = (
            findcard(raw[3:])
            if raw.startswith("修改")
            else next((a for a in cards if a.id == raw[5:]), None)
        )
        if not c:
            return await reply("請指定唯一卡名")
        tags = {
            k
            for o in store.offers()
            if o.group == c.group
            for k in o.tags.split(",")
            if k
        }
        return await reply(
            c.name
            + " · "
            + (c.plan or "未設方案")
            + "\n已設定 "
            + (c.tags or "無")
            + "\n可用資格 "
            + ("、".join(sorted(tags)) or "無")
            + "\n輸入「"
            + c.name
            + " 資格 電子帳單,自扣成功」或「"
            + c.name
            + " 目前是 方案名」\n更名請輸入「"
            + c.name
            + " 改名 新卡名」",
            [
                [
                    (
                        "✓ " + a if a in c.tags.split(",") else "＋ " + a,
                        "tag:" + c.id + ":" + a,
                    )
                ]
                for a in sorted(tags)
                if len(("tag:" + c.id + ":" + a).encode()) <= 64
            ]
            + [
                [("搜尋優惠", "discover:" + c.id)],
                [("刪除卡片", "del:" + c.id), ("返回", "cards")],
            ],
        )
    if raw.startswith(("刪除 ", "del:")):
        c = (
            findcard(raw[3:])
            if raw.startswith("刪除")
            else next((a for a in cards if a.id == raw[4:]), None)
        )
        if not c:
            return await reply("請指定唯一卡名")
        data["delete"] = c.id
        return await reply(
            "確認刪除 " + c.name + " 並解除綁定？",
            [[("確認刪除", "yes:" + c.id), ("取消", "cancel")]],
        )
    if cb and raw == "cancel":
        data.clear()
        return await reply("已取消")
    if cb and raw.startswith("yes:") and data.pop("delete", "") == raw[4:]:
        store.remove(raw[4:])
        return await reply("已刪除")
    mat = re.fullmatch(r"(.+?)\s*(目前是|資格|改名|綁定)\s*(.+)", raw)
    if mat:
        subject, action, v = mat.groups()
        if action == "綁定":
            c = findcard(v)
            s = next(
                (
                    s
                    for s in store.rows("subs")
                    if s["name"].lower() == subject.strip().lower()
                ),
                None,
            )
            if not c or not s:
                return await reply("找不到卡片或訂閱項目")
            s["card"] = c.id
            store.put("subs", s)
            return await reply(s["name"] + " 已綁定 " + c.name)
        c = findcard(subject)
        if not c:
            return await reply("請指定唯一卡名")
        if action == "資格":
            c.tags = v
        elif action == "改名":
            c.name = v
        else:
            c.plan, c.changed = v, stamp()
        saved = store.savecard(c)
        if action == "改名" and c.id == c.group:
            discovery.enqueue(store, saved, notify=found)
        return await reply("已更新 " + c.name)
    if raw in ("即將到期", "expiry", "最近有什麼優惠", "offers"):
        return await reply(
            "\n".join(
                o.title + " · " + o.end + " · " + o.source
                for o in store.offers()
                if status(o, now()) == "已確認"
                and (
                    raw in ("offers", "最近有什麼優惠")
                    or (o.end <= (now() + collect.timedelta(days=7)).date().isoformat())
                )
            )
            or "目前無活動"
        )
    if raw in ("更新信用卡優惠", "refresh"):
        if not collect.running:
            ctx.application.create_task(collect.refresh(send=send))
        return await reply("正在背景更新")
    if cb and raw.startswith("save:"):
        o = data.pop(raw, None)
        if not o:
            return await reply("預覽已失效")
        store.put("offers", o, "Telegram 匯入")
        return await reply("已加入待確認區，請至後台補齊及核實")
    if cb and raw.startswith("parse:"):
        body = data.pop(raw, None)
        if not body:
            return await reply("預覽已失效")
        return await preview_private(body, reply, data)
    if not cb and (msg.photo or msg.document or raw.startswith("新增優惠")):
        body = raw[4:].strip()
        if msg.photo or msg.document:
            f = msg.document or msg.photo[-1]
            if f.file_size > 8000000:
                return await reply("限 8 MB 內圖片或 PDF")
            body = await asyncio.to_thread(
                attachment, bytes(await (await f.get_file()).download_as_bytearray())
            )
        url = body if body.startswith("https://") else ""
        if url:
            body = await asyncio.to_thread(webpage, url)
        body = clean(body)[:24000]
        if store.settings().ai and not url:
            key = "parse:" + uid()
            data[key] = body
            return await reply(
                "以下遮蔽文字將送交 AI，請先確認不含私人資訊。\n" + body,
                [[("確認解析", key), ("取消", "cancel")]],
            )
        return await preview_private(body, reply, data, url)
    if cb and raw.startswith("plan:"):
        item = data.pop(raw, None)
        if not item:
            return await reply("請重新查詢")
        c = Card(**store.get("cards", item["id"]))
        c.plan, c.changed = item["plan"], stamp()
        store.savecard(c)
        return await reply("已記錄完成切換")
    if cb and raw.startswith("area:") and data.get("quote"):
        q = data["quote"]
        picked = next(
            (x for x in (q, q.get("alt")) if x and x["area"] == raw[5:]), None
        )
        if picked:
            return await reply(format_result(dict(picked, alt=None), True))
    if cb and raw.startswith("pay:") and data.get("quote"):
        m = raw[4:]
        q = quote(store, m, amount=data["quote"]["amount"])
        return await reply(format_result(q, True))
    if cb and raw == "details" and data.get("quote"):
        return await reply(format_result(data["quote"], True))
    if cb:
        return await reply("按鈕已失效，請重新查詢")
    if re.fullmatch(r"\d+(\.\d+)?", raw) and "last" in data:
        raw = data["last"] + " " + raw
    kw = {}
    if raw.startswith("https://"):
        try:
            price, code = await asyncio.to_thread(product, raw.split()[0])
            if price and not identify(raw)[1]:
                kw = {"amount": price, "currency": code}
        except (ValueError, KeyError, OSError, httpx.HTTPError, TypeError):
            store.log("商品", "無法取得公開售價，改由使用者輸入")
    q = quote(store, raw, **kw)
    for k in list(data):
        if k.startswith("plan:"):
            data.pop(k)
    data["last"] = q["merchant"]
    data["quote"] = q
    buttons = [[("完整條款與明細", "details"), ("我的信用卡", "cards")]]
    if q["alt"]:
        buttons.append([("國內明細", "area:國內"), ("海外明細", "area:海外")])
    if q["merchant"] in (
        "YouTube Premium",
        "Netflix",
        "ChatGPT",
        "Claude",
        "Google One",
        "Apple Store",
    ):
        buttons.append(
            [
                ("由 App Store 扣款", "pay:App Store"),
                ("由 Google Play 扣款", "pay:Google Play"),
            ]
        )
    for a in q["switch"][:3]:
        key = "plan:" + uid()
        data[key] = a
        buttons.append([(a["card"] + " 已切換 " + a["plan"], key)])
    await reply(format_result(q), buttons)
    if q["merchant"] not in MERCHANTS:
        ctx.application.create_task(lookup(q["merchant"], reply))


async def lookup(m, reply):
    hits = []
    for s in store.rows("sources"):
        if not s["enabled"]:
            continue
        try:
            body = await asyncio.to_thread(webpage, s["url"])
            if m.casefold() in body.casefold():
                hits.append(s["name"] + " " + s["url"])
        except (OSError, ValueError, httpx.HTTPError, RuntimeError):
            store.log("查詢", s["name"] + " 取得失敗")
    await reply(
        "已查詢目前來源 · "
        + ("\n".join(hits[:6]) if hits else "未找到可確認的指定優惠")
    )


async def safe(update, ctx):
    try:
        await handler(update, ctx)
    except Exception as e:  # noqa: BLE001 - Telegram must not echo exception data or private input
        store.log("Telegram", type(e).__name__)
        if authorized(update):
            await update.effective_message.reply_text(
                str(e)
                if type(e) == ValueError
                else "操作失敗，請核對輸入或查看本機紀錄"
            )


async def start(token, user):
    global app, owner
    owner = int(user)
    app = Application.builder().token(token).build()
    app.add_handler(CallbackQueryHandler(safe))
    app.add_handler(MessageHandler(filters.ALL, safe))
    await app.initialize()
    await app.start()
    await app.updater.start_polling(bootstrap_retries=0)


async def stop():
    if app:
        if app.updater.running:
            await app.updater.stop()
        if app.running:
            await app.stop()
        await app.shutdown()


async def preview_private(body, reply, data, url=""):
    for o in await asyncio.to_thread(parse, body, url):
        k = "save:" + o.id
        data[k] = o
        await reply(
            f"預覽 · {o.title}\n{rate_label(o)} · 滿 {o.minimum} · 上限 {o.cap}\n{o.note}",
            [[("加入待確認", k), ("取消", "cancel")]],
        )

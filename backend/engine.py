"""Pure quote calculations shared by Telegram and the web interface."""

import math
import re
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from itertools import combinations, pairwise
from urllib.parse import urlsplit

from dateutil.relativedelta import relativedelta

from .catalog import MERCHANTS, TRAVEL_CASH_TAG, TRAVEL_POINTS_ID
from .model import now

# 卡片資格寫「方案名已登錄」（例如 樂饗購已登錄），該方案的需登錄優惠就當作已經登錄。
REGISTERED = "已登錄"


def joined(o, card):
    return bool(o.plan) and (o.plan + REGISTERED).casefold() in parts(card.tags)


def parts(s):
    return {p.strip().casefold() for p in re.split("[,，、]", s) if p.strip()}


def identify(raw):
    url = re.search(r"https?://[^\s]+", raw)
    host = (urlsplit(url[0]).hostname or "") if url else ""
    value = raw.replace(url[0], "") if url else raw
    code = re.search(
        r"(?i)\b(USD|JPY|EUR|HKD|TWD|CNY|KRW|GBP|AUD|SGD|CAD)(?=\b|\d)|美金|美元|日幣|日圓",
        value,
    )
    curr = (
        {"美金": "USD", "美元": "USD", "日幣": "JPY", "日圓": "JPY"}.get(
            code[0], code[0].upper()
        )
        if code
        else "TWD"
    )
    if code:
        value = value.replace(code[0], "")
    value = value.replace("NT$", "").replace("$", "").replace(",", "")
    value = re.sub(r"每月訂閱|每月|官網刷卡|直接刷卡|訂閱|一次付清", "", value).strip()
    amount = re.search(r"\d+(?:\.\d+)?(?=\s*(?:元|塊|$))", value)
    if amount:
        value = value.replace(amount[0], "")
    key = value.lower().replace(" ", "")
    merchant = host or value.strip("元塊 ")
    for name, aliases in sorted(MERCHANTS.items(), key=lambda x: -len(x[0])):
        if (
            any(host == a or host.endswith("." + a) for a in aliases if "." in a)
            if host
            else any(a.lower().replace(" ", "") in key for a in [name] + aliases)
        ):
            merchant = name
            break
    if "appstore" in key or host == "apps.apple.com":
        merchant = "App Store"
    if "googleplay" in key or host == "play.google.com":
        merchant = "Google Play"
    return merchant, float(amount[0]) if amount else 0, curr


def status(o, t):
    if o.state == "停用":
        return o.state
    if o.end and o.end < t.date().isoformat():
        return "已到期"
    if o.state == "待確認":
        return o.state
    # A person's own check lasts longer because nothing re-reads an unreachable page.
    limit = timedelta(days=30) if o.manual else timedelta(hours=72)
    if not o.personal and t - datetime.fromisoformat(o.verified) > limit:
        return "待確認"
    if o.start > t.date().isoformat():
        return "尚未開始"
    return "已確認"


def eligible(o, m, area, currency):
    return (
        o.area in ("不限", area)
        and (
            not o.currency
            or (
                currency != o.currency[1:]
                if o.currency.startswith("!")
                else currency == o.currency
            )
        )
        and ("*" in parts(o.merchant) or m.casefold() in parts(o.merchant))
        and m.casefold() not in parts(o.exclude)
    )


def reward_units(o, x):
    v = Decimal(str(x)) * Decimal(str(o.rate)) / 100 + Decimal(str(o.fixed))
    if o.floor:
        v = Decimal(math.floor(v))
    elif o.rounded:
        v = v.quantize(Decimal(1), rounding=ROUND_HALF_UP)
    if o.cap:
        v = min(v, Decimal(str(o.cap)))
    return v


def reward(o, x, points):
    return float(reward_units(o, x) * Decimal(str(points[o.unit])))


def number(value):
    return f"{value:,.4f}".rstrip("0").rstrip(".")


def rate_label(o):
    if o.unit == "星展活利積分":
        return (
            "每 30 元累積 1 點"
            if math.isclose(o.rate, 100 / 30)
            else f"每 100 元累積 {number(o.rate)} 點"
        )
    return f"{number(o.rate)}%"


def reasons(row, rules, settings, area, fee_rate, kind, merchant, amount=None):
    """Explain only the winning payment method and the rules used in its score."""
    matched = [rules[key] for key in row["items"]]
    lines = []
    conditions = []
    if any("*" not in parts(o.merchant) for o in matched):
        conditions.append(f"{merchant} 列在指定通路內")
    elif all("*" in parts(o.merchant) for o in matched) and kind == "normal":
        conditions.append("按一般消費估算，未計入通路專屬加碼")
    if kind == "switch":
        conditions.append(f"須先切換至「{row['plan']}」")
    elif any(o.plan for o in matched):
        conditions.append(f"適用目前的「{row['plan']}」方案")
    if row.get("joined"):
        conditions.append(f"已登錄「{row['plan']}」")
    elif row["reg"]:
        conditions.append("須成功登錄")
    if row["method"] != "直接刷卡":
        conditions.append(row["method"])
    tags = dict.fromkeys(
        tag.strip()
        for o in matched
        for tag in re.split("[,，、]", o.tags)
        if tag.strip()
    )
    if tags:
        conditions.append("依已設定資格 " + "、".join(tags))
    if any(o.id == TRAVEL_POINTS_ID for o in matched):
        conditions.append("未勾選簽約單位及補助資格，暫按玉山 e point 估算")
    if conditions:
        lines.append("，".join(conditions))

    for i, o in enumerate(matched):
        unit = " 元" if o.unit == "現金" else " " + o.unit
        terms = []
        if o.rate:
            terms.append(rate_label(o))
        if o.fixed:
            terms.append(f"固定 {number(o.fixed)}{unit}")
        threshold = f"滿 {number(o.minimum)} 元，" if o.minimum else ""
        text = f"{o.title} · {threshold}" + " ＋ ".join(terms)
        if o.floor:
            text += "（無條件捨去）"
        elif o.rounded:
            text += (
                "（按帳單四捨五入，單筆估算）"
                if o.unit == "星展活利積分"
                else "（四捨五入）"
            )
        if amount is None:
            if o.cap:
                text += f"，上限 {number(o.cap)}{unit}"
            if settings.points[o.unit] != 1:
                text += f"，每單位折合 {number(settings.points[o.unit])} 元"
        else:
            units = reward_units(o, amount + row["cost"])
            if o.cap and units == Decimal(str(o.cap)):
                text += f"，已達上限 {number(o.cap)}{unit}"
            else:
                text += f"，預估 {number(units)}{unit}"
            if o.unit != "現金":
                text += f"（折合 {number(row['values'][i])} 元）"
        lines.append(text)
    if len(matched) > 1:
        lines.append(
            "以上優惠可併用"
            + (f"，合計 {number(row['gross'])} 元" if amount is not None else "")
        )
    if area == "海外":
        fee = f"海外手續費 {number(fee_rate)}%"
        if amount is not None:
            fee += f"，扣除 {number(row['fee'])} 元"
        lines.append(fee)
    if row["cost"]:
        delta = "多付" if row["cost"] > 0 else "少付"
        lines.append(f"此付款方式{delta} {number(abs(row['cost']))} 元，已計入淨回饋")
    return lines


def comparison(rows, index):
    row = rows[index]
    net = row["net"]
    if len(rows) == 1:
        return "此類別僅這張卡符合目前條件"
    equal = next((a for a in rows if a["net"] == net and a is not row), None)
    if equal:
        return f"與「{equal['card']}」的預估淨回饋相同"
    if index == 0:
        return f"預估淨回饋比「{rows[1]['card']}」多 {number(net - rows[1]['net'])} 元"
    return f"預估淨回饋比第一名少 {number(rows[0]['net'] - net)} 元"


def candidates(cards, offers, settings, m, area, currency, t, month=0):
    warnings = set()
    bundles = []
    at = (t + relativedelta(months=month)).date().isoformat()
    for card in cards:
        applicable = []
        card_tags = parts(card.tags)
        for o in offers:
            if o.group == "uni" and m == "蝦皮" and area == "海外" and o.plan:
                continue
            if o.group != card.group or not eligible(o, m, area, currency):
                continue
            if o.id == TRAVEL_POINTS_ID and TRAVEL_CASH_TAG in card_tags:
                continue
            s = status(o, t)
            if s == "待確認":
                warnings.add(card.name + " · " + o.title + " 待確認")
                continue
            if s not in ("已確認", "尚未開始") or not o.start <= at <= o.end:
                continue
            missing = parts(o.tags) - card_tags
            if missing:
                if o.group == "travel" and TRAVEL_CASH_TAG in missing:
                    warnings.add(
                        card.name
                        + " · 如任職玉山簽約單位且具補助資格，請勾選以計算現金回饋"
                    )
                    continue
                if o.group == "richart" and card.id == "c2":
                    continue
                warnings.add(card.name + " · 缺少資格 " + "、".join(sorted(missing)))
            if o.unit not in settings.points:
                warnings.add("請設定點值 · " + o.unit)
            if missing or o.unit not in settings.points:
                continue
            applicable.append(o)
        for method in sorted(
            {o.method for o in applicable}, key=lambda v: (v != "直接刷卡", v)
        ):
            opts = [o for o in applicable if o.method == method]
            for plan in sorted({card.plan} | {o.plan for o in opts if o.plan}):
                if (
                    plan != card.plan
                    and not month
                    and card.group == "richart"
                    and card.changed.startswith(t.date().isoformat())
                ):
                    warnings.add("台新今日已切換，不另列切換建議")
                    continue
                choices = [o for o in opts if not o.plan or o.plan == plan]
                for reg in [False, True]:
                    grouped = {}
                    for o in choices:
                        if o.reg and not reg:
                            continue
                        grouped.setdefault(o.stack or ("#" + o.id), []).append(o)
                    for group in grouped.values():
                        if reg and not any(o.reg for o in group):
                            continue
                        if plan != card.plan and not any(o.plan for o in group):
                            continue
                        kind = (
                            "extra"
                            if any(k in method for k in ("分期", "禮物卡"))
                            else "switch"
                            if plan != card.plan
                            else "registered"
                            if reg
                            else "normal"
                        )
                        bundles.append((card, method, plan, reg, kind, group))
    return bundles, sorted(warnings)


def rank(bundles, settings, x, area):
    out = {k: {} for k in ("normal", "registered", "switch", "extra")}
    for card, method, plan, reg, kind, group in bundles:
        valid = [o for o in group if x + o.cost >= o.minimum]
        if not valid or reg and not any(o.reg for o in valid):
            continue
        if kind == "switch" and not any(o.plan for o in valid):
            continue
        cost = sum(o.cost for o in valid)
        if x + cost < 0:
            continue
        fee = round((x + cost) * card.fee / 100, 2) if area == "海外" else 0
        values = [reward(o, x + cost, settings.points) for o in valid]
        net = round(sum(values) - fee - cost, 2)
        prev = out[kind].get(card.group)
        if prev and prev["net"] >= net:
            continue
        out[kind][card.group] = {
            "group": card.group,
            "card": card.name,
            "id": card.id,
            "method": method,
            # 只有用到限定方案的優惠才寫方案名，不限方案的優惠不顯示。
            "plan": plan if any(o.plan for o in valid) else "",
            "reg": reg,
            "joined": reg and all(joined(o, card) for o in valid if o.reg),
            "net": net,
            "gross": round(sum(values), 2),
            "fee": fee,
            "cost": cost,
            "pay": round(x - net, 2),
            "rate": round(net * 100 / x, 3),
            "items": [o.id for o in valid],
            "values": [round(v, 2) for v in values],
        }
    return {
        k: sorted(v.values(), key=lambda item: (-item["net"], item["card"]))
        for k, v in out.items()
    }


def chart(b, settings, area, limit, kind, merchant):
    # Split linear segments at minima and caps, then at pairwise intersections.
    cuts = {1, limit + 1}
    for *_, group in b:
        for o in group:
            cuts.add(math.ceil(o.minimum - o.cost))
            if o.cap and o.rate:
                cuts.add(math.ceil((o.cap - o.fixed) * 100 / o.rate - o.cost))
    cuts = sorted(x for x in cuts if 1 <= x <= limit + 1)

    def at(x):
        return {a["card"]: a["net"] for a in rank(b, settings, x, area)[kind]}

    points = set(cuts)
    for l, r in pairwise(cuts):
        if r <= l + 1:
            continue
        start, end = at(l), at(r - 1)
        for a, c in combinations(start.keys() & end.keys(), 2):
            v = start[a] - start[c]
            w = end[a] - end[c]
            if v * w <= 0 and v != w:
                p = l + v * (r - 1 - l) / (v - w)
                points.update([math.floor(p), math.floor(p) + 1])
    points = sorted(points)
    zones = []
    rules = {o.id: o for *_, group in b for o in group}
    fees = {card.id: card.fee for card, *_ in b}
    for l, r in pairwise(points):
        data = rank(b, settings, (l + r - 1) // 2, area)[kind]
        if not data:
            continue
        best = data[0]
        why = reasons(best, rules, settings, area, fees[best["id"]], kind, merchant)
        if (
            zones
            and zones[-1]["card"] == best["card"]
            and zones[-1]["reasons"] == why
            and zones[-1]["hi"] == l - 1
        ):
            zones[-1]["hi"] = r - 1
        else:
            zones.append({"lo": l, "hi": r - 1, "card": best["card"], "reasons": why})
    series = [
        dict(x=x, **at(x))
        for x in sorted(
            set(range(1, limit, max(limit // 50, 1)))
            | {limit}
            | {x for x in points if x <= limit}
        )
    ]
    return zones, series


def quote(
    db,
    q,
    amount=0,
    currency="",
    area="",
    graph=False,
    kind="normal",
    limit=100000,
    t=None,
    annual=True,
    method="",
):
    t = t or now()
    m, x, c = identify(q)
    if not m:
        raise ValueError("請輸入商家或網址")
    c = currency or c
    settings = db.settings()
    if c not in settings.rates:
        raise ValueError("缺少 " + c + " 參考匯率，請更新匯率或在設定填入")
    x = round((amount or x) * settings.rates[c], 2)
    if not math.isfinite(x) or x < 0 or x > 1e9:
        raise ValueError("金額超出範圍")
    if (
        not area
        and c == "TWD"
        and m not in ["蝦皮", "momo", "PChome", "博客來", "Apple Store"]
    ):
        alt = quote(db, q, amount, c, "海外", False, kind, limit, t, annual, method)
    else:
        alt = None
    area = area or ("海外" if c != "TWD" else "國內")
    cards = db.cards()
    offers = [o for o in db.offers() if not method or o.method == method]

    def make(i):
        return candidates(cards, offers, settings, m, area, c, t, i)

    b, warnings = make(0)
    if c != "TWD":
        warnings.append(
            f"{c} × {settings.rates[c]} · 參考匯率 {settings.fxdate}，依實際入帳為準"
        )
    for source in db.rows("sources"):
        if source["error"] and any(
            o.source == source["url"] for _, _, _, _, _, group in b for o in group
        ):
            warnings.append(source["name"] + " 更新異常，使用上次核實的條款")
    if area == "海外":
        warnings.append("海外費率依卡片設定估算，預設 1.5%，請核對發卡行費率")
    if m not in MERCHANTS:
        warnings.append("非預設通路，僅依已知規則估算，需確認是否屬一般消費")
    if m in ("ChatGPT", "Netflix", "Claude", "Google One", "YouTube Premium"):
        warnings.append(
            "以官網直接扣款估算。透過 App Store 或 Google Play 訂閱，請改查實際扣款通路及價格。"
        )
    sub = next(
        (s for s in db.rows("subs") if s["name"].casefold() == m.casefold()), None
    )
    result = {
        "merchant": m,
        "amount": x,
        "area": area,
        "currency": c,
        "warnings": warnings,
        "alt": alt,
        "bound": sub and sub["card"],
        "zones": [],
        "series": [],
        "year": [],
    }
    if x:
        ranked = rank(b, settings, x, area)
        # 已登錄的需登錄優惠不比一般優惠少時，同一張卡就不在一般優惠重複列出。
        done = {a["group"]: a["net"] for a in ranked["registered"] if a["joined"]}
        ranked["normal"] = [
            a for a in ranked["normal"] if a["net"] > done.get(a["group"], -math.inf)
        ]
        rules = {o.id: o for o in offers}
        fees = {card.id: card.fee for card in cards}
        for category, rows in ranked.items():
            for index, row in enumerate(rows):
                row["reasons"] = reasons(
                    row, rules, settings, area, fees[row["id"]], category, m, x
                )
                row["reasons"].append(comparison(rows, index))
        result.update(ranked)
    else:
        result.update(normal=[], registered=[], switch=[], extra=[])
    if graph or not x:
        result["zones"], result["series"] = chart(b, settings, area, limit, kind, m)
        result["regZones"] = chart(b, settings, area, limit, "registered", m)[0]
    if x and annual and sub:
        summary = {}
        for i in range(12):
            for row in rank(make(i)[0], settings, x, area)["normal"]:
                a = summary.setdefault(
                    row["group"], {"card": row["card"], "months": 0, "net": 0}
                )
                a["months"] += 1
                a["net"] = round(a["net"] + row["net"], 2)
        result["year"] = sorted(summary.values(), key=lambda a: -a["net"])
    return result

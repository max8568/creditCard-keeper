from .model import Card, Offer, Source, Subscription, stamp

BANKS = [
    "https://bank.sinopac.com/sinopacBT/webevents/Dawho/faq/card/",
    "https://www.taishinbank.com.tw/TSB/personal/credit/intro/overview/cg047/",
    "https://card.ubot.com.tw/eCard_source/html/CardDetail/cardDetail202.htm",
    "https://www.ctbcbank.com/twrbo/zh_tw/cc_index/cc_product/cc_introduction_index/C_uniopen.html",
    "https://www.dbs.com.tw/personal-zh/cards/dbs-funlife/index.html",
    "https://www.cathaybk.com.tw/cathaybk/promo/event/credit-card/product/CUBE_rights/index.html",
    "https://www.esunbank.com/zh-tw/personal/credit-card/intro/travel-card/traveler-card",
    "https://www.esunbank.com/zh-tw/personal/credit-card/intro/bank-card/unicard",
    "https://www.fubon.com/banking/personal/credit_card/all_card/momo/momo.htm",
]
MERCHANTS = {
    "ChatGPT": ["openai", "chatgpt.com"],
    "Claude": ["anthropic", "claude.ai"],
    "Netflix": ["netflix.com", "網飛"],
    "YouTube Premium": ["youtube", "youtube.com", "yt premium"],
    "Google One": ["one.google.com", "googleone"],
    "蝦皮": ["shopee.tw", "shopee"],
    "momo": ["momoshop.com.tw", "momo購物網"],
    "PChome": ["pchome.com.tw", "pchome24h"],
    "博客來": ["books.com.tw"],
    "Apple Store": ["apple.com", "蘋果官網"],
    "Uber Eats": ["ubereats", "ubereats.com", "優食"],
    "Uber": ["uber.com", "優步"],
}
NAMES = [
    "永豐 DAWHO",
    "台新 @GoGo",
    "台新 FlyGo",
    "聯邦吉鶴",
    "中信 uniopen",
    "星展饗樂",
    "國泰 CUBE",
    "玉山公務國旅",
    "玉山 Unicard",
    "富邦 momo",
]
GROUPS = [
    "dawho",
    "richart",
    "richart",
    "ubot",
    "open",
    "dbs",
    "cube",
    "travel",
    "uni",
    "momo",
]
IDS = list(dict.fromkeys(GROUPS))
RICH = (
    "https://mkpcard.taishinbank.com.tw/tscccms/promotion/detail/WM_20261111164150675"
)
EXTRA = [
    ("台新數趣刷", RICH, "銀行"),
    ("Money101", "https://www.money101.com.tw/信用卡/現金回饋", "比較"),
    (
        "momo 銀行優惠",
        "https://www.momoshop.com.tw/edm/edm.jsp?lpn=O0Y2mh4ttZH",
        "商家",
    ),
    ("PChome 銀行優惠", "https://24h.pchome.com.tw/edm/card/013.htm", "商家"),
    ("蝦皮", "https://help.shopee.tw/portal/4/article/79752", "商家"),
    ("博客來", "https://www.books.com.tw/web/bank_detail/esunbank", "商家"),
]


CUBE_LIST = "https://www.cathay-cube.com.tw/cathaybk/personal/product/credit-card/cards/cube-list"
CUBE_EATS = "https://www.cathay-cube.com.tw/cathaybk/personal/event/overview/credit-card/dining/202611/ubereats202611"


def seed_cube_dining(db):
    """Keep existing card selections and edited offers intact on upgrade."""
    if db.get("meta", "cube-dining-2026") or not any(
        c.group == "cube" for c in db.cards()
    ):
        return
    for key, name, url in [
        ("cube-channels", "國泰 CUBE 指定通路", CUBE_LIST),
        ("cube-eats", "國泰 CUBE Uber Eats 週年慶", CUBE_EATS),
    ]:
        if not db.get("sources", key) and not any(
            s["url"] == url for s in db.rows("sources")
        ):
            db.put(
                "sources", Source(id=key, name=name, url=url, kind="銀行", dynamic=True)
            )
    common = {
        "group": "cube",
        "plan": "樂饗購",
        "tags": "Level 2",
        "area": "國內",
        "unit": "小樹點",
        "rounded": True,
        "state": "已確認",
        "stack": "cube-dining-l2",
        "verified": "2026-12-18T14:39:00+08:00",
    }
    offers = [
        Offer(
            **common,
            id="cube-dining-l2",
            title="樂饗購指定通路（已含一般回饋）",
            rate=3,
            source=CUBE_LIST,
            end="2026-12-31",
            merchant="Uber Eats,foodpanda,國內餐飲,麥當勞,康是美,屈臣氏,新光三越,遠東SOGO百貨,遠東百貨,京站,美麗華,台茂購物中心,大江國際購物中心,中友百貨,南紡購物中心,漢神百貨,漢神巨蛋,華泰名品城",
            note="限國內指定消費，已含一般回饋 0.3%。百貨依簽單特店名稱認定，排除店中櫃、餐券、分期及第三方支付。每月指定消費累計限當日信用額度加 50 萬元，超額部分按一般消費計。",
        ),
        Offer(
            **common,
            id="cube-eats-202612",
            title="Uber Eats 週年慶 · 須先在 CUBE App 領券",
            merchant="Uber Eats",
            rate=4,
            reg=True,
            cap=100,
            source=CUBE_EATS,
            start="2026-11-16",
            end="2026-12-20",
            note="限領券當日（含）起至 2026/12/20 的 Uber Eats 消費，須於 2027/01/15 前入帳。活動期間正附卡共用 100 點加碼上限，試算假設額度未使用。排除第三方支付及分期。",
        ),
    ]
    for offer in offers:
        if not db.get("offers", offer.id):
            db.put("offers", offer, "國泰官網核對樂饗購 Level 2")
    db.put("meta", {"id": "cube-dining-2026", "at": stamp()})


TRAVEL_CASH_TAG = "玉山簽約單位且具補助資格"
TRAVEL_POINTS_ID = "travel-epoint-2026"
TRAVEL_VERIFIED = "2026-12-18T15:17:00+08:00"
TRAVEL_EXCLUSIONS = "排除特店分期及歐盟實體交易，其餘依玉山一般消費定義。"


def seed_travel(db, *, fresh=False):
    """Upgrade only unchanged built-in rules. Keep user edits and review states."""
    if db.get("meta", TRAVEL_POINTS_ID) or not any(
        c.group == "travel" for c in db.cards()
    ):
        return
    common = {
        "group": "travel",
        "source": BANKS[IDS.index("travel")],
        "state": "已確認",
        "end": "2026-12-31",
        "floor": True,
        "verified": TRAVEL_VERIFIED,
    }
    reason = "玉山官網核對國旅卡一般消費回饋及身分條件"
    for key, title, rate, unit, tags, new_title, note in [
        (
            "rule10",
            "一般消費",
            1,
            "現金",
            TRAVEL_CASH_TAG,
            "國內外一般消費現金回饋（無上限）",
            "限玉山簽約單位且具補助資格，消費本身不必請領補助。逐筆捨去小數，直接折抵當期帳單。",
        ),
        (
            "rule11",
            "玉山自扣加碼",
            0.2,
            "玉山點",
            TRAVEL_CASH_TAG + ",自扣成功",
            "玉山自扣加碼",
            "限符合現金回饋身分且玉山帳戶自動扣繳成功。按帳單累計後捨去小數，單筆試算為估計值。",
        ),
    ]:
        old = db.get("offers", key)
        original = Offer(
            **common, id=key, title=title, rate=rate, unit=unit, tags=tags, stack="國旅"
        )
        if old:
            original.verified = old["verified"]
            if Offer(**old) != original:
                continue
            original.verified = max(original.verified, TRAVEL_VERIFIED)
        elif not fresh:
            continue
        original.title = new_title
        original.end = "2028-12-31"
        original.note = note + TRAVEL_EXCLUSIONS
        db.put("offers", original, reason)
    if not db.get("offers", TRAVEL_POINTS_ID):
        db.put(
            "offers",
            Offer(
                **common,
                id=TRAVEL_POINTS_ID,
                title="國內外一般消費玉山 e point（無上限）",
                rate=1,
                unit="玉山點",
                note="適用非簽約單位、非現職或不具補助資格者。逐筆捨去小數，與現金回饋擇一。未勾選現金回饋資格時按點數估算。"
                + TRAVEL_EXCLUSIONS,
            ),
            reason,
        )
    db.put("meta", {"id": TRAVEL_POINTS_ID, "at": stamp()})


def seed(db):
    if db.get("meta", "init"):
        seed_cube_dining(db)
        seed_travel(db)
        return
    db.put("settings", db.settings())
    for i, (n, g) in enumerate(zip(NAMES, GROUPS)):
        db.put("cards", Card(id="c" + str(i), name=n, group=g))
    for i, n in enumerate(list(MERCHANTS)[:5]):
        db.put("subs", Subscription(id="s" + str(i), name=n))
    for i, u in enumerate(BANKS):
        db.put(
            "sources",
            Source(
                id=IDS[i],
                name=NAMES[GROUPS.index(IDS[i])],
                url=u,
                kind="銀行",
                dynamic=IDS[i] in ("cube", "richart"),
            ),
        )
    for i, (n, u, k) in enumerate(EXTRA):
        db.put(
            "sources", Source(id="x" + str(i), name=n, url=u, kind=k, dynamic=i == 3)
        )
    count = 0

    def add(g, title, rate, **kw):
        nonlocal count
        count += 1
        d = {
            "id": "rule" + str(count),
            "group": g,
            "title": title,
            "rate": rate,
            "source": BANKS[IDS.index(g)],
            "state": "已確認",
            "end": "2026-12-31",
            "verified": "2026-12-18T11:42:00+08:00",
        }
        d.update(kw)
        db.put("offers", Offer(**d), "官網初始核對")

    for region, r in [("國內", 1), ("海外", 2)]:
        add(
            "dawho",
            region + "一般消費",
            r,
            area=region,
            stack="DAWHO",
            note="以銀行一般消費定義及入帳為準",
        )
        add(
            "open",
            region + "一般消費",
            r,
            area=region,
            unit="OPENPOINT",
            tags="已連結會員",
            start="2026-09-01",
        )
    for name, r, cap in [("大戶", 2.5, 400), ("大戶Plus", 4, 1000)]:
        add(
            "dawho",
            name + "任務加碼",
            r,
            cap=cap,
            tags=name + ",自扣成功,電子帳單",
            stack="DAWHO",
            note="本人 DAWHO 扣繳、電子或行動帳單，每帳單週期上限",
        )
    add("ubot", "一般消費（非日幣）", 1, currency="!JPY", stack="吉鶴")
    add("ubot", "日幣一般消費", 2.5, currency="JPY", note="以日幣請款，不含交通卡儲值")
    add(
        "ubot",
        "週年國內滿額加碼",
        2,
        area="國內",
        reg=True,
        cap=600,
        minimum=20000,
        stack="吉鶴",
        start="2026-10-01",
        note="每月需登錄限兩萬名，國內累計兩萬元，此處僅計單筆達標",
    )
    seed_travel(db, fresh=True)
    count += 2  # Preserve rule10 and rule11 for the original travel offers.
    for rate, tags in [(0.3, "電子帳單"), (1, "電子帳單,自扣成功")]:
        add(
            "uni",
            "一般消費 " + tags,
            rate,
            unit="玉山點",
            tags=tags,
            rounded=True,
            start="2026-07-01",
            stack="玉山" + str(rate),
            note="電子帳單，加碼需本人玉山台幣帳戶扣繳成功",
        )
        add(
            "uni",
            "百大指定通路加碼",
            2,
            merchant="蝦皮,momo,Uber,Uber Eats",
            unit="玉山點",
            plan="簡單選",
            tags=tags,
            cap=1000,
            rounded=True,
            start="2026-07-01",
            stack="玉山" + str(rate),
            note="依月底最終方案，歸戶月上限，限直接交易，蝦皮排除跨境",
        )
    add(
        "momo",
        "momo 購物網",
        3,
        merchant="momo",
        unit="mo幣",
        cap=2000,
        start="2026-10-01",
        note="2026/10 至 2027/1 帳單每期上限 2,000，限適用商品，不含旅遊、分期及第三方支付",
    )
    add(
        "momo",
        "店外一般消費",
        1,
        exclude="momo,YouTube Premium,Google One,App Store,Google Play,Spotify,TikTok",
        rounded=True,
        start="2026-04-01",
        note="排除指定平台、分期、部分海外實體交易及保費等",
    )
    add(
        "dbs",
        "一般消費積分",
        100 / 30,
        unit="星展活利積分",
        rounded=True,
        note="以當期帳單每 30 元一點估算，請先設定點值",
    )
    add(
        "richart",
        "數趣刷指定通路",
        3.3,
        unit="台新點",
        plan="數趣刷",
        tags="台新自扣升級已生效",
        merchant="ChatGPT,Claude,Netflix,蝦皮,momo,PChome,博客來",
        source=RICH,
        start="2026-12-01",
        note="需符合最高回饋條件，限指定通路，同日多卡共用方案",
    )
    add(
        "cube",
        "CUBE 一般消費",
        0.3,
        unit="小樹點",
        note="不含保費、代繳等排除通路。請確認銀行一般消費定義",
    )
    add(
        "cube",
        "固定回饋",
        1.2,
        plan="固定回饋",
        unit="小樹點",
        note="切換後有鎖定期，請核對 App 顯示的可再切換日期。不含保費及特店分期。",
    )
    add(
        "richart",
        "一般消費",
        0.3,
        unit="台新點",
        note="限銀行認定一般消費，排除超商、繳稅費等",
    )
    add(
        "richart",
        "玩旅刷海外消費",
        3.3,
        unit="台新點",
        area="海外",
        tags="台新自扣升級已生效",
        plan="玩旅刷",
        note="限指定交易方式，身分升級須台新帳戶扣繳並已生效",
    )
    for g in ["uni", "travel"]:
        add(
            g,
            "蝦皮直營滿額現折",
            0,
            fixed=100,
            minimum=999,
            merchant="蝦皮",
            tags="蝦皮直營且確認有名額",
            source=EXTRA[4][1],
            start="2026-12-01",
            note="限蝦皮直營，折後不含運費滿 999 元，全額使用玉山信用卡，每戶限一次，全月限萬名，依結帳頁為準",
        )

    for rate, tags in [(0.3, "電子帳單"), (1, "電子帳單,自扣成功")]:
        for merchant in ["蝦皮", "momo", "Uber", "Uber Eats"]:
            add(
                "uni",
                "任意選 · " + merchant,
                2.5,
                merchant=merchant,
                unit="玉山點",
                tags=tags + ",已選" + merchant,
                cap=1000,
                plan="任意選",
                rounded=True,
                start="2026-07-01",
                stack="玉山" + str(rate),
                note="需為月底最終選定的八家之一，限直接交易，蝦皮不含跨境。月上限共用。",
            )
        add(
            "uni",
            "百大通路 · UP選",
            3.5,
            merchant="蝦皮,momo,Uber,Uber Eats",
            unit="玉山點",
            tags=tags + ",UP選資格已生效",
            cap=5000,
            plan="UP選",
            rounded=True,
            start="2026-07-01",
            stack="玉山" + str(rate),
            note="僅限已持有有效 UP選資格，未扣取得資格的成本，限直接交易，蝦皮不含跨境。",
        )
    for method in ["直接刷卡", "Apple Pay", "Google Pay", "Samsung Pay"]:
        add(
            "cube",
            "PChome 單筆滿額",
            0,
            merchant="PChome",
            method=method,
            fixed=150,
            minimum=5000,
            unit="小樹點",
            reg=True,
            source=EXTRA[3][1],
            start="2026-12-16",
            note="部分商品適用，實際授權滿 5,000 元，12/30 16:00 至 12/31 23:59 登錄，限 2,000 人，每人一次。未合併其他優惠。",
        )
    seed_cube_dining(db)
    db.put("meta", {"id": "init", "at": stamp()})

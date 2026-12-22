from __future__ import annotations

import json
import os
import re
import uuid
from datetime import date, datetime
from pathlib import Path
from threading import RLock
from typing import Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import create_engine

TZ = ZoneInfo("Asia/Taipei")
ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("KEEPER_HOME", ROOT / "data"))
DATA.mkdir(exist_ok=True, parents=True)


def now():
    return datetime.now(TZ).replace(microsecond=0)


def stamp():
    return now().isoformat()


def uid():
    return uuid.uuid4().hex[:12]


def clean(s):
    s = re.sub(
        r"(?<!\d)(?:\d[ -]?){12,19}(?!\d)|[A-Za-z]\d{9}|09\d{8}|\S+@\S+\.\w+|https?://\S+\?\S+",
        "[遮蔽]",
        s,
    )
    return re.sub(
        r"(?i)(密碼|安全碼|驗證碼|CVV|CVC|OTP|卡號|有效月年|姓名|地址|電話|token|password)[^\n，。]*",
        "[遮蔽]",
        s,
    )


class Model(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
        validate_assignment=True,
    )
    id: str = Field(default_factory=uid, pattern=r"^[\w-]{1,60}$")


class Card(Model):
    name: str = Field(min_length=1, max_length=55)
    group: str = ""
    plan: str = ""
    tags: str = ""
    changed: str = ""

    @model_validator(mode="after")
    def exclusive(self):
        tags = {s.strip() for s in re.split("[,，、]", self.tags)}
        if {"大戶", "大戶Plus"} <= tags:
            raise ValueError("大戶與大戶Plus請選擇其中一種")
        return self

    fee: float = Field(default=1.5, ge=0, le=100)


class Offer(Model):
    title: str = Field(min_length=1, max_length=160)
    group: str
    merchant: str = "*"
    exclude: str = ""
    area: Literal["不限", "國內", "海外"] = "不限"
    currency: str = ""
    method: str = "直接刷卡"
    plan: str = ""
    tags: str = ""
    rate: float = Field(default=0, ge=0, le=100)
    fixed: float = Field(default=0, ge=0)
    minimum: float = Field(default=0, ge=0)
    cap: float = Field(default=0, ge=0)
    cost: float = 0
    unit: str = "現金"
    rounded: bool = False
    floor: bool = False
    reg: bool = False
    stack: str = ""
    start: str = "2026-01-01"
    end: str
    source: str = ""
    note: str = ""
    state: Literal["已確認", "待確認", "停用"] = "待確認"
    locked: list[str] = []
    verified: str = Field(default_factory=stamp)
    manual: bool = False
    personal: bool = False
    origin: str = ""

    @model_validator(mode="after")
    def check(self):
        if datetime.fromisoformat(self.verified).tzinfo is None:
            raise ValueError("驗證時間需要時區")
        if self.floor and self.rounded:
            raise ValueError("兩種取整方式只能選一個")
        if self.state == "已確認" and not (self.start and self.end):
            missing = "和".join(
                label
                for value, label in [(self.start, "開始日期"), (self.end, "截止日期")]
                if not value
            )
            raise ValueError(f"請依官方條款填寫{missing}，或先儲存為「待確認」。")
        if self.state == "已確認" and (
            self.origin == "Cardli" or self.id.startswith("auto-")
        ):
            host = (urlsplit(self.source).hostname or "").rstrip(".")
            if not host or host == "cardli.app" or host.endswith(".cardli.app"):
                raise ValueError("請將比較網站連結換成已核對的官方條款網址")
            if not self.unit or self.unit == "待核對":
                raise ValueError("請核對回饋單位，填入現金或點數名稱")
        first = date.fromisoformat(self.start) if self.start else None
        last = date.fromisoformat(self.end) if self.end else None
        if first and last and first > last:
            raise ValueError("截止日期不能早於開始日期。")
        if self.source and not re.match(r"https://[^/\s]+", self.source):
            raise ValueError("僅接受 HTTPS")
        if self.state == "已確認" and not (
            self.source or (self.personal and self.note)
        ):
            raise ValueError("請附條款來源或個人優惠說明")
        if not self.group or not self.merchant:
            raise ValueError("請選擇信用卡及通路")
        if self.state == "已確認" and not (self.rate or self.fixed):
            raise ValueError("請設定回饋")
        return self


class Source(Model):
    name: str = Field(min_length=1)
    url: str = Field(pattern=r"^https://[^\s]+$")
    kind: Literal["銀行", "商家", "比較", "其他"] = "其他"
    enabled: bool = True
    dynamic: bool = False
    digest: str = ""
    checked: str = ""
    error: str = ""


class Settings(Model):
    id: Literal["main"] = "main"
    schedule: str = Field(default="00:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    notify: bool = True
    ai: bool = False
    cross: bool = True
    points: dict[str, float] = {
        "現金": 1,
        "玉山點": 1,
        "台新點": 1,
        "mo幣": 1,
        "OPENPOINT": 1,
        "小樹點": 1,
    }
    rates: dict[str, float] = {"TWD": 1}
    fxdate: str = ""

    @model_validator(mode="after")
    def numbers(self):
        if (
            self.points.get("現金") != 1
            or self.rates.get("TWD") != 1
            or any(v <= 0 for v in [*self.rates.values(), *self.points.values()])
        ):
            raise ValueError("匯率、點值須為正數，TWD 和現金為 1")
        return self


class Subscription(Model):
    name: str = Field(min_length=1)
    card: str = ""


class Store:
    def __init__(self, path):
        self.db = create_engine("sqlite:///" + str(path))
        self.lock = RLock()
        with self.db.begin() as db:
            db.exec_driver_sql(
                "CREATE TABLE IF NOT EXISTS items(kind TEXT,id TEXT,body TEXT,PRIMARY KEY(kind,id))"
            )

    def rows(self, k, n=-1):
        with self.lock, self.db.connect() as c:
            return [
                json.loads(x[0])
                for x in c.exec_driver_sql(
                    "SELECT body FROM items WHERE kind=? ORDER BY rowid DESC LIMIT ?",
                    (k, n),
                )
            ]

    def get(self, k, i):
        with self.lock, self.db.connect() as c:
            r = c.exec_driver_sql(
                "SELECT body FROM items WHERE kind=? AND id=?", (k, i)
            ).scalar()
            return json.loads(r) if r else None

    def put(self, k, obj, reason=""):
        d = obj if isinstance(obj, dict) else obj.model_dump()
        d.setdefault("id", uid())
        with self.lock, self.db.begin() as c:

            def write(key, row):
                c.exec_driver_sql(
                    "INSERT INTO items VALUES (?,?,?) ON CONFLICT(kind,id) DO UPDATE SET body=excluded.body",
                    (key, row["id"], json.dumps(row, ensure_ascii=False)),
                )

            if k == "offers" and reason:
                old = c.exec_driver_sql(
                    "SELECT body FROM items WHERE kind=? AND id=?", (k, d["id"])
                ).scalar()
                write(
                    "versions",
                    {
                        "id": uid(),
                        "at": stamp(),
                        "reason": reason,
                        "before": json.loads(old) if old else {},
                        "after": d,
                    },
                )
            write(k, d)
        return d

    def log(self, kind, msg, ms=0):
        self.put(
            "logs",
            {"at": stamp(), "kind": kind, "msg": clean(msg)[:400], "ms": round(ms)},
        )

    def settings(self):
        return Settings(**(self.get("settings", "main") or {}))

    def cards(self):
        return [Card(**d) for d in self.rows("cards") if not d.get("removed")]

    def offers(self):
        return [Offer(**d) for d in self.rows("offers")]

    def savecard(self, c):
        with self.lock:
            if not c.group:
                c.group = c.id
            existing = self.get("cards", c.id)
            if existing and existing["group"] != c.group:
                raise ValueError("不可變更共用權益群組")
            for other in self.cards():
                if other.id == c.id:
                    continue
                if other.name == c.name:
                    raise ValueError("已有同名卡")
                if other.group == c.group:
                    other.plan, other.tags, other.changed = c.plan, c.tags, c.changed
                    self.put("cards", other)
            return self.put("cards", c)

    def remove(self, i):
        with self.lock, self.db.begin() as c:
            c.exec_driver_sql("DELETE FROM items WHERE kind='cards' AND id=?", (i,))
            c.exec_driver_sql(
                "UPDATE items SET body=json_set(body,'$.card','') WHERE kind='subs' AND json_extract(body,'$.card')=?",
                (i,),
            )


store = Store(DATA / "keeper.sqlite")

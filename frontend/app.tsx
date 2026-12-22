import React, { useState as use, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  CreditCard,
  Tags,
  Calculator,
  Columns3,
  ChartSpline,
  Repeat,
  Inbox,
  History,
  Globe,
  Settings,
  Activity,
  RefreshCw,
  ArrowRight,
  ChevronRight,
  Plus,
  X,
  Check,
  Search,
  Menu,
  FileUp,
  SlidersHorizontal,
  ExternalLink,
  WalletCards,
  ArrowUpRight,
  Send,
  TriangleAlert,
} from "lucide-react";
import "./style.css";
import DbsReview, { dbsPoints } from "./DbsReview";
// 信用卡比較的三張表：種類、標題、沒有資料時的說明。
const kinds = [
  ["normal", "一般優惠", "這個金額沒有一般優惠。"],
  ["registered", "需登錄優惠", "這個金額沒有需登錄優惠。"],
  ["switch", "切換方案後", "這個金額切換方案也沒有回饋。"],
];
const pages = [
  "總覽",
  "刷卡推薦",
  "信用卡比較",
  "回饋分析",
  "我的信用卡",
  "優惠資料庫",
  "待確認優惠",
  "訂閱管理",
  "歷史異動",
  "資料來源",
  "執行紀錄",
  "系統設定",
];
const icons = [
  LayoutDashboard,
  Calculator,
  Columns3,
  ChartSpline,
  CreditCard,
  Tags,
  Inbox,
  Repeat,
  History,
  Globe,
  Activity,
  Settings,
];
const labels = ["一般優惠", "需登錄優惠", "切換方案後", "分期與禮物卡"];
const keys = ["normal", "registered", "switch", "extra"];
// 卡名下面寫的方案名；「固定回饋」不寫出來，推薦原因裡仍會寫要切換到哪個方案。
const planName = (a) => (a.plan === "固定回饋" ? "" : a.plan);
// 已登錄的需登錄優惠回饋比一般優惠多時，需登錄排在一般優惠前面。
const regFirst = (normal, registered) =>
  registered[0]?.joined && registered[0].net > (normal[0]?.net ?? -Infinity);
const order = (r) => {
  const all = keys.map((k, i): [string, number] => [k, i]);
  return regFirst(r.normal, r.registered)
    ? [all[1], all[0], ...all.slice(2)]
    : all;
};
const when = (s) => (s ? s.slice(0, 16).replace("T", " ") : "尚無紀錄");
const money = (n) =>
  Number(n).toLocaleString("zh-TW", { maximumFractionDigits: 2 });
const today = () => new Date(Date.now() + 28800000).toISOString().slice(0, 10);
const dot = (ok = true) => <i className={"dot " + (ok ? "ok" : "warn")} />;
const openLink = (u) =>
  u ? (
    <a href={u} target="_blank" rel="noreferrer">
      查看來源 <ArrowUpRight size={14} />
    </a>
  ) : (
    <small>個人條款</small>
  );
async function api(path, data?: any) {
  const r = await fetch("/api/" + path, {
    method: data ? "POST" : "GET",
    headers: {
      "X-Keeper": "local",
      ...(data instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
    },
    body: data instanceof FormData ? data : JSON.stringify(data),
  });
  if (!r.ok)
    throw Error((await r.json().catch(() => ({}))).detail || "連線失敗");
  return r.json();
}
function Table({
  cols,
  rows,
  hl = -1,
}: {
  cols: string[];
  rows: any[][];
  hl?: number;
}) {
  const [sort, set] = use([-1, 1]);
  const sorted = rows.slice();
  if (sort[0] >= 0)
    sorted.sort(
      (a, b) =>
        String(a[sort[0]]?.props?.["data-sort"] ?? a[sort[0]]).localeCompare(
          String(b[sort[0]]?.props?.["data-sort"] ?? b[sort[0]]),
          "zh-TW",
          { numeric: true },
        ) * sort[1],
    );
  return (
    <div className="table">
      <table>
        <thead>
          <tr>
            {cols.map((c, i) => (
              <th
                key={i}
                className={i === hl ? "hl" : undefined}
                onClick={() => set([i, sort[0] == i ? -sort[1] : 1])}
              >
                {c}
                {sort[0] == i ? (sort[1] > 0 ? " ↑" : " ↓") : ""}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row, i) => (
            <tr key={i}>
              {row.map((v, j) => (
                <td key={j} className={j === hl ? "hl" : undefined}>
                  {v}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p className="empty">目前沒有符合的資料</p>}
    </div>
  );
}
function App() {
  const [d, D] = use<any>(),
    [page, P] = use(
      Math.max(0, pages.indexOf(decodeURIComponent(location.hash.slice(1)))),
    ),
    [dialog, M] = use<any>(),
    [alert, A] = use(""),
    [busy, B] = use(false),
    [menu, U] = use(false),
    [filter, F] = use(""),
    [tag, T] = use(""),
    [cardId, Ci] = use(""),
    [result, R] = use<any>(),
    [analysis, Y] = use<any>(),
    [matrix, V] = use<any>(),
    [rank, Rk] = use<any>(),
    [focus, Fo] = use(""),
    [sel, S] = use(""),
    // 每頁各自的查詢欄位。總覽查完會跳到刷卡推薦，所以這兩頁共用一份。
    [forms, Hs] = use(() => {
      const f = {
        q: "",
        amount: "",
        currency: "",
        area: "",
        limit: 100000,
        kind: "normal",
        method: "",
      };
      return {
        1: { ...f, amount: "3000" },
        2: { ...f, amount: "3000" },
        3: { ...f, amount: "10000" },
      };
    });
  const fk = page === 2 || page === 3 ? page : 1;
  const form = forms[fk];
  const H = (v) =>
    Hs((all) => ({
      ...all,
      [fk]: typeof v === "function" ? v(all[fk]) : v,
    }));
  const timer = useRef<any>(null);
  const invalidDate = useRef<HTMLInputElement>(null);
  const toast = (m) => {
    A(m);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => A(""), 5600);
  };
  const nextTag = useRef("");
  const nextCard = useRef("");
  // 刷卡推薦頁：seq 讓連按 ↑↓ 時只顯示最後一次查詢；boot、step 在資料載入後才指派。
  const seq = useRef(0);
  const boot = useRef<any>(null);
  const analyze = useRef<any>(null);
  const step = useRef<any>(null);
  const applied = useRef("");
  const load = async () => D(await api("state"));
  const work = async (fn) => {
    B(true);
    try {
      await fn();
    } catch (e) {
      toast(e.message);
    } finally {
      B(false);
    }
  };
  useEffect(() => {
    work(load);
    const h = () => {
      P(Math.max(0, pages.indexOf(decodeURIComponent(location.hash.slice(1)))));
      F("");
      T(nextTag.current);
      nextTag.current = "";
      Ci(nextCard.current);
      nextCard.current = "";
      U(false);
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, []);
  useEffect(() => {
    if (d?.running || d?.searching) {
      let id = setInterval(load, 3000);
      return () => clearInterval(id);
    }
  }, [d?.running, d?.searching]);
  useEffect(() => {
    const f = (e) => {
      if (e.key == "Escape") M(null);
    };
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, []);
  useEffect(() => {
    if (page === 1 && d) boot.current?.();
  }, [page, !!d, !!rank, !!result]);
  useEffect(() => {
    if ((page === 2 || page === 3) && d) analyze.current?.();
  }, [page, !!d]);
  useEffect(() => {
    const f = (e) => {
      if (page !== 1 || dialog || !["ArrowDown", "ArrowUp"].includes(e.key))
        return;
      if (e.target.closest?.("input, select, textarea")) return;
      e.preventDefault();
      step.current?.(e.key === "ArrowDown" ? 1 : -1);
    };
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [page, dialog]);
  useEffect(() => {
    document.querySelector(".rows .on")?.scrollIntoView({ block: "nearest" });
  }, [sel]);
  const go = (i) => {
    location.hash = pages[i];
    U(false);
  };
  if (!d) return <p className="empty">{alert || "載入信用卡資料…"}</p>;
  const { cards, offers, sources, subs, settings, merchants } = d,
    active = offers.filter((o) => o.status == "已確認"),
    pending = offers.filter((o) => o.status == "待確認"),
    due = active.filter(
      (o) => Date.parse(o.end) - Date.parse(today()) <= 604800000,
    );
  const group = (g) =>
    cards
      .filter((c) => c.group === g)
      .map((c) => c.name)
      .join(" / ") || "未指定";
  const card = (id) => cards.find((c) => c.id == id)?.name || "尚未綁定";
  const dbsRule = offers.find(
    (o) =>
      o.id === "rule18" &&
      o.group === "dbs" &&
      !o.personal &&
      o.unit === "星展活利積分" &&
      o.source.split("?")[0] ===
        "https://www.dbs.com.tw/personal-zh/cards/dbs-funlife/index.html",
  );
  // 和後端整頁確認的範圍一致。待確認的優惠內容可能已變，仍要逐筆核對。
  const confirmable = (s) =>
    offers.filter(
      (o) =>
        o.source === s.url &&
        o.state === "已確認" &&
        !o.personal &&
        o.status !== "已到期",
    );
  // 讀不到官網、但該頁優惠都已手動確認時，回傳最早的確認時間。
  const checkedByHand = (s) => {
    const own = offers.filter(
      (o) =>
        o.source === s.url &&
        !o.personal &&
        !["已到期", "停用"].includes(o.status),
    );
    return (
      s.enabled &&
      s.error &&
      own.every((o) => o.manual && o.status !== "待確認") &&
      own.map((o) => o.verified).sort()[0]
    );
  };
  const reward = (o) =>
    (o.unit === "星展活利積分" ? dbsPoints(o.rate) : o.rate + "%") +
    (o.fixed ? " + " + o.fixed : "");
  const pill = (s) => (
    <span className="pill" data-sort={s}>
      {dot(["已確認", "已更新", "已手動確認"].includes(s))}
      {s}
    </span>
  );
  const edit = (kind, row, title = "") => M({ kind, row: { ...row }, title });
  const field = (k, v) => M((m) => ({ ...m, row: { ...m.row, [k]: v } }));
  const newOffer = () =>
    edit(
      "offers",
      {
        group: cards[0]?.group,
        title: "",
        merchant: "*",
        method: "直接刷卡",
        start: today(),
        end: today(),
        rate: 0,
        unit: "現金",
        state: "待確認",
        area: "不限",
        personal: true,
      },
      "新增優惠",
    );
  const save = (kind, row) =>
    work(async () => {
      const { status, ...data } = row;
      if (kind === "settings") {
        for (let k of ["points", "rates"])
          if (typeof data[k] == "string") data[k] = JSON.parse(data[k]);
      }
      if (
        kind == "cards" &&
        data.id &&
        cards.find((c) => c.id === data.id)?.plan != data.plan &&
        !confirm("已在銀行完成方案切換？")
      )
        return;
      await api(kind, data);
      M(null);
      await load();
      toast(
        kind === "cards" && !data.id
          ? "已新增卡片，正在搜尋優惠"
          : kind.endsWith("/confirm")
            ? "已確認整頁優惠，30 天內有效"
            : "已儲存",
      );
      R(null);
      V(null);
      Rk(null);
    });
  const refresh = (id = "") =>
    work(async () => {
      await api("refresh", { id });
      toast("正在更新，可至執行紀錄查看進度");
      await load();
    });
  const update = (k, v) => H((f) => ({ ...f, [k]: v }));
  const optionsKey = (f) => [f.amount, f.currency, f.area].join("|");
  const base = (f) => ({ ...f, amount: Number(f.amount) || 0, graph: false });
  // 左側清單：12 個通路在同一金額下的排名，已登錄的需登錄優惠比較多時排第一。
  const loadList = (f = form) =>
    Promise.all(
      ["normal", "registered"].map((kind) =>
        api("matrix", { ...base(f), q: "全部", kind }),
      ),
    ).then(([normal, registered]) => {
      applied.current = optionsKey(f);
      Rk(
        Object.fromEntries(
          Object.keys(normal).map((m) => [
            m,
            regFirst(normal[m], registered[m])
              ? [registered[m][0], ...normal[m]]
              : normal[m],
          ]),
        ),
      );
    });
  // 右側詳情。文字裡帶了金額（例如 momo 12000）時以文字為準，不用金額欄：
  // 台幣金額帶回金額欄；外幣金額把金額欄清空，之後重算才會繼續用文字裡的外幣金額。
  const ask = async (q, f = form) => {
    const n = ++seq.current;
    let r = /\d/.test(q)
      ? await api("quote", { ...base(f), q, amount: 0 })
      : null;
    const own = r?.amount > 0;
    if (!own) r = await api("quote", { ...base(f), q });
    if (n !== seq.current) return f;
    R(r);
    S(merchants.includes(r.merchant) ? r.merchant : "");
    if (own) {
      const g = { ...f, amount: r.currency === "TWD" ? String(r.amount) : "" };
      H(g);
      return g;
    }
    return f;
  };
  const pick = (m) =>
    work(async () => {
      const f = { ...form, q: m };
      H(f);
      await ask(m, f);
    });
  const apply = (over = {}) =>
    work(async () => {
      const f = { ...form, ...over };
      H(f);
      const q = sel || f.q.trim();
      await Promise.all([loadList(f), q ? ask(q, f) : null]);
    });
  const lookup = () =>
    work(async () => {
      const q = form.q.trim();
      if (!q) throw Error("請輸入商家、訂閱項目或商品網址");
      const f = await ask(q);
      if (f !== form || !rank) await loadList(f);
    });
  boot.current = () =>
    work(async () => {
      const m = sel || merchants[0];
      if (!result) H((f) => ({ ...f, q: m }));
      await Promise.all([
        rank ? null : loadList(),
        result ? null : ask(m, { ...form, q: m }),
      ]);
    });
  // 信用卡比較、回饋分析：一進頁面就自動計算；回饋分析沒有通路就分析第一個。
  analyze.current = () => {
    if (page === 2) return search();
    const f = { ...form, q: form.q.trim() || merchants[0] };
    H(f);
    search(f.q, f);
  };
  step.current = (s) =>
    pick(
      merchants[
        (merchants.indexOf(sel) + s + merchants.length) % merchants.length
      ],
    );
  const currencies = (
    <>
      <option value="">自動</option>
      {Array.from(
        new Set(["TWD", "USD", "JPY", "EUR", ...Object.keys(settings.rates)]),
      ).map((s: string) => (
        <option key={s}>{s}</option>
      ))}
    </>
  );
  const search = (term = form.q, f = form) =>
    work(async () => {
      const p = {
        ...f,
        q: term.trim() || (page == 2 ? "全部" : ""),
        amount: Number(f.amount),
        graph: page === 3,
      };
      if (!p.q) throw Error("請輸入商家、訂閱項目或商品網址");
      if (page === 2) {
        const lists = await Promise.all(
          kinds.map(([kind]) => api("matrix", { ...p, kind })),
        );
        V(Object.fromEntries(kinds.map(([kind], i) => [kind, lists[i]])));
      } else if (page === 0) {
        await ask(p.q);
        go(1);
      } else Y(await api("quote", p));
    });
  const query = (
    <section className="query">
      <form
        className="search"
        onSubmit={(e) => {
          e.preventDefault();
          search();
        }}
      >
        {page !== 2 && (
          <label className="grow">
            消費通路
            <div className="searchbox">
              <Search size={17} />
              <input
                aria-label="消費通路"
                placeholder="輸入商家、訂閱名稱或商品網址"
                value={form.q}
                onChange={(e) => update("q", e.target.value)}
              />
            </div>
          </label>
        )}
        <label>
          消費金額
          <input
            className="amt"
            min="0"
            step="any"
            type="number"
            placeholder={page == 2 ? "1,000" : "選填"}
            value={form.amount}
            onChange={(e) => update("amount", e.target.value)}
          />
        </label>
        <label>
          幣別
          <select
            value={form.currency}
            onChange={(e) => update("currency", e.target.value)}
          >
            {currencies}
          </select>
        </label>
        {page !== 0 && (
          <label>
            交易地
            <select
              value={form.area}
              onChange={(e) => update("area", e.target.value)}
            >
              <option value="">{page == 2 ? "預設國內" : "自動"}</option>
              <option>國內</option>
              <option>海外</option>
            </select>
          </label>
        )}
        <button className="primary" disabled={busy}>
          {page == 2 ? "比較" : page == 3 ? "分析" : "查詢推薦"}{" "}
          <ArrowRight size={16} />
        </button>
      </form>
      {page == 0 ? (
        <div className="short">
          <small>常用通路</small>
          {["ChatGPT", "Netflix", "蝦皮", "momo", "Uber Eats"].map((n) => (
            <button
              key={n}
              onClick={() => {
                update("q", n);
                search(n);
              }}
            >
              {n}
            </button>
          ))}
        </div>
      ) : null}
    </section>
  );
  const reasons = (row) => (
    <span className="reasons">
      {row.reasons.map((reason, i) => (
        <span key={i}>{reason}</span>
      ))}
    </span>
  );
  const zones = (rows) => (
    <Table
      cols={["消費區間（NT$）", "推薦信用卡", "推薦原因"]}
      rows={rows.map((z) => [
        money(z.lo) + " – " + money(z.hi),
        z.card,
        reasons(z),
      ])}
    />
  );
  function results(r) {
    return (
      <div key={r.area}>
        <h2>
          {r.merchant}　{r.area}{" "}
          {r.amount > 0 ? "· NT$ " + money(r.amount) : "· 金額區間估算"}
        </h2>
        {r.bound && <p>目前綁定 {card(r.bound)}</p>}
        {r.currency !== "TWD" && (
          <p>
            換算基準　1 {r.currency} ≈ NT$ {settings.rates[r.currency]} ·{" "}
            {settings.fxdate}　
            <a
              href="https://www.exchangerate-api.com"
              target="_blank"
              rel="noreferrer"
            >
              Rates by ExchangeRate-API
            </a>
          </p>
        )}
        {r.warnings.some((w) => w.includes("異常")) && (
          <p>{r.warnings.filter((w) => w.includes("異常")).join("、")}</p>
        )}
        {page == 3 && r.series.length > 0 && (
          <section>
            <h3>一般優惠 · 各消費區間的推薦信用卡（NT$）</h3>
            {zones(r.zones)}
            <h3>需登錄優惠 · 各消費區間的推薦信用卡（NT$）</h3>
            {zones(r.regZones || [])}
          </section>
        )}
        {!r.amount && page != 3 && (
          <>
            <h3>一般優惠</h3>
            {zones(r.zones)}
            <h3>需登錄</h3>
            {zones(r.regZones)}
          </>
        )}
        {r.amount > 0 &&
          order(r).map(([k, i]) =>
            i < 2 || r[k].length ? (
              <div key={k}>
                <h3>
                  {labels[i]} {i < 2 && "· 前三名"}
                </h3>
                {r[k].slice(0, 3).map((a, n) => (
                  <details key={a.id}>
                    <summary>
                      <span className="ordinal">{n + 1}</span>
                      <b>{a.card}</b>
                      <span>
                        {a.method} {planName(a)}{" "}
                        {a.reg && (a.joined ? "已登錄" : "需登錄")}
                      </span>
                      <strong>
                        {a.rate}%　NT$ {money(a.net)}
                      </strong>
                      <span className="why">
                        <span>推薦原因</span>
                        {reasons(a)}
                      </span>
                    </summary>
                    <div className="body">
                      預估回饋 {a.gross} − 海外手續費 {a.fee} − 額外成本{" "}
                      {a.cost} ＝ 淨回饋 {a.net} 元，實付 {a.pay} 元
                      {a.items.map((id, j) => {
                        let o = offers.find((x) => x.id === id);
                        return (
                          o && (
                            <p key={id}>
                              <b>{o.title}</b>　{a.values[j]} 元等值 · {o.unit}{" "}
                              · {o.cap ? "上限 " + o.cap : "無指定上限"} · 至{" "}
                              {o.end}
                              <br />
                              {o.note}　{openLink(o.source)}
                            </p>
                          )
                        );
                      })}
                      {k == "switch" && (
                        <button
                          onClick={() =>
                            save("cards", {
                              ...cards.find((c) => c.id == a.id),
                              plan: a.plan,
                            })
                          }
                        >
                          我已切換方案
                        </button>
                      )}
                    </div>
                  </details>
                ))}
                {!r[k].length && <p className="empty">沒有符合條件的優惠</p>}
              </div>
            ) : null,
          )}
        {r.year.length > 0 && (
          <>
            <h3>未來 12 個月 · 同額扣款，只計已公布月份</h3>
            <Table
              cols={["信用卡", "已知月數", "預估淨回饋"]}
              rows={r.year.map((a) => [a.card, a.months, a.net])}
            />
          </>
        )}
        <p>
          以符合一般消費且當期額度未使用估算，剩餘額度未知。金額區間未計逐筆取整的細微差距。
        </p>
        <details>
          <summary>資格與試算限制 · {r.warnings.length}</summary>
          <div className="body">
            {r.warnings.map((w) => (
              <div key={w}>{w}</div>
            ))}
            <button onClick={() => go(4)}>設定資格</button>
          </div>
        </details>
      </div>
    );
  }
  // 刷卡推薦頁右側：排名列用長條表示淨回饋，點一列展開原因與計算。
  function detail(r) {
    const top = Math.max(
      1,
      ...keys.flatMap((k) => r[k].slice(0, 3).map((a) => a.net)),
    );
    const odd = r.warnings.filter((w) => w.includes("異常"));
    return (
      <div key={r.merchant + r.area + r.amount}>
        <div className="dh">
          <div>
            <h2>
              {r.merchant}　{r.area}
            </h2>
            <p>
              {r.amount > 0
                ? "NT$ " + money(r.amount)
                : "未填金額 · 依金額區間估算"}{" "}
              · 全部付款方式
              {r.bound && " · 目前綁定 " + card(r.bound)}
            </p>
          </div>
          <small className="desktop">
            <kbd>↑</kbd> <kbd>↓</kbd> 換通路
          </small>
        </div>
        {r.currency !== "TWD" && (
          <p>
            換算基準　1 {r.currency} ≈ NT$ {settings.rates[r.currency]} ·{" "}
            {settings.fxdate}
            <a
              href="https://www.exchangerate-api.com"
              target="_blank"
              rel="noreferrer"
            >
              Rates by ExchangeRate-API
            </a>
          </p>
        )}
        {odd.length > 0 && <p>{odd.join("、")}</p>}
        {!r.amount && (
          <>
            <h3>一般優惠</h3>
            {zones(r.zones)}
            <h3>需登錄</h3>
            {zones(r.regZones)}
          </>
        )}
        {r.amount > 0 &&
          order(r).map(([k, i], at) =>
            i === 0 || r[k].length ? (
              <div key={k}>
                <h3>
                  {labels[i]} {i < 2 && "· 前三名"}
                </h3>
                <div className="rk">
                  {r[k].slice(0, 3).map((a, n) => (
                    <details
                      key={a.id + a.plan}
                      className={n === 0 ? "first" : ""}
                      open={at === 0 && n === 0}
                    >
                      <summary>
                        <span className="ordinal">{n + 1}</span>
                        <span className="who">
                          <b>{a.card}</b>
                          <small>
                            {[
                              a.method,
                              planName(a),
                              a.reg && (a.joined ? "已登錄" : "需登錄"),
                            ]
                              .filter(Boolean)
                              .join(" · ")}
                          </small>
                        </span>
                        <span className="meter">
                          <i
                            style={{
                              width: Math.max(2, (a.net / top) * 100) + "%",
                            }}
                          />
                        </span>
                        <strong>
                          {money(a.net)}
                          <small>{a.rate}%</small>
                        </strong>
                      </summary>
                      <div className="body">
                        {reasons(a)}
                        <p>
                          預估回饋 {a.gross} − 海外手續費 {a.fee} − 額外成本{" "}
                          {a.cost} ＝ 淨回饋 {a.net} 元，實付 {a.pay} 元
                        </p>
                        {a.items.map((id, j) => {
                          let o = offers.find((x) => x.id === id);
                          return (
                            o && (
                              <p key={id}>
                                <b>{o.title}</b>　{a.values[j]} 元等值 ·{" "}
                                {o.unit} ·{" "}
                                {o.cap ? "上限 " + o.cap : "無指定上限"} · 至{" "}
                                {o.end}
                                <br />
                                {o.note}　{openLink(o.source)}
                              </p>
                            )
                          );
                        })}
                        {k == "switch" && (
                          <button
                            onClick={() =>
                              save("cards", {
                                ...cards.find((c) => c.id == a.id),
                                plan: a.plan,
                              })
                            }
                          >
                            我已切換方案
                          </button>
                        )}
                      </div>
                    </details>
                  ))}
                  {!r[k].length && <p className="empty">沒有符合條件的優惠</p>}
                </div>
              </div>
            ) : null,
          )}
        {r.year.length > 0 && (
          <>
            <h3>未來 12 個月 · 同額扣款，只計已公布月份</h3>
            <Table
              cols={["信用卡", "已知月數", "預估淨回饋"]}
              rows={r.year.map((a) => [a.card, a.months, a.net])}
            />
          </>
        )}
        <p>
          以符合一般消費且當期額度未使用估算，剩餘額度未知。金額區間未計逐筆取整的細微差距。
        </p>
        <details className="warnbox">
          <summary>
            <TriangleAlert size={15} />
            資格與試算限制 · {r.warnings.length}
          </summary>
          <div className="body">
            {r.warnings.map((w) => (
              <div key={w}>{w}</div>
            ))}
            <button onClick={() => go(4)}>設定資格</button>
          </div>
        </details>
      </div>
    );
  }
  // 刷卡推薦頁：左邊 12 個通路與各自的第一名，右邊是選取通路的完整排名。
  function recommend() {
    const amount = Number(form.amount);
    const tops = merchants.map((m) => rank?.[m]?.[0]);
    const max = Math.max(1, ...tops.map((a) => a?.net || 0));
    const choose = (k, name, options) => (
      <label>
        {name}
        <select
          value={form[k]}
          onChange={(e) => apply({ [k]: e.target.value })}
        >
          {options}
        </select>
      </label>
    );
    return (
      <div className="md">
        <section className="list">
          <div className="lh">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                lookup();
              }}
            >
              <div className="searchbox">
                <Search size={16} />
                <input
                  aria-label="消費通路"
                  placeholder="商家、訂閱或商品網址"
                  value={form.q}
                  onChange={(e) => update("q", e.target.value)}
                />
              </div>
              <button className="primary" disabled={busy} aria-label="查詢推薦">
                <ArrowRight size={16} />
              </button>
            </form>
            <div className="seg" role="group" aria-label="常用金額">
              {[1000, 3000, 12000, 30000].map((a) => (
                <button
                  key={a}
                  type="button"
                  aria-pressed={amount === a}
                  onClick={() => apply({ amount: String(a) })}
                >
                  {money(a)}
                </button>
              ))}
            </div>
            <div className="lopts">
              <label>
                金額
                <input
                  aria-label="消費金額"
                  type="number"
                  min="0"
                  step="any"
                  placeholder="選填"
                  value={form.amount}
                  onChange={(e) => update("amount", e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && apply()}
                  onBlur={() => applied.current !== optionsKey(form) && apply()}
                />
              </label>
              {choose("currency", "幣別", currencies)}
              {choose(
                "area",
                "交易地",
                <>
                  <option value="">自動</option>
                  <option>國內</option>
                  <option>海外</option>
                </>,
              )}
            </div>
            <small>
              {amount
                ? "依 NT$ " + money(amount) + " 的淨回饋"
                : "沒填金額，清單先用 NT$ 1,000 估算"}
            </small>
          </div>
          <div className="rows">
            {merchants.map((m, i) => {
              const a = tops[i];
              return (
                <button
                  key={m}
                  className={"it" + (m === sel ? " on" : "")}
                  aria-current={m === sel ? "true" : undefined}
                  onClick={() => pick(m)}
                >
                  <b>{m}</b>
                  <span className="v">{a ? money(a.net) : "—"}</span>
                  <small>
                    {a
                      ? a.card + " · " + a.rate + "%"
                      : rank
                        ? "沒有適用優惠"
                        : "載入中…"}
                  </small>
                  <span className="track">
                    <i
                      style={{
                        width: a ? Math.max(2, (a.net / max) * 100) + "%" : 0,
                      }}
                    />
                  </span>
                </button>
              );
            })}
          </div>
        </section>
        <section className="det">
          {result ? (
            <>
              {detail(result)}
              {result.alt && detail(result.alt)}
            </>
          ) : (
            <p className="empty">
              選左邊一個通路，或在上方輸入商家、訂閱或商品網址。
            </p>
          )}
        </section>
      </div>
    );
  }
  const matches = (r) =>
    JSON.stringify(r).toLowerCase().includes(filter.toLowerCase());
  const find = (
    <div className="searchbox">
      <Search size={16} />
      <input
        placeholder="搜尋…"
        aria-label="搜尋"
        value={filter}
        onChange={(e) => F(e.target.value)}
      />
    </div>
  );
  const title = (n, i) => (
    <div className="bar">
      <h3>{n}</h3>
      <button className="link" onClick={() => go(i)}>
        查看全部 <ChevronRight size={15} />
      </button>
    </div>
  );
  const shortcut = (n, value, i, Icon) => (
    <button
      className="stat"
      key={n}
      onClick={() => {
        nextTag.current =
          i == 5 ? (n === "有效優惠" ? "已確認" : "即將到期") : "";
        go(i);
      }}
    >
      <span>
        <Icon size={16} />
        {n}
      </span>
      <strong>{value}</strong>
    </button>
  );
  const row = (name, note, fn) => (
    <button key={name} className="row" onClick={fn}>
      <span>{name}</span>
      <small>{note}</small>
      <ChevronRight size={15} />
    </button>
  );
  const tile = (c) => (
    <span className="cardname" data-sort={c.name}>
      <i className={"mini " + c.group} />
      {c.name}
    </span>
  );
  const action = (label, fn) => (
    <button className="link" onClick={fn}>
      {label}
    </button>
  );
  const discover = (id, choice?: string) =>
    work(async () => {
      await api(
        "cards/" +
          id +
          "/discover" +
          (choice === undefined ? "" : "?choice=" + choice),
        {},
      );
      M(null);
      await load();
      toast("正在搜尋優惠");
    });
  function cardOffers(c) {
    const job = d.discovery?.[c.id];
    const list = offers.filter((o) => o.group === c.group);
    const travelBase = c.group === "travel" && travelReward(c);
    const count = list.filter((o) => o.status === "待確認").length;
    const running = job?.state === "running";
    return (
      <div className="discovery">
        {action(count ? count + " 筆待確認" : list.length + " 筆優惠", () => {
          nextCard.current = c.id;
          go(count ? 6 : 5);
        })}
        {job?.state === "choose"
          ? action("選擇卡別", () => edit("choices", job, "選擇正確的卡別"))
          : !running &&
            action(job ? "重新搜尋" : "搜尋優惠", () => discover(c.id))}
        {travelBase && <small className="sub">{travelBase}</small>}
        {job?.entry && (
          <small className="sub">
            <a href={job.url} target="_blank" rel="noreferrer">
              {job.entry.name} <ArrowUpRight size={12} />
            </a>
          </small>
        )}
        {job && <small className="sub">{job.message}</small>}
      </div>
    );
  }
  function travelReward(c) {
    const cash = (c.tags || "")
      .split(/[,，、]/)
      .some((tag) => tag.trim() === "玉山簽約單位且具補助資格");
    const rule = active.find(
      (o) =>
        o.group === "travel" &&
        o.id === (cash ? "rule10" : "travel-epoint-2026"),
    );
    if (!rule || rule.merchant !== "*" || rule.minimum || !rule.rate) return "";
    const cap = rule.cap ? `上限 ${rule.cap}` : "無上限";
    return `一般消費 ${rule.rate}% ${cap}（${cash ? rule.unit : "暫按" + rule.unit + "估算"}）`;
  }
  const pageBody = () => {
    switch (page) {
      case 0:
        return (
          <>
            <div className="stats">
              {shortcut("持有卡片", cards.length, 4, CreditCard)}
              {shortcut("有效優惠", active.length, 5, Tags)}
              {shortcut("待確認", pending.length, 6, Inbox)}
              {shortcut("7 天內到期", due.length, 5, History)}
            </div>
            <h2>快速試算</h2>
            {query}
            <div className="split">
              <section>
                {title("我的信用卡", 4)}
                {cards.slice(0, 6).map((c) => (
                  <button
                    className="row"
                    key={c.id}
                    onClick={() => edit("cards", c)}
                  >
                    {tile(c)}
                    <small>{c.plan || "檢視資格"}</small>
                    <ChevronRight size={15} />
                  </button>
                ))}
              </section>
              <div>
                <section>
                  {title("待處理事項", 6)}
                  {row("確認優惠條款", pending.length + " 筆", () => go(6))}
                  {row(
                    "來源更新異常",
                    sources.filter((s) => s.error).length + " 個",
                    () => go(9),
                  )}
                  {row("Telegram 通知", d.bot ? "已連線" : "設定連線", () =>
                    go(11),
                  )}
                </section>
                <section>
                  {title("近期異動", 8)}
                  {d.versions.slice(0, 3).map((v) => (
                    <div key={v.id} className="row">
                      <span>{v.after.title}</span>
                      <small>{v.reason}</small>
                    </div>
                  ))}
                </section>
              </div>
            </div>
          </>
        );
      case 1:
        return recommend();
      case 3:
        return (
          <>
            {query}
            <div className="chips" role="group" aria-label="通路">
              {merchants.map((m) => (
                <button
                  key={m}
                  aria-pressed={analysis?.merchant === m}
                  onClick={() => {
                    update("q", m);
                    search(m);
                  }}
                >
                  {m}
                </button>
              ))}
            </div>
            {analysis && (
              <>
                {results(analysis)}
                {analysis.alt && results(analysis.alt)}
              </>
            )}
          </>
        );
      case 2:
        return (
          <>
            {query}
            <div className="chips" role="group" aria-label="通路">
              {merchants.map((m) => (
                <button
                  key={m}
                  aria-pressed={focus === m}
                  onClick={() => {
                    Fo(focus === m ? "" : m);
                    if (!matrix) search();
                  }}
                >
                  {m}
                </button>
              ))}
            </div>
            {matrix ? (
              kinds.map(([k, label, empty]) => {
                const m = matrix[k];
                // 需登錄、切換方案只列有資料的卡，其餘整列都是「—」。
                const groups = cards.filter(
                  (c, i) =>
                    cards.findIndex((x) => x.group === c.group) == i &&
                    (k === "normal" ||
                      merchants.some((n) =>
                        m[n].some((a) => a.group == c.group),
                      )),
                );
                return (
                  <React.Fragment key={k}>
                    <h3>{label} · 各通路淨回饋率</h3>
                    {groups.length ? (
                      <Table
                        hl={merchants.indexOf(focus) + 1 || -1}
                        cols={["信用卡", ...merchants]}
                        rows={groups.map((c) => [
                          tile(c),
                          ...merchants.map((n) => {
                            const a = m[n].find((a) => a.group == c.group);
                            return a ? (
                              <span
                                data-sort={a.rate}
                                className={a.net === m[n][0].net ? "best" : ""}
                              >
                                {a.rate}%
                                {k === "switch" && planName(a) && (
                                  <small className="plan">{planName(a)}</small>
                                )}
                              </span>
                            ) : (
                              "—"
                            );
                          }),
                        ])}
                      />
                    ) : (
                      <p>{empty}</p>
                    )}
                  </React.Fragment>
                );
              })
            ) : (
              <p>正在比較十二個通路的淨回饋率…</p>
            )}
            {matrix &&
              focus &&
              kinds.map(([k, label, empty]) => (
                <React.Fragment key={k}>
                  <h3>
                    {focus} · NT$ {money(Number(form.amount) || 1000)} · {label}
                    排名
                  </h3>
                  {matrix[k][focus].length ? (
                    <Table
                      cols={[
                        "名次",
                        "信用卡",
                        "付款方式",
                        "回饋率",
                        "淨回饋（NT$）",
                        "推薦原因",
                      ]}
                      rows={matrix[k][focus].map((a, i) => [
                        i + 1,
                        a.card,
                        [a.method, planName(a)].filter(Boolean).join(" · "),
                        <span data-sort={a.rate}>{a.rate}%</span>,
                        <span data-sort={a.net}>{money(a.net)}</span>,
                        reasons(a),
                      ])}
                    />
                  ) : (
                    <p>
                      {focus}：{empty}
                    </p>
                  )}
                </React.Fragment>
              ))}
          </>
        );
      case 4:
        return (
          <>
            <div className="bar">
              {find}
              <button
                className="primary"
                onClick={() =>
                  edit("cards", { name: "", fee: 1.5 }, "新增卡片")
                }
              >
                <Plus />
                新增卡片
              </button>
            </div>
            <p>
              新增時請填寫銀行和卡名，系統會自動搜尋優惠。多種版本請選擇卡別，待確認的優惠不列入排名。
            </p>
            <Table
              cols={[
                "信用卡",
                "優惠搜尋",
                "權益方案",
                "個人資格",
                "海外費率",
                "操作",
              ]}
              rows={cards.filter(matches).map((c) => [
                tile(c),
                cardOffers(c),
                c.plan || "—",
                c.tags || "未設定",
                c.fee + "%",
                <div className="actions">
                  {action("編輯", () => edit("cards", c))}
                  {action("刪除", () =>
                    edit("drop/" + c.id, { confirm: c.name }, "確認刪除"),
                  )}
                </div>,
              ])}
            />
          </>
        );
      case 5:
      case 6:
        return (
          <>
            <div className="bar">
              {find}
              <select value={tag} onChange={(e) => T(e.target.value)}>
                <option value="">全部優惠</option>
                {[
                  "已確認",
                  "需登錄",
                  "即將到期",
                  "待確認",
                  "停用",
                  "已到期",
                ].map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
              <select
                aria-label="信用卡"
                value={cardId}
                onChange={(e) => Ci(e.target.value)}
              >
                <option value="">全部信用卡</option>
                {/* 照卡名的筆畫排序，同一家銀行的卡會排在一起。 */}
                {[...cards]
                  .sort((a, b) => a.name.localeCompare(b.name, "zh-TW"))
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
              </select>
              <button onClick={() => edit("import", { text: "" }, "匯入條款")}>
                <FileUp />
                匯入
              </button>
              <button className="primary" onClick={newOffer}>
                <Plus />
                新增優惠
              </button>
            </div>
            <Table
              cols={[
                "優惠名稱",
                "適用卡片",
                "回饋",
                "有效期限",
                "狀態",
                "操作",
              ]}
              rows={(page == 6 ? pending : offers)
                .filter(
                  (o) =>
                    matches({ ...o, card: group(o.group) }) &&
                    // 同一個 group 的卡共用優惠，選其中一張就列出整組的優惠。
                    (!cardId ||
                      o.group === cards.find((c) => c.id == cardId)?.group) &&
                    (!tag ||
                      tag == o.status ||
                      (tag == "需登錄" && o.reg) ||
                      (tag == "即將到期" && due.includes(o))),
                )
                .map((o) => [
                  <span data-sort={o.title}>
                    {o.title}
                    {o.reg && " · 需登錄"}
                    <small className="sub">
                      {o.merchant == "*" ? "一般消費" : o.merchant}
                    </small>
                  </span>,
                  group(o.group),
                  reward(o),
                  o.end || "待核對",
                  pill(o.status),
                  action("檢視", () => edit("offers", o)),
                ])}
            />
          </>
        );
      case 7:
        return (
          <>
            <div className="bar">
              <p>只記錄綁定卡片。換卡建議依消費區間估算。</p>
              <button
                onClick={() => edit("subs", { name: "", card: "" }, "新增訂閱")}
              >
                <Plus />
                新增訂閱
              </button>
            </div>
            <Table
              cols={["訂閱", "綁定信用卡", "其他可能較優惠的選擇", "操作"]}
              rows={subs.map((s) => [
                s.name,
                card(s.card),
                d.advice[s.name]?.join("、") || "—",
                action("設定", () => edit("subs", s)),
              ])}
            />
          </>
        );
      case 8:
        return (
          <>
            {find}
            <Table
              cols={["時間", "活動名稱", "異動原因", "版本"]}
              rows={d.versions
                .filter(matches)
                .map((v) => [
                  when(v.at),
                  v.after.title,
                  v.reason,
                  action("比對", () => edit("diff", v, "條款異動")),
                ])}
            />
          </>
        );
      case 9:
        return (
          <>
            <div className="bar">
              {find}
              <button
                onClick={() =>
                  edit("sources", { kind: "銀行", enabled: true }, "新增來源")
                }
              >
                <Plus />
                新增來源
              </button>
            </div>
            <p>
              擷取紀錄僅表示讀到網頁內容。優惠是否納入排名，請以優惠資料庫的狀態為準。
            </p>
            <Table
              cols={["名稱", "類別", "上次取得", "狀態", "操作"]}
              rows={sources.filter(matches).map((s) => [
                <a
                  data-sort={s.name}
                  href={s.url}
                  target="_blank"
                  rel="noreferrer"
                >
                  {s.name} ↗
                </a>,
                s.kind,
                when(s.checked),
                checkedByHand(s) ? (
                  <span data-sort="已手動確認">
                    {pill("已手動確認")}
                    <small className="sub">
                      {when(checkedByHand(s))} · {s.error}
                    </small>
                  </span>
                ) : (
                  pill(
                    !s.enabled
                      ? "停用"
                      : s.error || (s.checked ? "已更新" : "尚未擷取"),
                  )
                ),
                <div className="actions">
                  {action("原文", () =>
                    work(async () =>
                      edit("text", { text: await api("text/" + s.id) }, s.name),
                    ),
                  )}
                  {action("設定", () => edit("sources", s))}
                  {action("重試", () => refresh(s.id))}
                  {!!confirmable(s).length &&
                    action("整頁確認", () =>
                      edit(
                        `sources/${s.id}/confirm`,
                        s,
                        "整頁確認 · " + s.name,
                      ),
                    )}
                  {s.id === "dbs" &&
                    dbsRule &&
                    s.url === dbsRule.source &&
                    action("貼上條款核對", () =>
                      edit("dbsReview", dbsRule, "核對星展饗樂生活卡積分"),
                    )}
                </div>,
              ])}
            />
          </>
        );
      case 10:
        return (
          <>
            <div className="bar">
              {find}
              <button onClick={() => work(load)}>
                <RefreshCw />
                重新整理
              </button>
            </div>
            <Table
              cols={["時間", "類型", "內容", "耗時"]}
              rows={d.logs
                .filter(matches)
                .map((l) => [
                  when(l.at),
                  l.kind,
                  l.msg,
                  l.ms ? l.ms + " ms" : "—",
                ])}
            />
          </>
        );
      case 11:
        return (
          <>
            <section>
              <h3>服務與排程</h3>
              {row("Telegram 私人 Bot", d.bot ? "已連線" : "尚未設定", () =>
                edit("telegram", {}, "Telegram 連線"),
              )}
              {row("每日更新及通知", settings.schedule + " · 台灣時間", () =>
                edit("settings", settings, "排程與 AI"),
              )}
              {row("AI 條款解析", settings.ai ? "已啟用" : "未啟用", () =>
                edit("settings", settings, "排程與 AI"),
              )}
            </section>
            <section>
              <h3>回饋換算</h3>
              {row(
                "點數與哩程估值",
                Object.keys(settings.points).length + " 種",
                () => edit("settings", settings, "點數與匯率"),
              )}
              {row("匯率設定", settings.fxdate || "未取得", () =>
                edit("settings", settings, "點數與匯率"),
              )}
              <div className="bar">
                <a
                  href="https://www.exchangerate-api.com"
                  target="_blank"
                  rel="noreferrer"
                >
                  Rates by ExchangeRate-API
                </a>
                <button
                  onClick={() =>
                    work(async () => {
                      await api("fx", {});
                      await load();
                      toast("匯率已更新");
                    })
                  }
                >
                  更新匯率
                </button>
              </div>
            </section>
          </>
        );
    }
  };

  function panel() {
    if (!dialog) return null;
    const { kind: k, row: r, title } = dialog;
    const confirming = k === "offers" && r.state === "已確認";
    const dates = { start: "開始日期", end: "截止日期" };
    const missing = Object.keys(dates).filter((key) => confirming && !r[key]);
    const reversed = k === "offers" && r.start && r.end && r.start > r.end;
    const invalidDates = reversed ? ["end"] : missing;
    const dateError = reversed
      ? "截止日期不能早於開始日期。"
      : missing.length
        ? `請依官方條款填寫${missing.map((key) => dates[key]).join("和")}，或先儲存為「待確認」。`
        : "";
    const bankUrl =
      k === "offers" &&
      cards
        .map((c) => d.discovery?.[c.id])
        .find((j) => j?.url === r.source && j?.official)?.official;
    const input = (key, name, type: any = "text", hint = "") => (
      <label
        className={
          type === "textarea" ? "wide" : type === "checkbox" ? "tick" : ""
        }
        key={key}
      >
        {type !== "checkbox" && name}
        {Array.isArray(type) ? (
          <select
            value={r[key] ?? ""}
            onChange={(e) => field(key, e.target.value)}
          >
            {type.map((a) =>
              Array.isArray(a) ? (
                <option key={a[0]} value={a[0]}>
                  {a[1]}
                </option>
              ) : (
                <option key={a}>{a}</option>
              ),
            )}
          </select>
        ) : type === "textarea" ? (
          <textarea
            rows={5}
            value={
              typeof r[key] === "object"
                ? JSON.stringify(r[key], null, 2)
                : r[key] || ""
            }
            placeholder={hint}
            onChange={(e) => field(key, e.target.value)}
          />
        ) : type === "checkbox" ? (
          <>
            <input
              type="checkbox"
              checked={!!r[key]}
              onChange={(e) => field(key, e.target.checked)}
            />
            {name}
          </>
        ) : (
          <input
            type={type}
            step={type == "number" ? "any" : undefined}
            required={type === "date" && confirming}
            ref={key === invalidDates[0] ? invalidDate : null}
            aria-invalid={invalidDates.includes(key) || undefined}
            aria-describedby={
              invalidDates.includes(key) ? "offer-date-error" : undefined
            }
            value={r[key] ?? ""}
            placeholder={hint}
            onChange={(e) =>
              field(
                key,
                type === "number" ? Number(e.target.value) : e.target.value,
              )
            }
          />
        )}
      </label>
    );
    const groups = cards
      .filter((c, i) => cards.findIndex((x) => x.group === c.group) == i)
      .map((c) => [c.group, group(c.group)]);
    const fields = {
      title: "優惠名稱",
      merchant: "商家（逗號分隔，* 為全部）",
      exclude: "排除通路",
      method: "付款方式",
      plan: "指定方案",
      tags: "必要資格（逗號分隔）",
      unit: "回饋單位",
      currency: "限定幣別（! 表示排除）",
      stack: "可併用群組（空白為不可併用）",
      source: "來源網址",
    };
    const numbers = {
      rate: r.unit === "星展活利積分" ? "每 100 元累積點數" : "回饋率 %",
      fixed: "固定回饋",
      cap: "當期上限（0 無上限）",
      minimum: "最低消費 NT$",
      cost: "管道價差 NT$",
    };
    return (
      <div
        className="overlay"
        onMouseDown={(e) => {
          if (e.target === e.currentTarget) M(null);
        }}
      >
        <div className="dialog" role="dialog" aria-modal="true">
          <header>
            <h2>
              {title ||
                {
                  cards: "信用卡設定",
                  offers: "編輯優惠",
                  sources: "資料來源",
                  subs: "訂閱設定",
                }[k]}
            </h2>
            <button aria-label="關閉" onClick={() => M(null)}>
              <X />
            </button>
          </header>
          <div className="fields">
            {k === "dbsReview" && (
              <DbsReview
                offer={r}
                openOffer={() => edit("offers", dbsRule, "核對一般消費積分")}
              />
            )}
            {k.endsWith("/confirm") && (
              <div className="wide">
                <p>
                  請先開啟官網，核對下列回饋率和截止日都相同。確認後 30
                  天內有效，不超過截止日。{openLink(r.url)}
                </p>
                <Table
                  cols={["優惠", "回饋", "截止日"]}
                  rows={confirmable(r).map((o) => [o.title, reward(o), o.end])}
                />
              </div>
            )}
            {k.startsWith("drop/") && (
              <p>刪除「{r.confirm}」並解除相關訂閱的卡片綁定？</p>
            )}
            {k === "choices" && (
              <div className="wide choices">
                <p>請核對「{r.name}」的卡別。選定後才會匯入該版本的優惠。</p>
                {r.choices.map((e) => (
                  <button
                    key={e.slug}
                    onClick={() => discover(r.id, e.token)}
                    disabled={busy}
                  >
                    {e.bank} {e.name}
                  </button>
                ))}
              </div>
            )}
            {k === "cards" && (
              <>
                {!r.id && (
                  <p className="wide">
                    例如「中信 LOL」。新增後以 Cardli
                    卡庫比對，查到的優惠會列在待確認區。海外手續費預設
                    1.5%，請核對實際費率。
                  </p>
                )}
                {input("name", "信用卡名稱")}
                {input("fee", "海外交易手續費 %", "number")}
                {input("plan", "現行權益方案")}
                {input(
                  "tags",
                  "符合資格（逗號分隔）",
                  "text",
                  "例如 電子帳單,自扣成功",
                )}
                <p className="wide">
                  請依銀行實際狀態勾選，可跳過。
                  {r.group === "richart" &&
                    "台新兩張卡共用方案，每日限切換一次。"}
                  {r.group === "uni" && "玉山依月底最終方案計算。"}
                  {r.group === "travel" && (
                    <small className="sub">
                      {travelReward(r)}　
                      任職玉山簽約單位且具補助資格者請勾選該項，改按現金回饋。消費本身不必請領補助。
                    </small>
                  )}
                </p>
                {Array.from(
                  new Set(
                    offers
                      .filter((o) => o.group === r.group)
                      // 有需登錄優惠的方案，多一個「方案名已登錄」可勾，勾了就算進一般排名。
                      .flatMap((o) => [
                        ...o.tags.split(","),
                        o.reg && o.plan ? o.plan + "已登錄" : "",
                      ])
                      .filter(Boolean),
                  ),
                ).map((t: string) => {
                  const tags = (r.tags || "").split(/[,，、]/).filter(Boolean);
                  return (
                    <label className="tick" key={t}>
                      <input
                        type="checkbox"
                        checked={tags.includes(t)}
                        onChange={(e) =>
                          field(
                            "tags",
                            (e.target.checked
                              ? [...tags, t]
                              : tags.filter((a) => a !== t)
                            ).join(","),
                          )
                        }
                      />
                      {t}
                    </label>
                  );
                })}
              </>
            )}
            {k === "offers" && (
              <>
                {r.origin === "Cardli" && (
                  <p className="wide">
                    這筆優惠來自比較網站。請先核對官方條款，確認適用商家、回饋單位、資格、日期與上限，再填入銀行或商家的官方網址。
                    {bankUrl && (
                      <a href={bankUrl} target="_blank" rel="noreferrer">
                        查閱銀行條款 <ArrowUpRight size={14} />
                      </a>
                    )}
                  </p>
                )}
                {input("group", "信用卡", [["unknown", "請選擇"], ...groups])}
                {input("state", "審核狀態", ["待確認", "已確認", "停用"])}
                {Object.entries(dates).map(([key, name]) =>
                  input(key, name, "date"),
                )}
                {dateError && (
                  <p id="offer-date-error" role="alert">
                    {dateError}
                  </p>
                )}
                {Object.entries(fields).map(([k, v]) => input(k, v))}
                {input("area", "交易地", ["不限", "國內", "海外"])}
                {Object.entries(numbers).map(([k, v]) => input(k, v, "number"))}
                {input("reg", "需事先登錄", "checkbox")}
                {input("personal", "個人專屬，排除自動更新", "checkbox")}
                {input(
                  "rounded",
                  r.unit === "星展活利積分"
                    ? "按帳單四捨五入（單筆估算）"
                    : "逐筆四捨五入",
                  "checkbox",
                )}
                {input("floor", "無條件捨去", "checkbox")}
                {input("note", "原始條款、限制與操作說明", "textarea")}
                <div className="wide">
                  {openLink(r.source)}
                  <p>鎖定欄位 · 再次解析時保留勾選值</p>
                  <div className="chips">
                    {Object.entries({
                      ...fields,
                      ...numbers,
                      start: "開始日",
                      end: "截止日",
                      reg: "登錄",
                      note: "條款",
                    }).map(([f, n]) => (
                      <label className="tick" key={f}>
                        <input
                          type="checkbox"
                          checked={r.locked?.includes(f) || false}
                          onChange={(e) =>
                            field(
                              "locked",
                              e.target.checked
                                ? [...(r.locked || []), f]
                                : r.locked.filter((a) => a !== f),
                            )
                          }
                        />
                        {n.split("（")[0]}
                      </label>
                    ))}
                  </div>
                </div>
              </>
            )}
            {k === "subs" && (
              <>
                {input("name", "訂閱名稱")}
                {input("card", "綁定信用卡", [
                  ["", "未綁定"],
                  ...cards.map((c) => [c.id, c.name]),
                ])}
              </>
            )}
            {k === "sources" && (
              <>
                {input("name", "來源名稱")}
                {input("kind", "類型", ["銀行", "商家", "比較", "其他"])}
                {input("url", "HTTPS 網址")}
                {input("enabled", "每日擷取", "checkbox")}
                {input("dynamic", "動態載入指定頁面", "checkbox")}
              </>
            )}
            {k === "telegram" && (
              <>
                <p className="wide">
                  只使用本專案專屬 Bot。憑證由 Windows
                  目前使用者加密保存。請勿將 Token 貼到聊天。
                </p>
                {input("token", "Bot Token", "password")}
                {input("user", "個人 Telegram User ID")}
              </>
            )}
            {k === "settings" && (
              <>
                {input("schedule", "每日更新 · Asia/Taipei", "time")}
                {input("notify", "有異動時立即通知", "checkbox")}
                {input("ai", "啟用 Codex 解析", "checkbox")}
                {input("cross", "Claude Pro 交叉驗證", "checkbox")}
                <p className="wide">
                  僅在個人訂閱已登入且停用額外付費用量時啟用。AI
                  會收到公開條款及匯入的遮蔽文字。覆核無法完成時，活動留在待確認區。
                </p>
                {input("points", "每點折合新台幣 · JSON", "textarea")}
                {input("rates", "每單位外幣折合新台幣 · JSON", "textarea")}
              </>
            )}
            {k === "import" && (
              <>
                <p className="wide">
                  可貼上 HTTPS 活動網址、文字，或上傳 8 MB 內的截圖及
                  PDF。解析前請檢查並移除個人資料。
                  {!settings.ai && "目前使用本機擷取，請核對所有欄位。"}
                </p>
                <input
                  className="wide"
                  type="file"
                  accept="image/*,.pdf"
                  onChange={(e) => {
                    let f = e.target.files[0];
                    if (f)
                      work(async () => {
                        let data = new FormData();
                        data.append("file", f);
                        field("text", await api("upload", data));
                      });
                  }}
                />
                {input("text", "條款", "textarea")}
                {r.rows?.map((o) => (
                  <button
                    key={o.id}
                    className="wide"
                    onClick={() => edit("offers", o, "確認匯入內容")}
                  >
                    {o.title} ·{" "}
                    {o.unit === "星展活利積分"
                      ? dbsPoints(o.rate)
                      : o.rate + "%"}
                  </button>
                ))}
              </>
            )}
            {k === "diff" && (
              <div className="wide">
                <Table
                  cols={["欄位", "修改前", "修改後"]}
                  rows={Object.keys(r.after)
                    .filter(
                      (x) =>
                        JSON.stringify(r.before[x]) !=
                        JSON.stringify(r.after[x]),
                    )
                    .map((x) => [
                      fields[x] || numbers[x] || x,
                      String(r.before[x] ?? "—"),
                      String(r.after[x]),
                    ])}
                />
              </div>
            )}
            {k === "text" && <div className="wide">{r.text}</div>}
          </div>
          <footer>
            <button onClick={() => M(null)}>關閉</button>
            {!["diff", "text", "choices", "dbsReview"].includes(k) && (
              <button
                className="primary"
                disabled={busy}
                onClick={() =>
                  k == "import"
                    ? work(async () =>
                        field("rows", await api("preview", { text: r.text })),
                      )
                    : dateError
                      ? invalidDate.current?.focus()
                      : save(k, r)
                }
              >
                {k == "import"
                  ? "解析預覽"
                  : k.startsWith("drop/")
                    ? "確認刪除"
                    : k.endsWith("/confirm")
                      ? `都相同，確認 ${confirmable(r).length} 筆`
                      : "儲存"}
              </button>
            )}
          </footer>
        </div>
      </div>
    );
  }
  return (
    <>
      <aside className={menu ? "show" : ""}>
        <div className="brand">
          <WalletCards size={20} />
          <span className="tip">CreditCard Keeper</span>
        </div>
        <nav>
          {pages.map((name, i) => {
            let Icon = icons[i];
            return (
              <React.Fragment key={name}>
                {[0, 4, 8].includes(i) && (
                  <small>
                    {i == 0 ? "工作區" : i == 4 ? "卡片與優惠" : "系統管理"}
                  </small>
                )}
                <a
                  href={"#" + name}
                  onClick={() => U(false)}
                  className={page == i ? "selected" : ""}
                  aria-current={page == i ? "page" : undefined}
                >
                  <Icon size={19} />
                  <span className="tip">
                    {name}
                    {i == 6 && pending.length > 0 && `（${pending.length} 筆）`}
                  </span>
                  {i == 6 && pending.length > 0 && (
                    <em aria-hidden="true">{pending.length}</em>
                  )}
                </a>
              </React.Fragment>
            );
          })}
        </nav>
        <div className="foot">
          {dot()}
          <span className="tip">
            本機服務運作中 · 每日 {settings.schedule} · 台北時間
          </span>
        </div>
      </aside>
      <main className={page === 1 ? "wide" : ""}>
        <header>
          <button className="mobile" onClick={() => U(!menu)}>
            <Menu />
          </button>
          <h1>{pages[page]}</h1>
          <span className="spacer" />
          <small className="desktop">
            {d.bot ? "Telegram 已連線" : "Telegram 尚未連線"}
          </small>
          <button disabled={busy || d.running} onClick={() => refresh()}>
            <RefreshCw size={15} />
            {d.running ? "更新中" : "更新優惠"}
          </button>
        </header>
        {pageBody()}
      </main>
      {panel()}
      {alert && (
        <div role="status" className="toast">
          {alert}
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);

import React, { useState } from "react";

export function dbsPoints(rate: number) {
  return Math.abs(rate - 100 / 30) < 1e-9
    ? "每 30 元累積 1 點"
    : "每 100 元累積 " + Number(rate.toFixed(4)) + " 點";
}

function compare(body: string, offer: any) {
  const text = body.normalize("NFKC").replace(/\s+/g, "");
  if (!text) return null;
  if (
    !text.includes("星展饗樂生活卡") ||
    /Cloudflare|AccessDenied|AttentionRequired/i.test(text)
  )
    return { error: "找不到星展饗樂生活卡條款。請確認複製的是官網內容。" };
  const period =
    /活動日期[:：]?(\d{4}\/\d{1,2}\/\d{1,2})[~至～](\d{4}\/\d{1,2}\/\d{1,2})[。.]?(?:\d+[.、])?持卡人使用星展饗樂生活卡[，,]本卡當期帳單一般消費[*＊]?每滿(?:NT\$|新臺幣|新台幣)?(\d+)元?可累積星展活利積分([一\d]+)點\(小數點以下四捨五入計算\)/g;
  const rows = [...text.matchAll(period)];
  if (rows.length !== 1)
    return {
      error:
        "無法唯一辨識活動日期和計點方式。請展開「指定通路 雙倍活利積分」的注意事項，複製含活動日期與每期帳單計點方式的前兩條。",
    };
  const [, start, end, dollars, points] = rows[0];
  const date = (value: string) =>
    value
      .split("/")
      .map((p) => p.padStart(2, "0"))
      .join("-");
  const amount = Number(dollars),
    count = Number(points === "一" ? "1" : points);
  if (!(amount > 0 && count > 0))
    return { error: "無法確認每點所需金額，請人工核對。" };
  const same =
    offer.start === date(start) &&
    offer.end === date(end) &&
    offer.rounded &&
    !offer.floor &&
    !offer.fixed &&
    !offer.cap &&
    !offer.minimum &&
    offer.unit === "星展活利積分" &&
    offer.merchant === "*" &&
    Math.abs(offer.rate - (100 * count) / amount) < 1e-9;
  return {
    same,
    summary:
      start +
      " 至 " +
      end +
      "，每 " +
      amount +
      " 元累積 " +
      count +
      " 點，四捨五入。",
  };
}

export default function DbsReview({ offer, openOffer }) {
  const [body, setBody] = useState("");
  const check = compare(body, offer);
  return (
    <div className="wide choices">
      <p>
        在{" "}
        <a href={offer.source} target="_blank" rel="noreferrer">
          星展饗樂生活卡官網 ↗
        </a>{" "}
        開啟「指定通路
        雙倍活利積分」的注意事項，貼上含活動日期和一般消費計點方式的前兩條。
      </p>
      <label>
        官網公開條款
        <textarea
          rows={5}
          value={body}
          maxLength={180000}
          onChange={(e) => setBody(e.target.value)}
          placeholder="請勿貼上帳號、卡號或個人資料"
        />
      </label>
      <small>只在此頁比對，貼上的文字不會傳送或儲存。</small>
      <div className="review" aria-live="polite">
        <b>現有優惠</b>
        <div>
          {offer.start} 至 {offer.end}，{dbsPoints(offer.rate)}
          {offer.rounded ? "，四捨五入" : ""}。
        </div>
        {check &&
          (check.error ? (
            <p>{check.error}</p>
          ) : (
            <>
              <p>
                <b>官網條款</b>
                <br />
                {check.summary}
              </p>
              <b>
                {check.same
                  ? "日期與計點方式一致"
                  : "條件有差異，請在優惠中逐項核對"}
              </b>
            </>
          ))}
      </div>
      <small>
        請另核對排除項目和適用通路。只有在優惠編輯頁儲存後才會更新核對時間，官網擷取狀態會保留。
      </small>
      <button onClick={openOffer}>檢視現有優惠</button>
    </div>
  );
}

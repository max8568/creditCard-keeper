# CreditCard Keeper

Windows 個人信用卡試算工具。雙擊根目錄的 `index.url` 開啟[本機管理頁面](http://127.0.0.1:8765/)，在總覽輸入 `momo 12000`、`Claude USD 20` 或 `蝦皮`。選擇推薦結果可看到淨回饋、手續費、適用條件與來源。詳見[需求規格](docs/SPEC.md)。

## 第一次使用

1. 在「我的信用卡」檢查海外費率、目前方案和資格。海外費率以 1.5% 作初始試算，實際請依個別卡片及交易更新。沒有確認的資格可留空。
2. 在「系統設定」設定點值與匯率。初始現金、mo幣、玉山點、台新點、OPENPOINT、小樹點暫按每點 NT$1 換算。星展活利積分需先填寫估值。參考匯率由 [ExchangeRate-API](https://www.exchangerate-api.com) 提供。
3. 在「系統設定 → Telegram 私人 Bot」填入專用 Bot Token 和個人的數字 User ID。使用 Telegram 的 [BotFather](https://t.me/BotFather) 建立專用 Bot。現有其他服務的 Token 請勿共用。連線後在該 Bot 私聊傳送 `/start`。
4. 在「訂閱管理」選擇綁定卡片。系統只儲存服務名與綁卡，不推測月費和扣款日。

## Telegram

- `我的信用卡` 可透過按鈕勾選資格。輸入 `新增 銀行卡名` 或從網頁新增，系統會在背景搜尋優惠。刪除需要再確認。
- 卡名在本機比對 [Cardli 公開卡庫](https://cardli.app/cards/)，只下載卡庫和選中的公開產品頁。完整名稱唯一符合時會自動匯入，相近版本需先選擇卡別。找不到時可補上銀行和正式卡名，或到「我的信用卡」重新搜尋。
- 能辨識的百分比回饋先放入「待確認優惠」，不參與排名。在「我的信用卡」點選待確認筆數可查看該卡優惠。請核對官方條款、適用通路、回饋單位、資格及上限，補齊日期並填入官方網址後再確認。點數若無換算值，需到系統設定填入點值才會納入試算。
- 已連結的比較頁會隨每日更新重查，僅部分卡別可自動配對銀行來源。系統會把新匯入優惠經確認的公開條款網址加入每日更新。若來源是私人頁面，請勿輸入網址或登入憑證。
- `台新目前是數趣刷` 同步兩張台新卡的紀錄。切換方案與登錄活動都須本人在銀行端完成。
- `Netflix 綁定 國泰CUBE` 更新訂閱。更換扣款卡仍需在商家端操作。
- 商品網址若有公開標示的價格與幣別可帶入試算。價格無法取得時請追加金額。陌生商家會搜尋已設定的來源頁面，並另行回覆可能相關連結。
- `新增優惠 滿 3000 回饋 5% 上限 300` 或上傳圖片、PDF 會先預覽，確認後才進入待審清單。限 8 MB，PDF 最多 20 頁。OCR 在本機執行，請確認辨識無誤。

## 優惠維護與限制

- [玉山公務國旅](https://www.esunbank.com/zh-tw/personal/credit-card/intro/travel-card/traveler-card)的國內外一般消費享 1% 無上限，逐筆捨去小數。在「我的信用卡」勾選「玉山簽約單位且具補助資格」後按現金計算，適用至 2028/12/31，消費本身不必請領補助。未勾選時暫按非簽約、非現職或無補助資格者的玉山 e point 估算，適用至 2026/12/31。兩者不併計。特店分期及歐盟實體交易不適用，試算無法自動辨識這些交易。

- 星展饗樂生活卡官網若回傳 HTTP 403，在「資料來源」點星展饗樂的「貼上條款核對」。用 Chrome 開啟銀行頁面，展開「指定通路 雙倍活利積分」注意事項，複製活動日期及一般消費計點方式的前兩條。此功能只在瀏覽器比對，不上傳文字。排除項目及適用通路需另行檢查，核對後可選「檢視現有優惠」儲存。
- Cardli 標示「詳見來源」的積分條款只做每日異動比對，在「資料來源」可檢視原文。比對結果不會重設銀行核對時間、變更點值或產生現金回饋率。

- 官方條款與適用的結帳頁優先。初始規則是 2026 年 12 月 18 日核對的部分活動，預設多數只試算至 2026 年底。部分銀行提前結束、請款日、特店代碼、名額及個人資格無法由公開資料判定。相同優惠可能因支付方式或資格而拆成多條。不同管道價格不一致時，可在優惠的「管道價差」輸入台幣差額。
- 只把可明確同時適用的規則設為同一可併用群組。每條上限以原回饋單位計算，單次試算假設額度尚未使用。金額區間以門檻、封頂及交點估算，細微取整差異請輸入實際金額確認。年估算以本月起同日同額扣款，只列已有條款的月份。
- 每日台灣時間 00:00 抓取，登入前錯過不補，失敗每 10 分鐘重試，最多 3 次。來源頁有變動時，程式會核對每筆優惠的回饋率（或回饋金額）和截止日。回饋率在網頁上出現的次數變少、截止日消失，或回饋率原本就無法從網頁核對時，優惠會轉為待確認。其餘維持已確認並發送通知。只改上限或門檻時不會轉為待確認，請看到通知後自行核對。來源阻擋、更新失敗或未取得完整資料時可手動補登。過期直接排除。公開優惠超過 72 小時未驗證時暫停排名。手動確認後若一直讀不到官網，有效 30 天，但不超過截止日。可在「資料來源」按「整頁確認」，一次確認同一頁的已確認優惠，待確認的優惠仍需逐筆核對。網站擋下程式讀取時，當次不再重試。個人專屬優惠依手動設定的期限生效。
- 本機排程及比對預設開啟。外部 AI 預設關閉，停用時匯入使用本機簡單擷取，異動需人工核對。若確認訂閱無額外付費用量，可在系統設定開啟 AI。解析使用 Codex 的 ChatGPT 登入，覆核限 Claude 個人 Pro。未使用付費 API 金鑰，CLI 服務端的方案及額度限制仍適用。Claude Team 不會作為個人 Pro 備援。沒有覆核結果的候選保留待確認。單頁模型輸入限制 24,000 字，最多 15 條候選。請先移除私人內容，遮蔽機制無法保證辨識所有個資。
- 設定只限本機瀏覽器，未另設 Web 登入口令。本機其他使用者或程式仍可能存取。Telegram 憑證透過 Windows DPAPI 保護，另存於 data/telegram.bin。資料存於 data/keeper.sqlite，未建立自動備份與還原。

## 操作服務

開啟 [scripts/](scripts/)，雙擊 `Start.cmd`、`Stop.cmd` 或 `Restart.cmd`。PowerShell 可執行 `.\scripts\manage.ps1 Status` 查詢排程，`.\scripts\manage.ps1 Disable` 停用登入啟動。排程名稱 CreditCardKeeper，使用目前 Windows 使用者，異常退出每 1 分鐘重試，最多 3 次。關機後服務無法即時回覆，Telegram 平台仍可能保留未處理訊息。

## 重新安裝與測試

需要 Windows、Python 3.13、uv、Node.js、npm、Chrome。先在專案目錄執行安裝，已有運作中的安裝不需重跑。

```powershell
uv venv .runtime --python 3.13
uv pip install --python .runtime\Scripts\python.exe -r backend\requirements-lock.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\scripts\manage.ps1 Install
```

```powershell
.\.runtime\Scripts\ruff.exe check --cache-dir artifacts\cache\.ruff_cache main.py backend tests
.\.runtime\Scripts\python.exe -m pytest -q tests
.\.runtime\Scripts\python.exe tests\check_web.py
```

單元測試使用暫存 SQLite。瀏覽器測試需要本機服務已啟動，截圖會寫入 `artifacts/screenshots/`，同名檔案會被覆蓋。Telegram 測試使用模擬事件，沒有傳送真實訊息。

## 專案結構

根目錄只保留 `index.url`、`README.md`、`main.py` 和 `.gitignore`。新增程式、設定與腳本請放入對應的子目錄。

| 路徑 | 用途 |
| --- | --- |
| [scripts/](scripts/) | 管理 Windows 排程與服務 |
| `main.py` | Windows 排程使用的 Python 入口 |
| [backend/](backend/) | FastAPI 與排程（`server.py`）、Telegram（`bot.py`）、試算（`engine.py`） |
| `backend/requirements.txt`、`backend/requirements-lock.txt` | Python 依賴清單與鎖定版本 |
| `backend/model.py`、`backend/catalog.py` | 資料模型、驗證、SQLite 儲存與初始規則 |
| `backend/discovery.py`、`sources.py`、`extract.py`、`collect.py` | 新卡比對、來源抓取、附件解析、優惠更新與通知 |
| [frontend/](frontend/) | React 管理介面與樣式，含 `index.html`、npm、TypeScript 和 Vite 設定 |
| [tests/](tests/) | Python 測試與瀏覽器檢查腳本 |
| [docs/](docs/) | [需求規格](docs/SPEC.md)。`docs/design-concepts/` 的設計樣張包含本機資料，僅保留在本機 |
| `data/` | 本機 SQLite 資料庫與 Telegram 憑證，位置可用 `KEEPER_HOME` 指定 |
| `dist/` | 執行 `npm.cmd --prefix frontend run build` 產生的前端檔案，由 FastAPI 提供 |
| `artifacts/` | `screenshots/` 存放測試截圖，`logs/` 存放安裝紀錄，`cache/` 存放工具快取 |

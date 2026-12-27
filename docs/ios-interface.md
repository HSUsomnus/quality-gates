# iOS 預留介面

v0.1 尚未實作 iOS 驗證。`python3 -B gate.py --policy examples/policy.json ios` 固定輸出 gate=`ios`、status=`NOT_RUN`、exit_code=`3` 與未支援訊息。將 `ios` 列入 `required_gates` 時，`all` 也不得通過。

後續版本預計接受 `.app` 目錄或 IPA 檔案、目標 profile、建置紀錄與明確指定的工具位置。`.app`／IPA 的識別資訊、ATS 例外與簽署資訊須從成品讀取，不以原始碼或文字宣告替代。IPA 的 ZIP 檢查沿用大小、重複成員與路徑安全限制；`.app` 目錄沿用 symlink 與檔案型態限制。

ATS 須驗證 `NSAppTransportSecurity`、全域例外、網域例外及 profile 允許範圍。未定義的 profile、無法解碼的 plist、缺少成品或工具都必須回非零，不推定為安全。

`xcodebuild` 預計採明確的專案或 workspace、scheme、configuration、destination 與輸出目錄。輸入須能與成品 SHA-256、建置狀態及測試紀錄對應；不接受任意 shell passthrough。v0.1 不接受這些尚未定義的 CLI 參數。

共通輸出保持單筆 JSON：`gate`、`status`、`messages`、`evidence`、`exit_code`。成功 evidence 至少包含成品 SHA-256、使用的 profile、完成的檢查項目與工具版本。退出碼沿用 0／1／2／3；必要檢查未完成時 `aggregate` 不得回 PASS。這份文件是後續設計契約，不代表已支援 iOS。

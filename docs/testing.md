# v0.1 測試報告

測試程式版本：`edb8a2895cefdfe6a9e1a482a2400e7a97fbc875`。此提交包含核心程式、自測與 self-test workflow；後續的範例引用、文件和截圖不改變該程式版本。目標分支為 `dev`。

## 環境與可重跑步驟

本機：macOS、arm64、Python 3.9、官方 Android SDK aapt2 2.20，合成 APK 使用本機 SDK platform。CI：Ubuntu 24.04、Python 3.12、官方 build-tools 35.0.0、platform android-35。實際 CI 紀錄由 PR 的 `self-test` 檢查提供，包含使用的完整提交。workflow 固定 runner 版本，避免浮動 runner 更新後無法提供指定的 Python。

```sh
QG_REQUIRE_AAPT2=1 python3 -B -m unittest discover -s tests -v
python3 -B gate.py --policy examples/policy.json all
git diff --check
python3 -B tests/capture_evidence.py
```

最後一行會重跑上述檢查、建立並清除假違規檔，產生 `test-evidence/index.html`。可用本機 HTTP server 開啟後截圖。產出不包含絕對路徑、私密資料或裝置資訊。

| 範圍 | 步驟與預期 | 本機實際結果 |
|---|---|---|
| 完整自測 | 26 項測試，全數通過，不允許略過真 APK 測試 | 26 通過，0 失敗，0 skipped |
| 乾淨範例 | 執行 `all`，退出碼 0 | PASS，含掃描數與已執行規則 |
| 假違規 | 在 fixture 寫入 README 指定的合成標記後執行 `scan` | FAIL，退出碼 1；測後清除 |
| 政策 | 未知 rule／profile、漏欄位、空路徑、非法 regex、越界與重複 key | 全部拒絕 |
| 檔案 | 缺檔、無權限、非 UTF-8、斷鏈、目錄 symlink、FIFO、讀取後消失 | 全部非零 |
| 證據 | NUL 檔略過並計數、只有二進位、空範圍、只刪檔 diff、漏 gate | 證據不足不回 PASS |
| 真 APK | aapt2 compile／link 製作最小 APK，再解碼 manifest 和 network config | 乾淨 production 通過；debug、明文、user CA、危險資源變體、缺設定拒絕 |
| APK profile | 對同一批允許的 debug／明文／user CA 成品指定 test | 依 test policy 通過 |
| ZIP／工具 | 壞 ZIP、超大成員／總量、重複／symlink／越界成員、假 XML、缺 aapt2 | 全部非零 |
| 模擬器安全 | 假 adb 回傳實體裝置、離線、空 serial、變更身分 | 不執行 install |
| 安裝命令 | 假 adb 確認模擬器，明確呼叫 install | 僅呼叫 `-s serial install -r apk`；預設檢查不安裝 |
| iOS | 單項與必要 gate 彙總 | NOT_RUN，退出碼 3 |
| 格式 | `git diff --check` | 通過 |

## 實際操作截圖

截圖來自 `capture_evidence.py` 的實際執行輸出頁面，含程式提交、環境、完整測試名稱、乾淨 PASS 與假違規 FAIL。圖片隨儲存庫版本保存，具有儲存庫讀取權限即可開啟，不依賴外部圖床。

![本機實際自測、乾淨 PASS 與假違規 FAIL](evidence/local-test.png)

## 未驗證範圍與限制

- 未連接真實模擬器或實體裝置；安裝安全性以可重跑的 mock-adb 指令紀錄驗證。若需真實安裝驗收，應由測試者在隔離模擬器另行執行並留存 evidence。
- 不包含 iOS 實作、APK 簽章驗證、執行期網路行為、完整 DEX 分析或圖片／二進位個資掃描。
- 不支援 Windows 自測。v0.1 檔案型態與 symlink 測試以 macOS／Linux 為驗收環境。
- 未提供 regex timeout；policy 與指定的 aapt2／adb 均屬可信環境輸入。未對惡意並行改動檔案樹或偽造裝置屬性提供完整隔離。
- CI 的 SDK 環境準備需要網路，驗證程式與自測本身可離線。PR 必須看到 `self-test` 通過，才可視為 CI 驗證完成。

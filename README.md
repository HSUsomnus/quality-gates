# quality-gates v0.1

用 Python 3 標準庫執行跨專案驗證。規則由使用此工具的專案提供；少了工具、必要檔案或執行證據就回傳非零。

| 模組 | 測什麼、攔什麼錯 | 適用平台 | v0.1 狀態 | 一行指令 | 明確限制 |
|---|---|---|---|---|---|
| 政策與彙總 | 拼錯規則、漏跑必要 gate、空證據 | Python 3.9+ | 已支援 | `python3 -B gate.py --policy examples/policy.json all` | 只驗證 policy 宣告的範圍 |
| 文字與檔名 | 禁用內容、敏感模式、本機路徑、文件漏字 | macOS、Linux | 已支援 | `python3 -B gate.py --policy examples/policy.json scan` | 不包含圖片／二進位個資掃描；NUL 檔計數略過 |
| Android APK | debuggable、明文流量、使用者 CA、ZIP 內容 | 有官方 aapt2 的環境 | 已支援 | `python3 -B gate.py --policy examples/policy.json android --apk build/app.apk` | 需設定 `AAPT2`；不驗證簽章或執行期流量 |
| 模擬器安裝 | 未指定裝置、離線、實體手機 | 有 adb 的 Android 開發環境 | 已支援 | `python3 -B gate.py --policy examples/policy.json emulator --serial emulator-5554` | 預設只檢查；不接受任意 adb 命令 |
| iOS | 保留 .app／IPA、ATS 與建置契約 | iOS | 尚未支援 | `python3 -B gate.py --policy examples/policy.json ios` | 固定回 `NOT_RUN`，退出碼 3 |

## 快速執行

不需 `pip install`。先在此儲存庫執行乾淨範例：

```sh
python3 -B gate.py --policy examples/policy.json all
python3 -B -m unittest discover -s tests -v
git diff --check
```

輸出是一筆 JSON，包含 `gate`、`status`、`messages`、`evidence`、`exit_code`。正常範例的 `all` 回 `PASS`。`scan` 是單項檢查；正式 CI 請使用 `all`，它會執行 policy 的每個必要 gate。`all` 永遠只檢查裝置，不安裝。

將 `examples/policy.json` 複製成消費專案的 `.quality-gates.json`，依專案修改 `paths`、`rules`、`required_rules`、`required_gates`。`--root` 決定掃描根目錄，`--policy` 路徑相對目前工作目錄。APK 與工具參數是明確指定的外部輸入，並非掃描 scope。policy 中的所有檔案路徑必須留在根目錄內。

## 政策格式與失敗方式

版本固定為整數 `1`。必要欄位為 `version`、`required_gates`、`paths`、`required_rules`、`rules`；可選 `android`。未知欄位、重複 JSON key、空 scope、空規則、未知 gate／profile、缺少必要規則、非法 regex、絕對路徑或 `..` 越界都會失敗。`required_rules` 必須列齊 `rules` 的所有名稱，避免規則被無聲略過。各規則名稱使用小寫英文字母、數字、底線或連字號，且以字母開頭。

| `type` | `pattern` 的意義 | 額外欄位 |
|---|---|---|
| `text`、`sensitive`、`local_path` | Python regex，找到即失敗 | 無 |
| `forbidden_filename` | 比對檔案的 basename，找到即失敗 | 無 |
| `required_text` | 指定檔案必須包含 regex | 必填相對路徑 `path`，即使不在 paths 也必讀 |

規則不內建任何專案關鍵字。範例只有合成標記，請加入自己的實際模式。診斷只列規則名稱與原因，不印出匹配內容。regex 來自可信的專案設定；v0.1 未提供 regex 執行時間限制，避免使用會造成大量回溯的模式。

以下反例會回 `FAIL`（退出碼 1），完成後刪除測試檔：

```sh
python3 -c 'from pathlib import Path; Path("examples/fixture/reject.txt").write_text("FORBIDDEN_DEMO_MARKER", encoding="utf-8")'
python3 -B gate.py --policy examples/policy.json scan
python3 -c 'from pathlib import Path; Path("examples/fixture/reject.txt").unlink()'
```

缺檔、無讀取權限、無法解碼的 UTF-8、失效連結、目錄連結、FIFO、讀取中消失或變動的檔案均回非零。整個 scope 只有二進位或沒有文字證據時回 `NOT_RUN`。不跟隨 symlink；`.git` 目錄不掃描。每個文字檔最多 32 MiB，超出即失敗，不截斷後判 PASS。

```sh
python3 -B gate.py --policy .quality-gates.json scan --diff-base HEAD
```

diff 模式使用 Git 的 NUL 分隔檔名，包含 staged 與 unstaged 的追蹤檔變更，**不含未追蹤檔**。有 scope 外的變更即失敗；只刪檔、沒有可讀變更或空 diff 回 `NOT_RUN`，請改跑完整掃描。刪除數會記錄在 evidence，必要文件仍須存在。完整掃描會包含 scope 內未追蹤檔。

## Android 成品檢查

透過 `--aapt2` 或 `AAPT2` 指定官方 Android SDK build-tools 的 `aapt2`。工具不猜測本機 SDK 路徑，不下載、不解壓 APK 成員到專案，也不執行 APK。SDK 安裝屬於環境準備，工具執行本身可離線。

```sh
python3 -B gate.py --policy .quality-gates.json android --apk build/app.apk --profile production
python3 -B gate.py --policy .quality-gates.json android --apk build/app.apk --profile test
```

`android.profiles` 必須定義且只定義 `production`、`test`。每個 profile 的四個 boolean 為 `allow_debuggable`、`allow_cleartext`、`allow_user_ca`、`require_network_config`。production 範例拒絕 debug、明文與 user CA，要求 manifest 明確宣告 `usesCleartextTraffic=false`，並要求 network security config 的 `base-config` 明確禁止明文。所有資源變體、巢狀 domain-config 與 debug-overrides 都會檢查。無法解析的布林值、資源別名或自訂憑證引用會失敗，v0.1 不推測其效果。

`max_member_bytes`、`max_total_bytes` 限制 ZIP 成員與總展開大小，也限制原始 APK 大小；成員上限固定 10,000。壞 ZIP、重複／加密／symlink 成員、路徑越界、無法解碼的 manifest 或網路設定均失敗。`forbidden_patterns` 比對成員名稱及解碼後的內容，對二進位只適合找可見字串，無法取代圖片個資掃描或完整 DEX 分析。工具先複製 APK，SHA-256 與 XML 檢查使用同一份快照。

## 安全安裝

用 `--adb` 或 `ADB` 指定官方 adb。`emulator` 子命令只做 `get-state` 與 `shell getprop ro.kernel.qemu`。必須明確指定 serial、在線且 qemu 值為 `1`。安裝必須另行使用 `install`，並會在安裝前再次檢查裝置：

```sh
python3 -B gate.py --policy .quality-gates.json install --serial emulator-5554 --apk build/app.apk
```

唯一寫入命令為 `adb -s <serial> install -r <apk>`。未提供 uninstall、clear、降版旗標或 passthrough。APK 政策檢查與安裝是獨立 gate，請先檢查欲安裝的 APK。此閘門信任明確指定的 adb 與其 qemu 回覆；無法防止被竄改的 adb、偽造屬性或裝置在指令間切換。v0.1 自測不連接實機，也不宣稱完成真實安裝驗證。

## 結果與退出碼

| 狀態 | 碼 | 含義 |
|---|---|---|
| PASS | 0 | 已完成該項檢查且有證據 |
| FAIL | 1 | 政策／參數錯誤、內容違規或無效成品 |
| ENV_ERROR | 2 | 檔案／工具不可用、權限或執行環境問題 |
| NOT_RUN | 3 | 未支援、缺必要輸入、漏跑或證據不足 |

彙總優先回報環境錯誤，再來是違規及未執行；缺少必要 gate 或結果重複時為 `NOT_RUN`。所有非零狀態都應阻擋 CI。單項 PASS 不代表其他必要 gate 已通過。

## CI 與 SHA 鎖定

參考 [caller-ci.yml](examples/caller-ci.yml)。用 `actions/checkout` 把本工具放到獨立目錄，`ref` 鎖定已審查的完整 40 位提交 SHA；不可用浮動分支或標籤。消費專案自行保存 policy，執行時指定自身根目錄，避免只掃到工具範例。更新 SHA 前應審查差異並重跑自己的正反例。

[self-test.yml](.github/workflows/self-test.yml) 安裝官方 SDK 測試環境後，測試以離線合成資料執行，強制要求真 aapt2 整合測試，不允許略過。只有 SDK 準備與 GitHub Actions 基礎設施需要網路；Python 執行與自測不出網、不讀取家目錄秘密、不連裝置。本機找不到 SDK 時，整合測試會標示 skipped；正式驗收請設定 `QG_REQUIRE_AAPT2=1`，缺工具就會失敗。

詳細證據與未驗證範圍見 [測試報告](docs/testing.md)，離線步驟見 [worker-offline.md](examples/worker-offline.md)，iOS 契約見 [ios-interface.md](docs/ios-interface.md)。MIT + No Claude License (MITNC-1.0) 授權見 [LICENSE](LICENSE)。

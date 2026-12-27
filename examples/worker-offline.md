# 離線重跑

先準備 Python 3.9+、Git 與官方 Android SDK。依環境設定 `ANDROID_HOME` 或 `ANDROID_SDK_ROOT`，其中須有 build-tools 的 aapt2 與 platform 的 android.jar。也可明確設定 `AAPT2` 與 `ANDROID_JAR`。工具程式不會自動下載 SDK。

```sh
QG_REQUIRE_AAPT2=1 python3 -B -m unittest discover -s tests -v
python3 -B gate.py --policy examples/policy.json all
git diff --check
```

測試只建立暫存合成資料與假的 adb 程式。真 APK 測試由 aapt2 compile／link 產生最小 APK，再使用 aapt2 dump 解碼。沒有任何 adb 伺服器或裝置連線，也不開啟使用者的私密資料。找 SDK 時只檢查環境變數及標準 SDK 的 build-tools／platforms 目錄。

故意違規的操作與清除方式見 README。預期違規退出碼必須為 1；如果測試得到 0，視為失敗。只有二進位、空 diff、只刪檔 diff 或未支援 iOS 都必須非零。執行失敗時保留 JSON 與測試輸出，先處理原因，不可把錯誤改標 PASS。

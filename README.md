# easy_llamacpp · Windows 版 llama.cpp 啟動器

用鍵盤選擇本機 GGUF 模型、調整 GPU 與上下文設定，然後開啟 Web UI 或在背景提供 API。你可以為每個模型儲存設定，也能匯出成雙擊執行的 `.cmd`。

Choose a local GGUF model, tune GPU and context settings, and launch the Web UI or run an API in the background. Save a profile for each model or export a one-click Windows launcher.

[快速開始 / Quick start](#quick-start) · [介面導覽 / Screenshots](#screenshots) · [鍵盤操作 / Keyboard](#keyboard) · [常用指令 / Commands](#commands)

![啟動器主選單，已選取快速啟動。Launcher main menu with Quick Start selected.](docs/images/launcher.png)

<a name="quick-start"></a>

## 快速開始 / Quick start

1. **安裝 / Install**<br>
   執行 [`install.cmd`](install.cmd)，預設安裝 Windows x64 CUDA 版。<br>
   Run `install.cmd` to install the prebuilt Windows x64 CUDA package.

2. **加入模型 / Add a model folder**<br>
   準備好 `.gguf` 檔，執行 [`Start.cmd`](Start.cmd)。按 `5` 進入「維護」→「模型掃描路徑」，加入模型所在的資料夾。<br>
   Run `Start.cmd`, press `5` for **Maintenance**, then choose **Model Scan Paths** and add the folder containing your GGUF files.

3. **啟動 / Launch**<br>
   回主選單按 `1`，選擇模型系列與版本，再選「開啟 Web UI」或「背景服務」。<br>
   Press `1` in the main menu for **Quick Start**. Choose a model series and variant, then **Open Web UI** or **Background Service**.

4. **停止 / Stop**<br>
   在主選單按 `6`，或執行 [`stop_llamacpp.cmd`](stop_llamacpp.cmd) 停止 llama.cpp。<br>
   Press `6` in the main menu or run `stop_llamacpp.cmd` to stop llama.cpp.

<a name="screenshots"></a>

## 介面導覽 / Screenshots

以下畫面使用示範資料。模型大小、能力與服務狀態會依本機環境而異。<br>
These previews use sample data. Model sizes, capabilities and service status depend on your setup.

### 選擇模型版本 / Choose a model variant

同一系列的量化版本會列在一起。按 `↑` `↓` 比較檔案大小，查看下方的路徑和能力標記。按 `/` 搜尋，按 `Enter` 或空白鍵確認。<br>
Use the arrow keys to compare quantizations. The selected file’s path and capabilities appear below the list. Press `/` to search and `Enter` or Space to confirm.

![同一模型的六個量化版本、檔案大小和能力標記。Six GGUF variants with file sizes and capability flags.](docs/images/models.png)

### 調整 GPU 與上下文 / Tune GPU and context settings

主選單按 `2` 進入「調校後啟動」。選好模型後，按 `F1` 調整上下文長度，按 `F2` 設定 GPU 層數與顯存分配。選取欄位即可查看用途與建議，按 `F8` 儲存或啟動。<br>
Choose **Tune And Launch** with `2`. After selecting a model, use `F1` for context length and `F2` for GPU layers and VRAM allocation. Highlight a field for guidance, then press `F8` for save and launch options.

![GPU 與資源設定頁，聚焦 GPU Layers 並顯示建議。GPU settings with inline help for GPU Layers.](docs/images/gpu.png)

### 監看服務 / Monitor services

安裝含 Tkinter 的 Python 後，雙擊 [`Monitor.vbs`](Monitor.vbs) 查看服務狀態。按 `F5` 立即更新，或拖曳卡片右上角的六點把手，把常用服務移到前面。<br>
With Python and Tkinter installed, double-click `Monitor.vbs`. Press `F5` to refresh, or drag the six-dot handle on a card to put frequently used services first.

![服務監看器的詳細模式，顯示六個服務的狀態與操作。Monitor in detailed view with status and controls for six services.](docs/images/monitor.png)

## 目錄結構 / Folder Layout

建議使用下面這種結構，把你自己的腳本和 `llama.cpp` 二進位分開管理：  
Use the following layout so your own scripts stay separate from the `llama.cpp` binaries:

```text
Start.cmd
stop.cmd
install.cmd
install_latest.cmd
stop_llamacpp.cmd
Monitor.cmd
Monitor.vbs
Monitor.py
README.md
PS1\
  Install_LCPP_Prebuilt.ps1
  Install_LCPP.ps1
  Start_LCPP.ps1
  stop.ps1
  scan_model.ps1
  Install_LCPP_Autostart.ps1
  Remove_LCPP_Autostart.ps1
json\
  model-index.json
  model-tuning.json
  model-switch-times.json
logs\
  llama-server.pid
  llama-server.stdout.log
  llama-server.stderr.log
bin\
  llama-server.exe
  llama-cli.exe
  llama.dll
  ggml*.dll
  cublas*.dll
  cudart*.dll
  ...
bin_fast\
  llama-server.exe
  ...
```

`Start_LCPP.ps1` 會優先使用 `bin\llama-server.exe`。  
`Start_LCPP.ps1` prefers `bin\llama-server.exe`.

`Tune And Launch` 的 `llama.cpp Bin 路徑 / llama.cpp Bin Path` 欄位可為每個儲存設定選擇 `Standard (bin)`、`FastMTP (bin_fast)`、專案內其他含 `llama-server.exe` 的 `bin*` 目錄，或自訂目錄。匯出的一鍵啟動檔也會保留這個選擇。命令列可直接使用 `-LlamaBinDirectory bin-mtp-3gpu`。
The `llama.cpp Bin Path` field in `Tune And Launch` can select `Standard (bin)`, `FastMTP (bin_fast)`, any other project `bin*` directory containing `llama-server.exe`, or a custom directory per saved profile. Exported one-shot launchers preserve that choice. Use `-LlamaBinDirectory bin-mtp-3gpu` for command-line launches.

如果 `bin\` 不存在，但根目錄仍有舊版 `llama-server.exe`，腳本也能相容使用。  
If `bin\` does not exist but a legacy `llama-server.exe` is still beside the script, the launcher can still use it for compatibility.

## 安裝官方 Windows 預編譯版 / Install Official Windows Prebuilt

`install.cmd` 與 [`PS1/Install_LCPP_Prebuilt.ps1`](PS1/Install_LCPP_Prebuilt.ps1) 會從官方 `ggml-org/llama.cpp` 最新 release 下載 Windows 預編譯版 ZIP，預設安裝 CUDA x64 版本，並把執行檔與 DLL 安裝到 `bin\`。<br>
`install.cmd` and [`PS1/Install_LCPP_Prebuilt.ps1`](PS1/Install_LCPP_Prebuilt.ps1) download the latest official `ggml-org/llama.cpp` Windows release ZIP assets, default to the CUDA x64 package, and install the executables and DLLs into `bin\`.

最簡單的安裝方式：  
The simplest install command:

```bat
.\install.cmd
```

`install.cmd` 現在預設會安裝最新版官方 Windows CUDA 預編譯版。  
`install.cmd` now installs the latest official Windows CUDA prebuilt package by default.

如果 `.cache\llama.cpp-prebuilt\downloads\` 已經有對應這個 latest release 的 ZIP，`install.cmd` 會直接重用，不會重複下載；需要時可加 `-ForceDownload` 強制重抓。  
If `.cache\llama.cpp-prebuilt\downloads\` already contains the ZIP assets for that latest release, `install.cmd` reuses them instead of downloading again; use `-ForceDownload` when you want a fresh download.

常見範例：  
Common examples:

```bat
.\install.cmd -InstallAutostart -TriggerMode Startup
.\install.cmd -ForceDownload
.\PS1\Install_LCPP_Prebuilt.ps1 -Backend CPU
.\PS1\Install_LCPP_Prebuilt.ps1 -Backend Vulkan
.\PS1\Install_LCPP_Prebuilt.ps1 -CudaVersion 12.4
```

## 本機編譯最新版 / Build Latest Locally

`install_latest.cmd` 與 [`PS1/Install_LCPP.ps1`](PS1/Install_LCPP.ps1) 會從官方 `ggml-org/llama.cpp` 下載最新版原始碼壓縮包，用 CMake 在本機重新編譯，然後把新的執行檔與 DLL 安裝到 `bin\`。<br>
`install_latest.cmd` and [`PS1/Install_LCPP.ps1`](PS1/Install_LCPP.ps1) download the latest official `ggml-org/llama.cpp` source archive, rebuild it locally with CMake, and then install the fresh executables and DLLs into `bin\`.

建議先準備好以下環境：  
Recommended prerequisites:

- Visual Studio Community / Build Tools（例如 2022、2026 或更新版），並勾選 `Desktop development with C++`
- CMake
- 如果要編譯 CUDA 版，請先安裝 CUDA Toolkit
- 如果要編譯 Vulkan 版，請先安裝 Vulkan SDK 或至少能通過 `vulkaninfo`

最簡單的安裝方式：  
The simplest install command:

```bat
.\install_latest.cmd
```

`install_latest.cmd` 現在固定會編譯最新版官方 release 的 CUDA 版。  
`install_latest.cmd` now always builds the latest official release with the CUDA backend.

如果 `.cache\llama.cpp-install\downloads\` 已經有對應這個 latest release 的原始碼 ZIP，`install_latest.cmd` 會直接重用，不會重複下載；需要時可加 `-ForceDownload` 強制重抓。  
If `.cache\llama.cpp-install\downloads\` already contains the source ZIP for that latest release, `install_latest.cmd` reuses it instead of downloading again; use `-ForceDownload` when you want a fresh download.

常見範例：  
Common examples:

```bat
.\install_latest.cmd -InstallAutostart -TriggerMode Startup
.\install_latest.cmd -ForceDownload
.\PS1\Install_LCPP.ps1 -Backend CPU
.\PS1\Install_LCPP.ps1 -Backend Vulkan
.\PS1\Install_LCPP.ps1 -Source Master -Backend CUDA
```

`Install_LCPP_Autostart.ps1` 仍然只負責安裝 Windows 排程工作，不負責下載或編譯 `llama.cpp`。  
`Install_LCPP_Autostart.ps1` still only manages the Windows scheduled task. It does not download or build `llama.cpp`.

## 內建說明 / Built-in Help

### 2026-11 選單調校與版本相容性 / Tuning and binary compatibility

- `Tune And Launch` 新增 CPU MoE、CPU MoE 層數、MoE GPU 快取（MiB）、Dense CPU FFN 層數、Batch／UBatch、Fit Target（支援每張 GPU 的逗號分隔數值）、Fit 最小上下文，以及提示詞 RAM 快取。欄位留空會保留原本的啟動器／server 預設；明確填值會優先於 Extra Args 的同名參數。這些欄位支援設定儲存與啟動命令匯出。
- 提示詞 RAM 快取 `-1` 表示不限、`0` 表示停用；MoE GPU 快取 `0` 表示停用。CPU MoE 的 `off` 表示不送出 `--cpu-moe`，仍可另用 CPU MoE 層數設定部分卸載。MoE GPU 快取需要選用版本支援 `--moe-cache-mib`。
- Context Size 可明確輸入 `0`，使用模型的完整上下文長度（不允許 fit 縮減 context）；Slots 可輸入 `-1` 自動決定。留空仍分別使用啟動器原本的 `131072` 與 `1`。Fit 最小上下文只限制自動 fit 可選的下限；Context `0` 會要求完整模型上下文，不能用它啟用 fit 的上下文縮減。
- 選單會讀取所選 `llama-server.exe --help` 並快取能力資訊。不支援的欄位會顯示 `Unsupported`，仍可編輯以清除舊設定；啟動與匯出時會拒絕不支援的已設定參數。切換執行檔目錄後會依該版本重新判斷，執行檔更新後會重新讀取。

New tuning fields cover CPU MoE / dense FFN placement, GPU expert caching, batch sizes, fit margins and minimum context, and prompt-cache RAM. Blank preserves existing defaults; explicit fields override duplicate Extra Args. Profiles and exported launchers retain the values. Context `0` requests the full model context and prevents fit from reducing it; slots `-1` requests automatic slot selection. The selected binary's help determines support; unsupported configured options are rejected before launch/export.

執行 `powershell -NoProfile -File tools\Test-ExtendedLauncherOptions.ps1` 可檢查新欄位、別名、儲存、覆蓋順序、自動值及本機各個 `bin*` 版本的能力偵測，不會載入模型。此測試也會執行原有的 `Test-LauncherOptions.ps1`。

### 第二批：草稿、KV 與休眠 / Draft, KV and sleep

- 草稿模型新增最小 token 數（`--spec-draft-n-min`）、實體批次（`--spec-draft-n-ubatch`）、`greedy`／`probabilistic` 取樣，以及後端取樣開關。草稿實體批次 `0` 沿用主模型 UBatch；留空保留 server 預設。
- KV 新增共享池（`--kv-unified`）、每槽位上下文上限（`--kv-unified-per-slot`）與閒置槽位快取（`--cache-idle-slots`）。開關留空沿用 server，`on`／`off` 會明確送出正／反向旗標；閒置槽位快取需要提示詞 RAM 快取。
- 設定每槽位上下文上限並將 Context Size 留空時，啟動與匯出都會省略固定的 `--ctx-size 131072`，讓 server 配置共享池。明確輸入 Context Size（包括 `0`）仍會保留該總上下文設定。
- 閒置休眠（`--sleep-idle-seconds`）接受正整數秒數，`-1` 停用，`0` 無效。休眠會卸載模型與 KV，下一個請求將重新載入，因而增加該次等待時間。
- 舊 `--draft`／`--draft-n`／`--draft-max`、`--draft-min`／`--draft-n-min` 與舊 n-gram 參數會在啟動或匯出前檢查，並指出替代參數。若所選舊版執行檔仍有實作該參數，則允許使用；不會自動猜測要改成哪一種 speculative 模式。
- 所有新增欄位均支援儲存與匯出，明確填值優先於 Extra Args。會影響記憶體的調校欄位也會納入 Auto Tune 設定比對，避免沿用其他批次大小或 KV 配置的學習值。

Second-batch fields cover draft minimum tokens, physical batches, sampling and backend sampling, unified KV, per-slot context limits, idle-slot caching, and idle sleep. Explicit on/off switches emit their positive/negative flags. Per-slot limits with a blank total context let the server size the KV pool. Obsolete flags receive actionable replacement messages; genuinely supported legacy flags remain usable.

完整回歸測試：`powershell -NoProfile -File tools\Test-SecondBatchLauncherOptions.ps1`。它包含前兩組測試，並驗證本機各版本、設定儲存、正反旗標、舊參數、Auto Tune 比對與最終啟動／匯出命令；不會載入模型。

### 第三批：取樣、推理輸出與分類選單 / Sampling, reasoning output and categories

- 常用取樣新增 Seed、Repeat Penalty、Frequency Penalty 與 Repeat Last N。Seed 可填 `-1`（隨機）或 uint32；`4294967295` 也是隨機種子的特殊值。固定種子仍受模型、後端、硬體與其他設定影響。Repeat Penalty 必須為大於零的有限數值（`1` 停用），Frequency Penalty 接受有限數值（`0` 停用），Repeat Last N 為非負整數（`0` 停用）。小數使用小數點，不隨 Windows 地區設定改變。
- 推理輸出新增 Reasoning Format（`auto`、`none`、`deepseek`、`deepseek-legacy`）與 Reasoning Budget Message（單行文字）。Format 控制回傳解析格式，不控制模型是否思考；`none` 將思考留在原始 content，`deepseek` 分離至 reasoning_content，legacy 也保留 content 的 think 標籤。Budget Message 在思考預算耗盡時插入。
- 長對話新增 Cache Prompt、Cache Reuse 與 Context Shift。Cache Reuse 為嘗試 KV 位移重用的最小片段長度，`0` 停用，且需要提示詞快取。Context Shift 需要模型支援，啟用後可能捨棄較早內容；留空沿用 server 預設。
- 分類選單使用 **F1 基本、F2 GPU 與資源、F3 草稿、F4 KV 與長對話、F5 取樣、F6 推理、F7 服務、F8 儲存與啟動**。調校頁會依視窗大小分頁。左右鍵優先移到同一列的相鄰欄位。左側沒有欄位時，左鍵等同 Backspace 返回。右側沒有欄位時，右鍵等同 Enter 確認。上下鍵逐列移動，到頁面邊界會自動翻頁並銜接相鄰分類。按 Enter 或空白鍵編輯或執行，Backspace 或 Esc 可直接返回。Tab、PgUp 和 PgDn 仍可直接翻頁。
- 新欄位支援儲存、匯出、同名 Extra Args 覆蓋及版本相容性檢查。一鍵啟動檔會編碼傳遞 llama.cpp 參數，保留提示文字中的中文、空白、引號及 shell 特殊字元；仍可在啟動檔後面追加參數。一般命令匯出仍顯示可讀的完整命令。

Third-batch fields add common sampling controls, reasoning response format and budget-exhaustion text, prompt caching, cache reuse and context shift. Left and Right move between adjacent fields on the same row. At the left edge, Left acts as Backspace. At the right edge, Right acts as Enter. Up and Down move by row. Backspace and Esc go back from either column. Navigation continues across pages and categories. F1–F8 jump directly to categories. Saved profiles and exports retain all values. Generated CMD launchers preserve quoted text through an encoded argument payload and keep forwarding runtime arguments.

完整回歸測試：`powershell -NoProfile -File tools\Test-ThirdBatchLauncherOptions.ps1`。它包含前面所有測試，並驗證新欄位、數值邊界、中文與特殊字元、實際執行匯出的 CMD（參數擷取程式）、分類分頁及模擬鍵盤操作；不載入模型。

### 2026-09 參數與安裝更新 / Options and installer update

依官方 [v0.4.0](https://github.com/ggml-org/llama.cpp/releases/tag/v0.4.0) 與 [server 參數](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) 更新：

- `Tune And Launch` 新增主模型 K/V 快取類型（`--cache-type-k/v`）、按需讀取張量（`--lazy-mode`）、每個 slot 的上下文檢查點數量（`--ctx-checkpoints`）及最小 token 間距（`--checkpoint-min-step`）。這些欄位留空時保留原本預設，並支援儲存設定與匯出啟動檔。檢查點數量 `0` 表示停用；間距 `0` 表示不設最小間距。
- `Load Mode` 新增 `auto`：裝置支援時使用 mmap；既有預設仍為 mmap。`Lazy Mode=on` 需要 mmap，`auto` 只對大於 4 GiB 的適用張量按需讀取。
- `Split Mode` 新增 `tensor`；請搭配 `VRAM Allocation Strategy=manual`，並確認選用版本、模型與後端支援。
- 官方語意版本 release 若只有 `nightly-tag.txt`，兩個安裝器會解析該指標，使用對應 nightly 的預編譯附件或原始碼。仍相容直接含附件的舊版 release。

New tuning fields cover main-model K/V cache types, lazy tensor loading, context checkpoint count, and minimum checkpoint spacing. Blank fields preserve existing defaults. Saved profiles and exported launchers retain these values. Load mode now accepts `auto`; manual GPU allocation also exposes `tensor` splitting. Installers resolve semantic-release nightly pointers before downloading binaries or source. Check the selected binary's `--help` when using older or custom builds.

可用 `powershell -NoProfile -File tools\Test-LauncherOptions.ps1` 執行不載入模型的參數／設定回歸測試。

你可以直接在 PowerShell 裡查看腳本內建說明：  
You can view the built-in PowerShell help directly:

```powershell
Get-Help .\PS1\Start_LCPP.ps1 -Detailed
Get-Help .\PS1\Start_LCPP.ps1 -Examples
Get-Help .\PS1\Start_LCPP.ps1 -Full
```

## 互動式啟動器 / Interactive Launcher

現在直接執行下面這條時，預設會先進入互動式選單，而不是立刻啟動 server：  
Running the command below now opens an interactive launcher menu first instead of immediately starting the server:

```powershell
.\PS1\Start_LCPP.ps1
```

也可以直接用 `Start.cmd`，效果相同，對雙擊啟動比較方便：  
You can also use `Start.cmd` for the same launcher flow, which is more convenient for double-click launching:

```bat
.\Start.cmd
```

`Start.cmd` 現在也會先切到 UTF-8 code page，互動式啟動器的常用畫面，以及像 `-Status`、背景啟動摘要、停止服務這類非互動式狀態訊息，都會用中英雙語一起顯示，降低 Windows 主控台中文亂碼的風險。  
`Start.cmd` now switches the console to a UTF-8 code page first, and both the common interactive launcher screens plus non-interactive status output such as `-Status`, background startup summaries, and stop-server messages display bilingual Chinese and English text together to reduce the risk of mojibake on Windows consoles.

若只想關閉 `llama.cpp`，可用：  
If you only want to stop `llama.cpp`, use:

```bat
.\stop_llamacpp.cmd
```

一般模型啟動時，`Start_LCPP.ps1` 會先讓你選主模型，再提供一個 `Vision Mmproj` 選項。這個選項預設會用主模型名稱自動比對最接近的 `mmproj*.gguf`；如果找不到合理候選，就維持空白。你也可以改成手動選擇 `mmproj`，或明確停用 vision，最後才真正啟動服務。vision 現在只會掛在同一個 `8080` 主服務上，不再使用獨立 `8081` side service。
During normal startup, `Start_LCPP.ps1` first lets you choose the primary model and then exposes a `Vision Mmproj` option. By default it auto-matches the closest `mmproj*.gguf` for the selected primary model; if no reasonable match exists, it stays blank. You can also switch to a manual `mmproj` picker or disable vision explicitly before the server is actually launched. Vision now stays on the same primary `8080` service and no longer uses a separate `8081` side service.

如果你想直接編譯並安裝最新版官方 `llama.cpp`，也可以用：
If you want to build and install the latest official `llama.cpp` directly, you can also use:

```bat
.\install_latest.cmd
```

如果你只想直接安裝官方 Windows CUDA 預編譯版，請用：
If you only want the official Windows CUDA prebuilt package, use:

```bat
.\install.cmd
```

如果你只想單獨安裝開機自動啟動排程，請直接用：
If you only want to install the Windows autostart scheduled task by itself, use:

```powershell
.\PS1\Install_LCPP_Autostart.ps1 -TriggerMode Startup
```

## 本機 PDF 翻譯 CLI / Local PDF Translation CLI

先用 `Start.cmd` 啟動本機模型，再雙擊或從終端執行：
Start a local model with `Start.cmd`, then double-click or run:

```bat
.\Translate_PDF.cmd
```

終端選單可選 PDF、翻譯方向、單語／雙語輸出、本機模型與處理模式。預設的「版面優先」會保留 BabelDOC Rich Text、關閉會隱含停用 Rich Text 的增強相容性，並由 OCR 自動判斷是否需要掃描補救；圖片內文字以 PP-OCRv6 定位、RapidOCR 回退，再由 llama.cpp 翻譯後重繪。「掃描文件」強制開啟 OCR workaround；「相容救援」會啟用 BabelDOC 增強相容性、明確停用 Rich Text，並保留原始圖片。只有啟用圖片重繪時，啟動檢查才會要求 llama.cpp 的 `modalities.vision` 與 OCR 依賴。舊的 `stable` 會相容映射到 `layout`，`fast` 仍保留給舊有非互動自動化。所有模式維持 `QPS 1`。
The terminal menu selects the PDF, language direction, mono/dual output, local model, and processing mode. Raster text uses PP-OCRv6 as the primary detector with RapidOCR fallback, followed by llama.cpp translation and polygon-aware redrawing. The program health-checks and starts the local Paddle service automatically when image redrawing is active. Compatibility mode leaves raster images untouched. The legacy `stable` value maps to `layout`, while `fast` remains available for existing non-interactive automation. Every mode keeps `QPS 1`.

也支援非互動呼叫：
Non-interactive usage is also available:

```bat
.\Translate_PDF.cmd -NonInteractive -PdfPath "C:\Docs\paper.pdf" -TargetLanguage zh-TW -OutputMode both -ProcessingMode layout
.\Translate_PDF.cmd -NonInteractive -PdfPath "C:\Docs\scan.pdf" -TargetLanguage zh-TW -OutputMode both -ProcessingMode scan
.\Translate_PDF.cmd -NonInteractive -PdfPath "C:\Docs\problem.pdf" -TargetLanguage zh-TW -OutputMode both -ProcessingMode compatibility
```

### 圖片與掃描 PDF 的 OCR 架構

圖片重繪現在以本機 PaddleOCR PP-OCRv6 為主要偵測與辨識器，完整保留四點 polygon、文字方向與 confidence。Paddle 服務離線、模型初始化失敗或 GPU OOM 時會自動回退 RapidOCR；自動回退結果不寫入長期快取，所以下次執行仍會重試 Paddle。

只有無文字、低信心或疑似表格頁面才啟用 PP-StructureV3。Unlimited-OCR 是選用的補漏閱讀器；它回傳的粗框只用於建立裁切候選，候選文字必須再由 PP-OCRv6 做局部辨識與精確 polygon 定位，才允許擦字及重繪。

`Translate_PDF.cmd` 會先檢查 `/v1/health`。若本機 Paddle 尚未運行，程式會從同層的 `lazy_paddleocr` 專案自動啟動服務、等待 ready，並在工作結束時只停止自己啟動的實例。若服務啟動失敗，影像階段仍會自動回退 RapidOCR。也可以手動啟動服務以供多次翻譯共用：

```bat
F:\Documents\GitHub\lazy_paddleocr\Start-Agent-Server.cmd
```

預設架構可直接執行，不需要預先開啟 Paddle：

```bat
.\Translate_PDF.cmd -NonInteractive -PdfPath "C:\Docs\scan.pdf" -ProcessingMode scan -OcrProvider auto -PaddleOcrBaseUrl "http://127.0.0.1:8765" -StructureAssist auto
```

預設從環境變數 `PADDLEOCR_PROJECT_ROOT` 或相鄰的 `lazy_paddleocr` 資料夾尋找服務。若偵測到完整的 `portable\LazyPaddleOCR` runtime 與 PP-OCRv6 模型快取，會優先使用 portable bundle，避免在專案根目錄建立第二份模型快取及重複下載。可用 `-PaddleOcrProjectRoot` 指定其他位置、`-PaddleOcrDevice cpu` 強制 CPU，或用 `-DisablePaddleAutoStart` 關閉自動啟動。

Unlimited-OCR 必須使用與翻譯模型不同的服務埠（例如 `18082`），並明確提供 OpenAI-compatible `/v1` 端點與模型名稱：

```bat
.\Translate_PDF.cmd -NonInteractive -PdfPath "C:\Docs\scan.pdf" -ProcessingMode scan -UnlimitedOcrBaseUrl "http://127.0.0.1:18082/v1" -UnlimitedOcrModel "Unlimited-OCR"
```

Use `-OcrProvider rapid` to bypass Paddle deliberately, or `-StructureAssist off` to disable both structure and Unlimited assist. Unlimited-OCR is never called unless its endpoint and model are explicitly configured.

## 服務監看 GUI / Service Monitor GUI

目前 repo 內建一個單檔 GUI 監看工具：[Monitor.py](Monitor.py)。<br>
This repo now includes a single-file GUI monitor: [Monitor.py](Monitor.py).

它會集中顯示這些本機服務狀態：  
It shows the live status of these local services in one place:

- `llama.cpp`
- `Hermes Dashboard`
- `Hermes Gateway`
- `Hermes Main Entry`
- `TTS`
- `ASR`

直接啟動方式：  
Launch it directly with:

```text
double-click Monitor.vbs
```

```bat
.\Monitor.cmd
```

```powershell
python .\Monitor.py
```

如果只想輸出一次 JSON 狀態快照，可用：  
If you only want a one-shot JSON snapshot, use:

```powershell
python .\Monitor.py --snapshot
```

這個 GUI 目前提供：
The GUI currently provides:

- 頂端顯示正常、警告及停止的服務數。可切換中文、英文或雙語，卡片會依視窗寬度自動排成一到三欄。<br>
  The header shows OK, warning and stopped counts. Choose Chinese, English or both. Cards adapt to one, two or three columns.
- 按 `F5` 立即更新。下方可設定自動更新間隔與視窗置頂。窄視窗可從「工具」開啟儀表板和記錄。<br>
  Press `F5` to refresh. Set the interval or pin the window in the footer. In narrow windows, find the dashboard and logs under Tools.
- 「精簡」保留服務狀態、啟動、停止及複製命令。「詳細」另顯示服務摘要、檢查結果及更新時間。<br>
  Compact view keeps status, Start, Stop and Copy command. Detailed view adds the summary, probe results and update time.
- 拖曳卡片右上角的六點把手即可排序，放開後會將順序儲存到 `json/monitor-layout.json`。<br>
  Drag a card by its six-dot handle. The order is saved to `json/monitor-layout.json` on release.

如果你想雙擊後直接靜默開啟 GUI、不出現黑色命令視窗，請用 [Monitor.vbs](Monitor.vbs)。<br>
If you want a double-click launcher that opens the GUI silently without a black console window, use [Monitor.vbs](Monitor.vbs).

<a name="keyboard"></a>

## 啟動器選單 / Launcher menu

執行 `Start.cmd`，用方向鍵移動並查看選項說明，按 `Enter` 或空白鍵確認，按 `Backspace` 或 `Esc` 直接返回。上下移動會自動換頁。`←` 翻到上一頁，已在第一頁時等同 `Backspace`。`→` 翻到下一頁，已在最後一頁時等同 `Enter`。也可使用 `PgUp`、`PgDn` 翻頁。清單跨頁連續編號，搜尋後依結果重新編號。最多 9 項時可按數字直接選取。超過 9 項時輸入編號，再按 `→`、`Enter` 或空白鍵確認。輸入編號時，`←` 和 `Backspace` 都會刪除最後一位，`Esc` 可取消輸入。模型系列顯示可用版本數，版本列表列出檔案大小及狀態，選取後可在下方查看路徑和能力。

Run `Start.cmd`. Use the arrow keys to preview an option, `Enter` or Space to select, and Backspace or Esc to go back. Up and Down cross pages automatically. Left goes to the previous page or acts as Backspace on the first page. Right advances to the next page if available. On a single or final page it acts as Enter. Numbers continue across pages within the current results. Lists of up to nine items support single-key selection. For longer lists, type the number and confirm with Right, Enter or Space. Left and Backspace erase the last digit. Esc cancels number entry. The model picker shows availability by series, size and status by variant, and the highlighted file’s path and capabilities.

選定模型後，啟動器會一次讀取 GGUF 標頭中的層數、訓練上下文長度與內建 MTP 資訊，並在本次執行期間重用結果。若模型有多個分片，請選擇第一個分片（例如 `-00001-of-00004.gguf`），其他分片可能缺少這些資訊。

After selection, the launcher reads layer count, training context and embedded MTP information from the GGUF header in one pass and caches the result for the session. For split models, select the first shard (for example, `-00001-of-00004.gguf`). Other shards may omit these fields.

第一層選單提供這幾個入口：  
The first screen provides these main entry points:

- `Quick Start`
  先選模型，再選 `Background Service` 或 `Open Web UI`。如果同一個模型已經有自訂儲存設定檔，這裡也會先列出來，讓你直接套用。  
  Pick a model, then choose `Background Service` or `Open Web UI`. If that model already has saved custom profiles, Quick Start shows them first so you can launch with one directly.

- `Tune And Launch`
  先選模型，再進入可用鍵盤操作的參數矩陣畫面。`Auto Tune` 會依序實測 CTX 1024、30720、61440；每個候選值都會重新計算 Smart VRAM，並依兩張卡實測剩餘 VRAM 動態調整 tensor split、重測相同 CTX。模型載入後還會執行一次最短推論，而不只檢查 health；log 中單獨出現 OOM 字樣不會直接判定失敗，只有程序退出、health timeout 或 smoke test 失敗才算失敗。搜尋過程維護只會上升的成功下界與只會下降的失敗上界，最後收斂到 1024-token 精度。
  Pick a model, then open the keyboard-driven parameter matrix. `Auto Tune` probes CTX 1024, 30720, and 61440, recalculates Smart VRAM for every candidate, dynamically balances tensor split from measured per-GPU free VRAM, and runs a minimal inference after health becomes ready. It maintains monotonic success and failure bounds and converges to 1024-token precision before saving the model default and launching normally.

- `Benchmark`
  先選模型，再選一個懶人測試模式，launcher 會自動呼叫 `llama-bench.exe`，把原始結果存到 `logs/bench-*.md`，並另外輸出 `logs/bench-*.svg` 長條圖。`Quick Speed Test` 只測常用的 `pp512` 和 `tg128`；`Long Context Test` 會看 512/2048/8192/16384 prompt 的 prefill 速度；`Batch Sweet Spot` 會先依模型檔名/大小估算本機模型卡，包括參數量、量化、MTP sidecar、支援 CTX 與可用 VRAM，從支援 CTX 的一半開始測；如果起點太高就用 1024 階梯往下找能跑的點，穩定後再用 1024 階梯往上探，並在每輪掃 `ubatch` 256/512/1024，直到最佳 `pp` 明顯下降、實測失敗或碰到估算上限才停止；`CPU/GPU Quick Compare` 會用短測比較 `-ngl 0` 和 `-ngl 99`。表格裡 `pp` 代表 prompt processing / prefill，越高越適合貼長文或 RAG；`tg` 代表 token generation，越高聊天輸出快。  
  Pick a model, then choose an easy benchmark preset. The launcher runs `llama-bench.exe`, saves the raw result to `logs/bench-*.md`, and also exports an SVG bar chart to `logs/bench-*.svg`. `Quick Speed Test` checks common `pp512` and `tg128`; `Long Context Test` checks 512/2048/8192/16384 prompt prefill speed; `Batch Sweet Spot` first estimates a local model card from filename, file size, quantization, MTP sidecar, supported CTX, and available VRAM. It starts at half of the supported CTX; if that is too high, it downshifts in 1024-token steps, then probes upward in 1024-token steps while sweeping `ubatch` 256/512/1024 until best `pp` clearly drops, a run fails, or the estimated limit is reached; `CPU/GPU Quick Compare` runs a short comparison between `-ngl 0` and `-ngl 99`. In the result table, `pp` means prompt processing / prefill, useful for long prompts and RAG; `tg` means token generation, useful for chat output speed.
  如果需要覆寫估算值，可以新增 `json/model-cards.json`，用 `id`、`path` 或 `name` 對應模型，並填入 `parameters_b`、`quantization`、`supported_context` 或 `n_ctx_train`。  
  To override the estimate, create `json/model-cards.json` and match a model by `id`, `path`, or `name`, then provide `parameters_b`, `quantization`, `supported_context`, or `n_ctx_train`.

- `Server Status` / `Stop Running Server` / `llama-server Help`
  常用維護動作也保留在主選單。  
  Common maintenance actions remain available from the main menu.

- `Maintenance`
  刪除已儲存的啟動設定檔，或從選單新增、刪除、清空模型掃描路徑；調整掃描路徑後會立即刷新模型索引。  
  Delete saved launch profiles, or add, remove, and clear model scan paths from the menu; changing scan paths refreshes the model index immediately.

  `Maintenance` 也可以把已儲存設定檔輸出成 `exports\profiles\start_<設定檔名稱>.cmd`，之後可直接雙擊一鍵啟動。  
  `Maintenance` can also export a saved profile to `exports\profiles\start_<profile-name>.cmd` for direct double-click launching.

## 模型索引檔 / Model Index File

互動式選單會讀取 `json/model-index.json`。<br>
The interactive launcher reads `json/model-index.json`.

現在 [`PS1/Start_LCPP.ps1`](PS1/Start_LCPP.ps1) 每次進入互動式選單前，都會先依腳本裡的 `$ConfiguredModelScanPaths` 重掃一個或多個 `*.gguf` 資料夾並刷新 `json/model-index.json`。舊的 `$ConfiguredModelScanPath` 單一路徑設定仍可使用；如果兩者都留空，腳本會退回到既有索引推測出的模型資料夾。<br>
[`PS1/Start_LCPP.ps1`](PS1/Start_LCPP.ps1) now rescans one or more `*.gguf` folders and refreshes `json/model-index.json` before each interactive launch, using the `$ConfiguredModelScanPaths` array inside the script. The legacy single-folder `$ConfiguredModelScanPath` setting is still supported; if both are left blank, it falls back to the model folder inferred from the existing index.

也可以從第一層選單的 `Maintenance` -> `Model Scan Paths` 直接修改這些路徑，不必手動編輯 PS1。  
You can also edit these paths directly from `Maintenance` -> `Model Scan Paths` on the first menu, without editing the PS1 by hand.

每筆模型可以定義名稱、路徑與能力標記，例如是否支援推理或視覺：  
Each model entry can define a display name, file path, and capability flags such as reasoning or vision:

```json
{
  "default_model_id": "example",
  "models": [
    {
      "id": "example",
      "name": "Example Model",
      "path": "D:\\Models\\example.gguf",
      "capabilities": {
        "chat": true,
        "reasoning": true,
        "vision": false,
        "tools": false,
        "embedding": false,
        "rerank": false
      },
      "notes": "Optional note shown in the menu."
    }
  ]
}
```

能力欄位目前會在選單中顯示成這些標籤：  
The launcher currently displays these capability labels in the menu:

- `Chat`
- `Reasoning`
- `Vision`
- `Tools`
- `Embedding`
- `Rerank`

## `Start_LCPP.ps1` 參數與 `llama.cpp` 參數的關係 / Wrapper Params vs. llama.cpp Params

`Start_LCPP.ps1` 開頭 `param(...)` 裡列出的，是這支包裝腳本自己的參數。  
The parameters listed in the `param(...)` block at the top of `Start_LCPP.ps1` are the wrapper script's own parameters.

這些參數會幫你管理：模型路徑、埠號、背景啟動、狀態檢查、自動開瀏覽器、以及自動切換模型。  
These wrapper parameters manage the model path, port, background start, status checks, browser auto-open, and automatic model switching.

`llama.cpp` 的 `llama-server.exe` 本身還有很多額外參數，現在不用全部手動寫進 `param()` 也能用。  
`llama-server.exe` itself supports many additional parameters, and you do not need to manually declare every one of them in `param()` anymore.

你可以直接把額外的 `llama-server.exe` 參數接在 `Start_LCPP.ps1` 命令後面，腳本會原樣轉交給底層 `llama-server.exe`。  
You can now append extra `llama-server.exe` parameters directly after the `Start_LCPP.ps1` command, and the script will forward them to the underlying `llama-server.exe`.

例如：  
For example:

```powershell
.\PS1\Start_LCPP.ps1 -Background --ctx-size 131072 --metrics
```

```powershell
.\PS1\Start_LCPP.ps1 -Background --ctx-size 131072 --api-key my-secret-key --metrics
```

如果你想看目前這版 `llama-server.exe` 實際支援哪些參數，可以直接用：  
If you want to see the exact parameters supported by the installed `llama-server.exe`, run:

```powershell
.\PS1\Start_LCPP.ps1 -LlamaHelp
```

如果你想跳過互動式選單，直接用命令列參數啟動，請加上 `-BypassMenu`。這個模式特別適合排程、自動啟動或快捷方式。  
If you want to skip the interactive launcher and start directly from command-line parameters, add `-BypassMenu`. This mode is especially useful for scheduled tasks, autostart, or shortcuts.

```powershell
.\PS1\Start_LCPP.ps1 -BypassMenu -Background -NoBrowser -NoPause
```

注意：以下這些仍然建議用腳本自己的參數設定，不要放在後面轉交：  
Note: the following options should still be set through the wrapper script parameters, not the forwarded trailing arguments:

- `--model`
- `--port`
- `--gpu-layers`
- `--load-mode`
- `--threads`
- `--threads-batch`

## 主要參數 / Main Parameters

### `-Port <int>`

用途：設定 `llama-server.exe` 的 HTTP 埠號。預設值是 `8080`。實際上應使用 `1` 到 `65535` 之間、且未被占用的埠。  
Purpose: Sets the HTTP port for `llama-server.exe`. The default is `8080`. In practice, use a free port between `1` and `65535`.

範例 / Example:

```powershell
.\PS1\Start_LCPP.ps1 -Port 8090
```

### `-GpuLayers <string>`

用途：傳給 `--gpu-layers`。允許值只有 `auto`、`all`、或非負整數字串，例如 `0`、`35`、`99`。預設值是 `auto`。當你保留 `auto` 時，wrapper 會讓 `llama.cpp` 依偵測到的 VRAM / RAM 自動 fitting。  
Purpose: Passed to `--gpu-layers`. Allowed values are `auto`, `all`, or a non-negative integer string such as `0`, `35`, or `99`. The default is `auto`. When you keep `auto`, the wrapper lets `llama.cpp` fit itself to the detected VRAM / RAM.

範例 / Examples:

```powershell
.\PS1\Start_LCPP.ps1 -GpuLayers auto
.\PS1\Start_LCPP.ps1 -GpuLayers all
.\PS1\Start_LCPP.ps1 -GpuLayers 99
```

### `-LoadMode <string>`

Purpose: Passed to the unified llama.cpp `--load-mode` option. Allowed values are `mmap`, `mmap+mlock`, `mlock`, `dio`, and `none`; the launcher default is `mmap`. This replaces the deprecated `--mmap` / `--no-mmap`, `--mlock`, and `--direct-io` flags. Saved profiles that still contain those old flags in `ExtraArgs` are migrated with llama.cpp's last-argument-wins behavior.

```powershell
.\PS1\Start_LCPP.ps1 -LoadMode mmap
.\PS1\Start_LCPP.ps1 -LoadMode "mmap+mlock"
```

### `-ExtremeMode`

用途：啟用更激進的自動 fitting，優先把 VRAM 往上推。這個模式主要搭配 `-GpuLayers auto` 使用；它會改用更小的 `--fit-target`，並在沒有手動覆寫時把 prompt cache 壓得更小。`llama.cpp` server slot 固定為 `--parallel 1`。  
Purpose: Enables a more aggressive auto-fit profile that prioritizes pushing VRAM usage higher. This mode is mainly intended for use with `-GpuLayers auto`; it uses a smaller `--fit-target` and, unless you override it yourself, reduces prompt cache size. The `llama.cpp` server slot count is fixed at `--parallel 1`.

範例 / Example:

```powershell
.\PS1\Start_LCPP.ps1 -BypassMenu -Background -ExtremeMode
```

### `-AutoTune`

用途：啟用 per-model 的學習模式。當 `-GpuLayers auto` 這次啟動成功、模型完整放進 GPU、而且整體 GPU 使用率接近 95% 時，腳本會把 `GPU Layers`、`--fit-target`、`--cache-ram` 等結果存到 `json/model-tuning.json`。之後同一個模型、同一組顯卡配置、同一組 llama 參數再啟動時，會優先重用那組已學到的設定；server slot 仍固定為 `--parallel 1`。<br>
Purpose: Enables per-model learning. When a `-GpuLayers auto` launch succeeds, fully fits on GPU, and lands near 95% aggregate GPU usage, the script stores the learned `GPU Layers`, `--fit-target`, and `--cache-ram` values in `json/model-tuning.json`. Later launches of the same model with the same GPU layout and llama arguments reuse that learned profile first; server slots remain fixed at `--parallel 1`.

範例 / Example:

```powershell
.\PS1\Start_LCPP.ps1 -BypassMenu -Background -AutoTune
```

### Tune And Launch: `Repeating Layers`

用途：在 `Tune And Launch` 畫面中，直接用 repeating layers 思考時比較方便。輸入的數字會自動換算成 `-ngl`，規則是 `ngl = repeating layers + 1`，多出的那 `1` 是 output layer。  
Purpose: In the `Tune And Launch` screen, this field is convenient when you want to think in repeating layers directly. The entered number is converted automatically into `-ngl` using `ngl = repeating layers + 1`, where the extra `1` represents the output layer.

例如：  
For example:

- `Repeating Layers = 0` 會換成 `-ngl 1`  
  `Repeating Layers = 0` becomes `-ngl 1`

- `Repeating Layers = 54` 會換成 `-ngl 55`  
  `Repeating Layers = 54` becomes `-ngl 55`

- `Repeating Layers = auto` 會把 `GPU Layers` 切回 `auto`  
  `Repeating Layers = auto` switches `GPU Layers` back to `auto`

### `-Threads <int>`

用途：傳給 `--threads`。如果設為 `-1`，表示自動，腳本會使用「邏輯核心數減 2」，且最低為 `1`。手動指定時建議使用正整數。  
Purpose: Passed to `--threads`. When set to `-1`, the script uses automatic mode and resolves it to logical CPU count minus 2, with a minimum of `1`. Use a positive integer for manual settings.

範例 / Example:

```powershell
.\PS1\Start_LCPP.ps1 -Threads 12
```

### `-ThreadsBatch <int>`

用途：傳給 `--threads-batch`。如果設為 `-1`，表示自動，腳本會使用邏輯核心數。手動指定時建議使用正整數。  
Purpose: Passed to `--threads-batch`. When set to `-1`, the script uses automatic mode and resolves it to logical CPU count. Use a positive integer for manual settings.

範例 / Example:

```powershell
.\PS1\Start_LCPP.ps1 -ThreadsBatch 16
```

### `-ModelPath <string>`

用途：指定 GGUF 模型路徑。可使用絕對路徑，也可使用相對於 launcher 根目錄的相對路徑。若省略 `-ModelPath`，腳本會改用 `json/model-index.json` 的 `default_model_id`。  
Purpose: Specifies the GGUF model path. You can use either an absolute path or a path relative to the launcher root. If omitted, the launcher uses the `default_model_id` entry from `json/model-index.json`.

範例 / Examples:

```powershell
.\PS1\Start_LCPP.ps1 -ModelPath "C:\Models\example.gguf"
.\PS1\Start_LCPP.ps1 -ModelPath ".\example.gguf"
```

### `-OpenPath <string>`

用途：在 server ready 後自動開啟的網址路徑。預設值是 `/v1/models`。如果沒寫前面的 `/`，腳本會自動補上。  
Purpose: Sets the browser path opened after the server is ready. The default is `/v1/models`. If you omit the leading `/`, the script adds it automatically.

範例 / Examples:

```powershell
.\PS1\Start_LCPP.ps1 -OpenPath /docs
.\PS1\Start_LCPP.ps1 -OpenPath v1/models
```

### `-ReadyTimeoutSec <int>`

用途：等待 server ready 並嘗試開瀏覽器的逾時秒數。預設值是 `180`。建議使用正整數，例如 `60`、`120`、`300`。  
Purpose: Sets the timeout in seconds while waiting for the server to become ready for browser auto-open. The default is `180`. Use a positive integer such as `60`, `120`, or `300`.

範例 / Example:

```powershell
.\PS1\Start_LCPP.ps1 -ReadyTimeoutSec 300
```

### 開關參數 / Switch Parameters

這些參數不用填值，寫上去就代表啟用。  
These parameters do not require a value. Including them enables the option.

`-Background`：背景啟動 `llama-server.exe`，PowerShell 會立刻返回。  
`-Background`: Starts `llama-server.exe` in the background and immediately returns control to PowerShell.

`-Status`：顯示目前追蹤中的 server 狀態、PID、URL、Port、實際模型路徑、runtime 設定、GPU offload 摘要與 log 路徑。  
`-Status`: Shows the tracked server status, PID, URL, port, actual model path, runtime settings, GPU offload summary, and log paths.

`-ShowGpuOffload`：為了相容舊快捷方式而保留，現在會導向 `-Status`。  
`-ShowGpuOffload`: Kept for backward compatibility with older shortcuts and now routes to `-Status`.

`-ExtremeMode`：啟用更激進的自動 fitting 設定，優先提高 VRAM 使用量。  
`-ExtremeMode`: Enables the more aggressive auto-fit profile that prioritizes higher VRAM usage.

`-Stop`：停止目前由這支腳本追蹤的 server。  
`-Stop`: Stops the server currently tracked by this script.

`-LlamaHelp`：顯示底層 `llama-server.exe --help` 的完整說明。  
`-LlamaHelp`: Shows the full `llama-server.exe --help` output from the underlying server binary.

`-NoBrowser`：不要在 server ready 後自動開瀏覽器。  
`-NoBrowser`: Prevents browser auto-open after the server becomes ready.

`-NoPause`：前景模式結束時不要顯示 `Press Enter to exit...`。  
`-NoPause`: Prevents the foreground script from waiting with `Press Enter to exit...`.

<a name="commands"></a>

## 常用指令 / Common Commands

開啟互動式啟動器：  
Open the interactive launcher:

```powershell
.\PS1\Start_LCPP.ps1
```

跳過選單、在背景啟動並指定模型：  
Skip the menu and start in the background with a specific model:

```powershell
.\PS1\Start_LCPP.ps1 -BypassMenu -Background -ModelPath "C:\Users\USER\Downloads\LLM\Qwen3.5-27B-Claude-4.6-Opus-Reasoning-Distilled-v2.gguf"
```

跳過選單並改用其他埠號：  
Skip the menu and use another port:

```powershell
.\PS1\Start_LCPP.ps1 -BypassMenu -Background -Port 8090
```

查看目前狀態：  
Check the current status:

```powershell
.\PS1\Start_LCPP.ps1 -Status
```

相容舊用法，仍可這樣呼叫，但現在會導向完整的 status 畫面：  
Backward-compatible old usage; it now opens the richer status view:

```powershell
.\PS1\Start_LCPP.ps1 -ShowGpuOffload
```

用極限模式重啟背景 server：  
Restart the background server with Extreme Mode:

```powershell
.\PS1\Start_LCPP.ps1 -BypassMenu -Background -NoBrowser -NoPause -ExtremeMode
```

強制清理這個工作資料夾下舊的 `llama-server.exe` 進程：  
Force-clean older `llama-server.exe` processes that belong to this workspace:

```powershell
.\PS1\stop.ps1
```

也可以直接雙擊或在命令列使用：
You can also use the simpler wrapper directly:

```powershell
.\stop.cmd
```

停止目前追蹤中的 server：  
Stop the currently tracked server:

```powershell
.\PS1\Start_LCPP.ps1 -Stop
```

`stop.ps1` 會比 `-Stop` 更激進一些。它不只會處理目前追蹤中的 PID，也會掃描這個工作資料夾對應的 `llama-server.exe` 路徑並一起停止，適合用在 VRAM / RAM 沒有正常釋放時。  
`stop.ps1` is more aggressive than `-Stop`. It does not only stop the tracked PID, but also scans for `llama-server.exe` processes that belong to this workspace and stops them too. It is useful when VRAM / RAM has not been released cleanly.

若 vision 啟動異常，先檢查三件事：主 server 狀態是否有 `Mmproj : <path>`、`logs\llama-server.stderr.log` 實際載入的是哪顆模型、以及 `json\model-index.json` 裡該模型是否仍保有正確的手動 `mmproj_path`。
If vision startup behaves unexpectedly, first check three things: whether the primary server status shows `Mmproj : <path>`, which model `logs\llama-server.stderr.log` actually loaded, and whether the matching model entry in `json\model-index.json` still keeps the correct manual `mmproj_path`.


查看底層 `llama-server.exe` 全部參數：  
Show all underlying `llama-server.exe` parameters:

```powershell
.\PS1\Start_LCPP.ps1 -LlamaHelp
```

透過腳本轉交額外 `llama-server` 參數：  
Forward extra `llama-server` parameters through the wrapper:

```powershell
.\PS1\Start_LCPP.ps1 -Background --ctx-size 131072 --metrics
```

## 模型切換行為 / Model Switching Behavior

如果目前沒有 tracked server，腳本就直接啟動新的 server。  
If no tracked server is running, the script starts a new one.

每次進入實際啟動流程前，腳本都會先清理這個工作資料夾下舊的 `llama-server.exe` 進程，再啟動新的 server。  
Before each actual launch, the script clears older `llama-server.exe` processes started from this workspace, then starts a fresh server.


如果 `-GpuLayers` 保持 `auto`，腳本還會在啟動時偵測目前可用的 GPU VRAM 與系統 RAM，動態調整 `--fit-target`、`--cache-ram`，目標是盡量吃滿 VRAM，但減少把壓力打到 pagefile / SSD 的機率。`llama.cpp` server slot 會固定帶 `--parallel 1`。  
If `-GpuLayers` stays at `auto`, the script also detects currently available GPU VRAM and system RAM at launch time and adjusts `--fit-target` and `--cache-ram`, aiming to fill VRAM while reducing the chance of spilling pressure into the pagefile / SSD. The `llama.cpp` server always uses `--parallel 1`.

如果再加上 `-ExtremeMode`，這套自動調整會更激進，通常會換成更小的 VRAM 保留空間，並把 prompt cache 壓得更低；slots 仍固定為 1。  
If you also add `-ExtremeMode`, the auto-tuning becomes more aggressive, usually with a smaller VRAM margin and lower prompt-cache overhead; slots remain fixed at 1.

開啟 `-AutoTune` 後，腳本會在正式啟動前以實際模型載入測試搜尋最大穩定 Context Size，將結果寫入該模型的 tuning default，再使用該 CTX 正式啟動。調校期間模型會被載入多次。
With `-AutoTune`, the script performs real model-load probes before the final launch, finds the maximum stable Context Size, stores it as the model's tuning default, and then launches normally with that CTX. The model is loaded multiple times during tuning.

這表示你可以直接用一條指令切換模型：  
This means you can switch models directly with a single command:

```powershell
.\PS1\Start_LCPP.ps1 -Background -ModelPath "C:\Models\another-model.gguf"
```

## 詳細更新說明 / Detailed Update Guide For New llama.cpp Versions

### 更新原則 / Update Principle

不要只替換 `llama-server.exe`。  
Do not replace only `llama-server.exe`.

`llama.cpp` 更新時，常常會連動以下檔案版本：  
When `llama.cpp` is updated, these files often need to stay in sync:

- `llama-*.exe`
- `ggml*.dll`
- `llama.dll`
- `mtmd.dll`
- `rpc-server.exe`
- CUDA 相關 DLL，例如 `cublas*.dll`、`cudart*.dll`
- OpenMP 或其他隨附 runtime，例如 `libomp140.x86_64.dll`

最穩定的做法是整包更新 `bin\` 內容。  
The safest method is to replace the `bin\` contents as a matching set.

### 建議更新流程 / Recommended Update Workflow

1. 先停止目前正在跑的 server。  
   Stop the currently running server first.

```powershell
.\PS1\Start_LCPP.ps1 -Stop
```

2. 下載新的 `llama.cpp` Windows 版本，最好確認它和你目前的 CUDA 環境相符。  
   Download the new `llama.cpp` Windows build and make sure it matches your CUDA environment.

3. 保留目前整個資料夾當備份，不要立刻刪除。  
   Keep the current folder as a backup and do not delete it immediately.

4. 只替換 `bin` 裡面的二進位檔與 DLL。<br>
   Replace only the binaries and DLLs inside `bin`.

5. 不要覆蓋這些你自己的檔案。  
   Do not overwrite these files that belong to your custom setup.

- [Start_LCPP.ps1](PS1/Start_LCPP.ps1)
- [Install_LCPP_Autostart.ps1](PS1/Install_LCPP_Autostart.ps1)
- [Remove_LCPP_Autostart.ps1](PS1/Remove_LCPP_Autostart.ps1)
- [README.md](README.md)

6. 更新完成後重新啟動並驗證。  
   After the update, start the server again and verify it.

```powershell
.\PS1\Start_LCPP.ps1 -Background -NoBrowser -NoPause
.\PS1\Start_LCPP.ps1 -Status
```

7. 再打開 API 檢查模型列表是否正常。  
   Then open the API endpoint and confirm the model listing is normal.

```text
http://127.0.0.1:8080/v1/models
```

### 更保守的更新法 / Safer Staging Method

如果你想把風險降到最低，可以先把新版解壓到另一個臨時資料夾，再把裡面的二進位複製進目前的 `bin\`。  
If you want the safest path, unpack the new build into a temporary folder first, then copy its binaries into the current `bin\`.

這樣你可以先比對檔案，再決定要不要正式替換。  
This lets you compare files before committing to the replacement.

### 更新後要檢查什麼 / What To Check After Updating

更新完後，至少檢查這幾項：  
After updating, check at least these items:

1. `-Status` 能正常顯示 `Server`、`Model`、`PID`。  
   `-Status` should correctly show `Server`, `Model`, and `PID`.

2. [`/v1/models`](http://127.0.0.1:8080/v1/models) 能正常回傳 JSON。  
   [`/v1/models`](http://127.0.0.1:8080/v1/models) should return JSON normally.

3. 模型能實際載入，不會在啟動後立刻退出。  
   The model should actually load, and the server should not exit immediately after startup.

4. 如果你有開機自動啟動，重新開機或手動執行一次自動啟動任務確認它能正常工作。  
   If you use autostart, reboot or manually run the scheduled task once to confirm it still works.

### 如果更新失敗 / If The Update Fails

先查看這兩個 log：  
Check these two logs first:

- `logs/llama-server.stdout.log`
- `logs/llama-server.stderr.log`

也可以直接查看新版 `llama-server.exe` 的參數說明：  
You can also inspect the new `llama-server.exe` options directly:

```powershell
.\bin\llama-server.exe --help
```

有些新版 `llama.cpp` 可能會調整參數名稱、預設值或啟動行為。如果更新後出現錯誤，可能需要同步調整 [PS1/Start_LCPP.ps1](PS1/Start_LCPP.ps1)。<br>
Some new `llama.cpp` releases may change parameter names, defaults, or startup behavior. If the update breaks startup, [PS1/Start_LCPP.ps1](PS1/Start_LCPP.ps1) may need a matching adjustment.

### 回滾方式 / Rollback Method

如果新版有問題，最簡單的回滾方式是把舊版 `bin\` 備份內容放回來。  
If the new version causes issues, the simplest rollback is to restore your previous `bin\` backup.

回滾流程：  
Rollback steps:

1. 停掉目前 server。  
   Stop the current server.

```powershell
.\PS1\Start_LCPP.ps1 -Stop
```

2. 用舊版備份覆蓋 `bin\`。  
   Replace `bin\` with your previous backup.

3. 重新啟動並驗證。  
   Start again and verify.

```powershell
.\PS1\Start_LCPP.ps1 -Background -NoBrowser -NoPause
.\PS1\Start_LCPP.ps1 -Status
```

## 腳本會產生的檔案 / Files Created By The Script

- `logs/llama-server.pid`：記錄目前追蹤中的 process ID。  
  `logs/llama-server.pid`: Stores the currently tracked process ID.

- `logs/llama-server.stdout.log`：標準輸出 log。  
  `logs/llama-server.stdout.log`: Standard output log.

- `logs/llama-server.stderr.log`：錯誤輸出 log。  
  `logs/llama-server.stderr.log`: Error output log.

- `logs/launch-audit.jsonl`：每次實際進入啟動流程時追加一筆 JSONL 審計紀錄，包含入口腳本、PowerShell / cmd 呼叫鏈、模型、埠號與完整 `llama-server.exe` 參數。  
  `logs/launch-audit.jsonl`: Appends one JSONL audit record for each real launch attempt, including the entry script, PowerShell / cmd caller chain, model, port, and full `llama-server.exe` arguments.



- `json/model-index.json`：互動式選單使用的模型索引。  
  `json/model-index.json`: Model index used by the interactive launcher.

- `json/model-tuning.json`：`-AutoTune` 學到的 per-model 調校資料。  
  `json/model-tuning.json`: Per-model tuning data learned by `-AutoTune`.

- `json/launch-profiles.json`：你在 `Tune And Launch` 裡用 `Save Profile` 手動存下來的自訂啟動設定檔。  
  `json/launch-profiles.json`: Custom launch profiles you save manually from `Tune And Launch` with `Save Profile`.

- `json/model-switch-times.json`：模型切換時間紀錄。  
  `json/model-switch-times.json`: Model switch timing history.

這些檔案會分別放在專案根目錄下的 `logs\` 與 `json\`。  
These files are created under the project's `logs\` and `json\` folders.

第一次執行 `Start.cmd` 或 `.\PS1\Start_LCPP.ps1` 時，腳本就會先初始化這三個 JSON。若當下已能掃到模型，`json/model-index.json` 會直接寫入模型清單；若還沒有可用模型，則會先建立空的初始檔。  
On the first `Start.cmd` or `.\PS1\Start_LCPP.ps1` run, the launcher initializes all three JSON files up front. If models are already discoverable, `json/model-index.json` is populated immediately; otherwise an empty starter file is created first.

## b10199 相容更新 / b10199 Compatibility Update

截至 2026-07-31，這個 launcher 以官方 [`b10199`](https://github.com/ggml-org/llama.cpp/releases/tag/b10199) 參數介面為準；官方 Windows release 同時提供 CUDA 12.4 與 CUDA 13.3 套件。本機安裝器仍會備份既有 `bin\` 後才換版。

The launcher now targets the official `b10199` parameter surface. The Windows release provides both CUDA 12.4 and CUDA 13.3 packages, and the bundled installer backs up the current `bin\` before replacement.

Important compatibility points:

- Use `--spec-type draft-mtp` with `--spec-draft-n-max`; removed legacy names such as `--draft-n` are not emitted.
- The speculative subsystem also recognizes `draft-eagle3`, `draft-dflash`, `draft-dspark`, and n-gram modes. They remain advanced raw options because each method needs a matching draft model and its own benchmark.
- Use `--load-mode` instead of the deprecated mmap/mlock/DirectIO flags. The interactive launcher stores only the new form.
- `llama-server` can start experimental MCP stdio servers through `--mcp-servers-config <path>` or `--mcp-servers-json <json>`. Keep this in `Extra Args`, use only trusted MCP definitions, and keep the server bound to localhost unless you have deliberately secured it.
- Do not stack MTP, n-gram, tensor-split changes, KV-cache changes, and batch changes in the first comparison. Change one factor at a time and record prompt eval speed, generation speed, draft acceptance, per-GPU VRAM, and long-output stability.

## llama.cpp 指令速查表 / llama.cpp Command Quick Reference

以下內容以繁體中文為主，整理目前這台機器最常用的 `llama.cpp` 指令。  
The following section is a Traditional Chinese focused quick reference for the `llama.cpp` commands most relevant to this machine.

目前這台環境的重點：  
Current environment highlights:

- `llama.cpp` 版本：`b10199`
- GPU：`NVIDIA GeForce RTX 5070 Ti`
- VRAM：`16 GB`

### 先記住這 4 個主程式 / The 4 Main Executables

- `.\bin\llama-cli.exe`
  用命令列直接聊天、單次問答、測參數。  
  Use it for direct command-line chat, one-shot prompts, and parameter testing.

- `.\bin\llama-server.exe`
  開本機 API 與 Web UI。  
  Use it to launch the local API and Web UI.

- `.\bin\llama-quantize.exe`
  將高精度 GGUF 模型量化成較小版本。  
  Use it to quantize high-precision GGUF models into smaller versions.

- `.\bin\llama-server.exe --help`
  查這一版實際支援的參數。  
  Use it to view the parameters actually supported by this installed version.

### 1. `llama-cli.exe` 常用法 / Common `llama-cli.exe` Usage

最基本載入模型：  
Load a model with the default CLI behavior:

```powershell
.\bin\llama-cli.exe -m "C:\path\model.gguf"
```

聊天模式：  
Conversation mode:

```powershell
.\bin\llama-cli.exe -m "C:\path\model.gguf" -cnv
```

單次問答：  
One-shot prompt:

```powershell
.\bin\llama-cli.exe -m "C:\path\model.gguf" -p "用繁體中文介紹台北" -n 256
```

加上 system prompt：  
Add a system prompt:

```powershell
.\bin\llama-cli.exe -m "C:\path\model.gguf" -cnv -sys "你是專業中文助理"
```

直接從 Hugging Face 下載執行：  
Download and run directly from Hugging Face:

```powershell
.\bin\llama-cli.exe -hf ggml-org/gemma-3-1b-it-GGUF
```

### 2. `llama-cli.exe` 常用參數 / Common `llama-cli.exe` Parameters

- `-m`
  指定本機 GGUF 模型路徑。  
  Specifies a local GGUF model path.

- `-hf <repo[:quant]>`
  從 Hugging Face 下載模型。  
  Downloads a model from Hugging Face.

- `-p`
  指定 prompt。  
  Sets the prompt text.

- `-sys`
  指定 system prompt。  
  Sets the system prompt.

- `-cnv`
  啟用聊天模式。  
  Enables conversation mode.

- `--chat-template NAME`
  指定聊天模板，例如 `chatml`。  
  Sets a chat template, such as `chatml`.

- `-c`
  指定 context size；本 launcher 預設是 `131072`，也可手動改成更小或更大。  
  Sets the context size; this launcher now defaults to `131072`, and you can still override it to smaller or larger values.

- `-n`
  指定最多生成幾個 token。`-1` 代表不限。  
  Sets the maximum number of generated tokens. `-1` means unlimited.

- `-t`
  指定 CPU threads 數量。  
  Sets the number of CPU threads.

- `-ngl` 或 `--gpu-layers`
  控制多少層放到 GPU，可用值通常是 `auto`、`all` 或數字。  
  Controls how many layers are offloaded to GPU. Common values are `auto`, `all`, or a number.

- `--temp`
  溫度，常見值 `0.2` 到 `1.0`。  
  Temperature, commonly between `0.2` and `1.0`.

- `--top-k`
  Top-k sampling，常見值如 `40`。  
  Top-k sampling, commonly `40`.

- `--top-p`
  Top-p sampling，常見值如 `0.9`、`0.95`。  
  Top-p sampling, commonly `0.9` or `0.95`.

- `--min-p`
  Min-p sampling。  
  Min-p sampling.

- `--grammar-file`
  用 grammar 限制輸出格式。  
  Uses a grammar file to constrain output.

- `-j` 或 `--json-schema`
  用 JSON Schema 限制輸出格式。  
  Uses JSON Schema to constrain output.

### 3. `llama-server.exe` 常用法 / Common `llama-server.exe` Usage

最基本開本機 API：  
Start the local API server:

```powershell
.\bin\llama-server.exe -m "C:\path\model.gguf" --port 8080 --gpu-layers auto
```

依你目前這台的模型路徑，實際可用：  
For your current machine and model path, you can use:

```powershell
.\bin\llama-server.exe -m "C:\Users\USER\Downloads\LLM\Qwen3.5-27B-Claude-4.6-Opus-Reasoning-Distilled-v2.gguf" --port 8080 --gpu-layers auto
```

### 4. `llama-server.exe` 常用參數 / Common `llama-server.exe` Parameters

- `-m`
  模型路徑。  
  Model path.

- `--host`
  綁定的主機位址，預設通常是 `127.0.0.1`。  
  Host address to bind to, commonly `127.0.0.1`.

- `--port`
  服務埠號，例如 `8080`。  
  Service port, such as `8080`.

- `-c`
  Context size。  
  Context size.

- `-np`
  平行 slot 數量。  
  Number of parallel slots.

- `-cb` / `--cont-batching`
  啟用 continuous batching，通常預設就有開。  
  Enables continuous batching, usually on by default.

- `--embedding`
  只提供 embedding 服務。  
  Restricts the server to embedding use.

- `--rerank`
  啟用 reranking endpoint。  
  Enables the reranking endpoint.

- `--api-key`
  設定 API key。  
  Sets an API key.

- `--metrics`
  啟用 metrics endpoint。  
  Enables the metrics endpoint.

- `--webui`
  啟用內建 Web UI。  
  Enables the built-in Web UI.

### 4A. `llama-server.exe` 常用參數中文版對照表 / Chinese Reference Table For Common `llama-server.exe` Options

如果你是透過 [Start_LCPP.ps1](PS1/Start_LCPP.ps1) 啟動，請先記住這件事：<br>
If you launch through [Start_LCPP.ps1](PS1/Start_LCPP.ps1), remember this first:

- `--model`
- `--port`
- `--gpu-layers`
- `--load-mode`
- `--threads`
- `--threads-batch`

以上這幾個建議用腳本自己的參數設定，不要從後面直傳。  
These should be configured through the wrapper script parameters, not forwarded as trailing arguments.

完整參數仍以這台已安裝版本的實際輸出為準：  
The complete parameter list still comes from the actual installed version on this machine:

```powershell
.\PS1\Start_LCPP.ps1 -LlamaHelp
```

下面這份是常見、實用、最值得記住的中文版對照：  
Below is a practical Traditional Chinese reference for the most useful options.

| 參數 | 類型 | 用途 | 常見值或範例 |
| --- | --- | --- | --- |
| `-m, --model FNAME` | 路徑 | 指定 GGUF 模型路徑 | `-m "C:\Models\a.gguf"` |
| `--host HOST` | 字串 | 指定綁定位址 | `127.0.0.1`, `0.0.0.0` |
| `--port PORT` | 整數 | 指定服務埠號 | `8080`, `8090` |
| `-c, --ctx-size N` | 整數 | 指定 context size；本 launcher 預設 `131072` | `131072`, `65536` |
| `-n, --predict N` | 整數 | 指定最多生成 token 數 | `256`, `512`, `-1` |
| `-t, --threads N` | 整數 | 指定生成階段 CPU threads | `8`, `12`, `-1` |
| `-tb, --threads-batch N` | 整數 | 指定 batch/prefill CPU threads | `8`, `16`, `-1` |
| `-ngl, --gpu-layers N` | `auto`、`all`、數字 | 控制放進 GPU 的層數 | `auto`, `all`, `35` |
| `-dev, --device <dev1,dev2,..>` | 字串 | 指定要用哪個裝置 | `CUDA0` |
| `-mg, --main-gpu INDEX` | 整數 | 指定主 GPU | `0` |
| `-fa, --flash-attn [on\|off\|auto]` | 列舉 | 控制 Flash Attention | `auto`, `on`, `off` |
| `-fit, --fit [on\|off]` | 列舉 | 自動調整未指定參數以塞進 VRAM | `on`, `off` |
| `-fitc, --fit-ctx N` | 整數 | `--fit` 可調整時的最小 context | `4096` |
| `-ctk, --cache-type-k TYPE` | 列舉 | 設定 KV cache 的 K 型別 | `f16`, `q8_0`, `q4_0` |
| `-ctv, --cache-type-v TYPE` | 列舉 | 設定 KV cache 的 V 型別 | `f16`, `q8_0`, `q4_0` |
| `-lm, --load-mode MODE` | 選項 | 統一控制模型載入模式 | `mmap`, `mmap+mlock`, `mlock`, `dio`, `none` |
| `--mmap`, `--no-mmap`, `--mlock`, `--direct-io` | 開關 | 已 deprecated 的相容旗標；改用 `--load-mode` | 僅供舊命令相容 |
| `-np, --parallel N` | 整數 | server slot 數量，可同時處理多請求；本 launcher 管理的 primary server 固定使用 `1` | `1` |
| `-cb, --cont-batching` | 開關 | 啟用 continuous batching | 預設通常開啟 |
| `--threads-http N` | 整數 | HTTP request 處理執行緒數 | `-1`, `4` |
| `--api-key KEY` | 字串 | 設定 API 金鑰驗證 | `my-secret-key` |
| `--metrics` | 開關 | 啟用 Prometheus metrics endpoint | `--metrics` |
| `--props` | 開關 | 啟用 `POST /props` | 進階用途 |
| `--slots`, `--no-slots` | 開關 | 是否暴露 slots 監控端點 | 預設通常開啟 |
| `--slot-save-path PATH` | 路徑 | 設定 slot KV cache 儲存路徑 | `.\slots` |
| `--path PATH` | 路徑 | 指定靜態檔案目錄 | `.\www` |
| `--api-prefix PREFIX` | 字串 | 幫整個 API 加前綴 | `/llm` |
| `--webui`, `--no-webui` | 開關 | 控制內建 Web UI | 預設通常開啟 |
| `--embedding` | 開關 | 只開 embedding 功能 | `--embedding` |
| `--rerank`, `--reranking` | 開關 | 啟用 rerank endpoint | `--rerank` |
| `--chat-template NAME` / `--chat-template-file PATH` | 字串 / 路徑 | 指定聊天模板；Tune And Launch 會列出 `chat template` 資料夾內的模板，留空時使用 GGUF metadata | `chatml`, `chat template\custom.jinja` |
| `--reasoning-format FORMAT` | 列舉 | 控制 reasoning/thinking 欄位格式 | `none`, `deepseek`, `deepseek-legacy` |
| `--reasoning-effort LEVEL` | 列舉 | 把思考策略等級傳給支援的聊天模板；Tune And Launch 可直接選擇 | `default`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max` |
| `--reasoning-budget N` | 整數 | 控制 thinking 額度 | `-1`, `0` |
| `--reasoning-preserve` / `--no-reasoning-preserve` | 開關 | 是否在完整多輪歷史中保留先前的 reasoning trace（需模板支援） | 預設開啟 |
| `-to, --timeout N` | 整數 | HTTP 讀寫逾時秒數 | `600` |
| `--list-devices` | 開關 | 列出可用裝置並退出 | `--list-devices` |
| `--version` | 開關 | 顯示版本資訊 | `--version` |
| `-h, --help` | 開關 | 顯示說明 | `--help` |

#### 常見直傳範例 / Common Forwarded Examples

透過腳本把 `ctx-size` 和 metrics 轉交給 `llama-server.exe`：  
Forward `ctx-size` and metrics through the wrapper:

```powershell
.\PS1\Start_LCPP.ps1 -Background --ctx-size 131072 --metrics
```

加上 API key：  
Add an API key:

```powershell
.\PS1\Start_LCPP.ps1 -Background --ctx-size 131072 --api-key my-secret-key --metrics
```

綁到區網位址讓其他裝置可連線：  
Bind to the LAN so other devices can connect:

```powershell
.\PS1\Start_LCPP.ps1 -Background --host 0.0.0.0 --ctx-size 131072 --api-key my-secret-key
```

#### 注意事項 / Notes

- `--host 0.0.0.0` 代表不只本機可以連線，請務必搭配 `--api-key`，並只在可信任網路使用。  
  `--host 0.0.0.0` exposes the server beyond localhost. Use it with `--api-key` and only on trusted networks.

- `--fit on` 對顯存較小的 GPU 很有幫助，但不是萬能；模型太大時仍可能載不動。  
  `--fit on` is helpful for smaller VRAM GPUs, but it cannot make an oversized model fit in every case.

- 如果你只是日常使用，最實用的額外參數通常是 `--ctx-size`、`--metrics`、`--api-key`、`--host`。  
  For everyday usage, the most useful extra forwarded options are usually `--ctx-size`, `--metrics`, `--api-key`, and `--host`.

### 4B. 雙 GPU 搬機設定範本 / Dual GPU Migration Templates

如果之後把這整包搬到另一台雙顯示卡電腦，最常需要調整的是：  
If you move this package to another computer with two GPUs, the most common settings you will need to adjust are:

- `-ModelPath`
- `-GpuLayers`
- `-Threads`
- `-ThreadsBatch`
- `--device`
- `--split-mode`
- `--tensor-split`
- `--ctx-size`
- `--fit`
- `--fit-target`

第一步先確認新電腦能看到哪些裝置：  
First, check which devices are visible on the new computer:

```powershell
.\bin\llama-server.exe --list-devices
```

如果有看到像 `CUDA0`、`CUDA1`，表示這包可以辨識兩張 CUDA 顯卡。  
If you see entries such as `CUDA0` and `CUDA1`, this package can detect both CUDA GPUs.

#### 範本 1：先求穩定的雙 GPU 起始設定 / Template 1: Safe Starting Point For Dual GPU

適合剛搬機時先確認能不能正常啟動。  
Use this first after migration to confirm the server starts cleanly.

```powershell
.\PS1\Start_LCPP.ps1 `
  -Background `
  -ModelPath "D:\Models\your-model.gguf" `
  -GpuLayers auto `
  --device CUDA0,CUDA1 `
  --split-mode layer `
  --ctx-size 131072 `
  --fit on
```

說明：  
Notes:

- `-GpuLayers auto` 先讓程式自動決定 offload 層數。  
  `-GpuLayers auto` lets the program decide the offload depth first.

- `--split-mode layer` 是雙 GPU 最常見的起手式。  
  `--split-mode layer` is the most common dual GPU starting mode.

- `--fit on` 對剛搬到新硬體時很有幫助。  
  `--fit on` is very useful when moving to new hardware.

#### 範本 2：兩張卡顯存接近時 / Template 2: When Both GPUs Have Similar VRAM

適合兩張卡規格接近，例如 `12 GB + 12 GB`。  
Use this when both GPUs are similar, for example `12 GB + 12 GB`.

```powershell
.\PS1\Start_LCPP.ps1 `
  -Background `
  -ModelPath "D:\Models\your-model.gguf" `
  -GpuLayers all `
  --device CUDA0,CUDA1 `
  --split-mode layer `
  --tensor-split 1,1 `
  --ctx-size 131072 `
  --fit on
```

說明：  
Notes:

- `--tensor-split 1,1` 代表大致平均分配。  
  `--tensor-split 1,1` means an approximately even split.

雙 GPU 的 Smart VRAM 模式預設使用 `--device CUDA1,CUDA0`，讓第二張實體卡成為主要裝置；tensor split 也會依這個裝置順序重新計算。這會連同 mmproj、KV cache、MTP 與部分中間運算一起移到新的主要裝置，而不是只移動 mmproj。

- 如果啟動失敗，可以先退回 `-GpuLayers auto` 或把 `--ctx-size` 從 `131072` 降到 `65536`。  
  If startup fails, first fall back to `-GpuLayers auto` or reduce `--ctx-size` from `131072` to `65536`.

#### 本機已驗證預設 / Local Verified Preset

這台雙 `RTX 5070 Ti 16 GB`、模型 `Qwen3.6-27B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf` 的目前穩定高水位，是：
The current stable high-water preset on this dual `RTX 5070 Ti 16 GB` machine for `Qwen3.6-27B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf` is:

```powershell
.\start_qwen27b_iq4xs_dual_full.cmd
```

這個 wrapper 目前固定使用：
This wrapper currently pins:

- `--split-mode layer`
- `--tensor-split 1,1`
- `--ctx-size 163840`
- `--fit-target 128`
- `--cache-ram 0`
- `mmproj-Qwen3.6-27B-Uncensored-HauhauCS-Aggressive-f16.gguf`

`180224` 雖然可啟動，但在這台機器上會讓 `nvidia-smi` 的 GPU0 記憶體回報變得不可信，所以暫時不列為穩定預設。  
`180224` can start on this machine, but it makes GPU0 memory reporting from `nvidia-smi` unreliable, so it is not treated as the stable default for now.

對應的 `Q6_K_P` 版本也已經另外做成一個獨立 preset：  
The corresponding `Q6_K_P` build also has its own separate preset:

```powershell
.\start_qwen27b_q6kp_dual_full.cmd
```

這組目前固定使用：
This preset currently pins:

- `--split-mode layer`
- `--tensor-split 1,1`
- `--ctx-size 98304`
- `--fit-target 128`
- `--cache-ram 0`
- `mmproj-Qwen3.6-27B-Uncensored-HauhauCS-Aggressive-f16.gguf`

同樣的 `Q6_K_P` 在這台雙 `RTX 5070 Ti 16 GB` 上，`131072` 和 `163840` 都會在 GPU1 OOM，所以目前穩定值先停在 `98304`。  
On this dual `RTX 5070 Ti 16 GB` machine, the same `Q6_K_P` build runs out of memory on GPU1 at both `131072` and `163840`, so the stable value is currently kept at `98304`.

#### MTP 啟動 / MTP Startup

現在 `Start_LCPP.ps1` 會自動辨識支援 MTP 的 GGUF。除了原本檔名、`id` 或 `path` 含有 `Qwen3.6` 與 `MTP` 的模型，也支援新版 `llama.cpp` 的 Gemma 4 QAT/MTP 形式：主模型是 `qat.gguf`、旁邊另有 `mtp.gguf` drafter，或直接選到完整單檔 `mtp.gguf`。  
`Start_LCPP.ps1` now auto-detects MTP-capable GGUFs. In addition to the existing `Qwen3.6` + `MTP` filename, `id`, or `path` detection, it supports the newer `llama.cpp` Gemma 4 QAT/MTP layout: a `qat.gguf` target with a neighboring `mtp.gguf` drafter, or a complete single-file `mtp.gguf`.

如果你是走 `Tune And Launch`，可以直接在矩陣裡切換 `MTP` 開或關，並設定 `SPEC_DRAFT_N_MAX`、draft GPU layers、draft device 與 draft K/V cache。Gemma 4 MTP 預設為 `4`，其他 MTP 模型跟隨目前 llama.cpp 預設 `3`；建議再與較保守的 `2` 做相同提示詞 A/B 測試。

If you launch through `Tune And Launch`, you can toggle `MTP` and independently set `SPEC_DRAFT_N_MAX`, draft GPU layers, draft device, and draft K/V cache. Gemma 4 MTP defaults to `4`; other MTP models follow the current llama.cpp default of `3`, which should be A/B tested against the conservative value `2`.

同一個矩陣現在也加入了 `Reasoning`、`Thinking Level`、`Think Token Budget` 與 `Preserve Reasoning`。`Reasoning` 對應 `--reasoning auto|on|off`；`Thinking Level` 對應 `--reasoning-effort`，可選 `default`、`minimal`、`low`、`medium`、`high`、`xhigh`、`max`。切換等級時會自動套用建議的 `Think Token Budget`：`default→Auto`、`minimal/low→Low (1024)`、`medium→Medium (4096)`、`high/xhigh→High (8192)`、`max→Max (-1)`；套用後仍可單獨修改預算。`Preserve Reasoning` 可選 auto/on/off，分別代表不傳旗標、`--reasoning-preserve`、`--no-reasoning-preserve`。
The same matrix now includes `Reasoning`, `Thinking Level`, `Think Token Budget`, and `Preserve Reasoning`. `Reasoning` maps to `--reasoning auto|on|off`; `Thinking Level` maps to `--reasoning-effort` with `default`, `minimal`, `low`, `medium`, `high`, `xhigh`, and `max`. Changing the level automatically applies its recommended `Think Token Budget`: `default→Auto`, `minimal/low→Low (1024)`, `medium→Medium (4096)`, `high/xhigh→High (8192)`, and `max→Max (-1)`; the budget remains independently editable afterwards. `Preserve Reasoning` offers auto/on/off, which emit no flag, `--reasoning-preserve`, and `--no-reasoning-preserve`, respectively.

調校矩陣會在卡片下方顯示目前值、全部可選值、目前所選值的個別意義、欄位用途與建議；切換 choice 後，選項意義會立即更新。每頁卡片數會依終端高度自動調整，讓詳細說明保留足夠空間。
Below the tuning cards, the matrix shows the current value, all available choices, the meaning of the selected choice, field purpose, and recommendation. The option explanation updates immediately when a choice changes. The number of cards per page adapts to terminal height so the detailed help remains visible.

所有支援 MTP 的模型都會自動補上：  
For every supported MTP model, the launcher auto-adds:

- `--spec-type draft-mtp`
- `--spec-draft-n-max 4` for Gemma 4 MTP, otherwise `3`
- `--spec-draft-ngl auto`
- `--flash-attn on`

The tuning matrix also exposes these optional b10199 draft-context controls without forcing non-default values:

- `--spec-draft-device`
- `--spec-draft-type-k`
- `--spec-draft-type-v`

Keep the device and draft K/V fields blank for the server defaults. Change one factor at a time and compare generation throughput, draft acceptance, per-GPU VRAM, and long-output stability.

Gemma 4 QAT/MTP 若主模型旁邊有 `mtp*.gguf` sidecar，launcher 也會自動補上 `--spec-draft-model <sidecar>`，例如 `mtp-gemma-4-12B-it.gguf`。  
For Gemma 4 QAT/MTP layouts with a neighboring `mtp*.gguf` sidecar, the launcher also auto-adds `--spec-draft-model <sidecar>`, for example `mtp-gemma-4-12B-it.gguf`.

特殊 FastMTP 版可在矩陣中選擇 `FastMTP (bin_fast)`，將 `Speculative Decode` 設成 `draft-mtp`，並明確指定相符的 `Draft Model`。即使主 GGUF 也帶有內嵌 MTP metadata，明確選取的外接 sidecar 仍會保留；留空時則繼續使用安全的內嵌 MTP 預設。
For a specialized FastMTP build, select `FastMTP (bin_fast)`, choose `draft-mtp`, and explicitly set the matching `Draft Model`. An explicitly selected external sidecar is preserved even when the target GGUF also carries embedded MTP metadata; leaving it blank keeps the safer embedded-MTP default.

Qwen3.6 MTP 另外保留原本的專屬預設：  
Qwen3.6 MTP also keeps its previous model-specific defaults:

- `--cache-type-k q8_0`
- `--cache-type-v q8_0`
- `--jinja`
- `--temp 1.0`
- `--top-p 0.95`
- `--top-k 20`
- `--min-p 0.00`
- `--presence-penalty 1.5`
- `--repeat-penalty 1`

MTP 專屬旗標只會套用在偵測為支援 MTP 的 GGUF 上；一般非 MTP GGUF 不會被強行加上 `MTP` 參數，避免啟動失敗。採樣預設仍可在命令列或微調選單覆寫。  
MTP-specific flags only apply to GGUFs detected as MTP-capable. Regular non-MTP GGUFs are left alone so the launcher does not force incompatible `MTP` flags. Sampling defaults can still be overridden through command-line arguments or the tuning menu.

這台機器另外補了兩個可直接雙擊的雙 GPU MTP preset：  
This machine now also includes two double-click dual-GPU MTP presets:

```powershell
.\start_qwen27b_mtp_q5xl_dual.cmd
.\start_qwen27b_mtp_q8_dual.cmd
```

目前這兩個 preset 預設走純文字 MTP 路徑，不主動掛 `mmproj`。如果你之後要測圖片輸入，再額外補 `-VisionMmprojPath` 或在互動式選單裡手動指定。  
These presets currently use a text-first MTP path and do not attach `mmproj` by default. If you want to test image input later, add `-VisionMmprojPath` explicitly or choose an `mmproj` manually from the interactive launcher.

#### 範本 3：兩張卡顯存不同時 / Template 3: When The GPUs Have Different VRAM Sizes

適合像 `12 GB + 8 GB`、`24 GB + 12 GB` 這種組合。  
Use this for mixed setups such as `12 GB + 8 GB` or `24 GB + 12 GB`.

```powershell
.\PS1\Start_LCPP.ps1 `
  -Background `
  -ModelPath "D:\Models\your-model.gguf" `
  -GpuLayers all `
  --device CUDA0,CUDA1 `
  --split-mode layer `
  --tensor-split 3,2 `
  --ctx-size 131072 `
  --fit on
```

說明：  
Notes:

- `--tensor-split 3,2` 只是示例，意思是依顯存大小做比例分配。  
  `--tensor-split 3,2` is only an example and represents a proportional split based on VRAM size.

- 如果是 `24 GB + 12 GB`，可以先試 `2,1`。  
  For `24 GB + 12 GB`, a good first try is `2,1`.

- 如果是 `16 GB + 8 GB`，可以先試 `2,1`。  
  For `16 GB + 8 GB`, you can also start with `2,1`.

#### 範本 4：要讓區網其他設備連線時 / Template 4: For LAN Access

如果新電腦是要當家中或辦公室共用主機，可用下面這種方式。  
If the new computer will serve as a shared host on your home or office network, use a setup like this.

```powershell
.\PS1\Start_LCPP.ps1 `
  -Background `
  -ModelPath "D:\Models\your-model.gguf" `
  -GpuLayers auto `
  --device CUDA0,CUDA1 `
  --split-mode layer `
  --ctx-size 131072 `
  --fit on `
  --host 0.0.0.0 `
  --api-key your-secret-key `
  --metrics
```

注意：  
Notes:

- 不要把 `0.0.0.0` 裸露在不可信任網路上。  
  Do not expose `0.0.0.0` on untrusted networks.

- 開放區網存取時，建議一定要搭配 `--api-key`。  
  When exposing the server to the LAN, it is strongly recommended to use `--api-key`.

#### 搬機後建議調整順序 / Recommended Tuning Order After Migration

1. 先跑 `.\bin\llama-server.exe --list-devices`
2. 先用 `-GpuLayers auto`
3. 再加上 `--device CUDA0,CUDA1`
4. 再加上 `--split-mode layer`
5. 如果啟動失敗，再把 `--ctx-size` 從 `131072` 往下調
6. 最後才微調 `--tensor-split`

1. Run `.\bin\llama-server.exe --list-devices`
2. Start with `-GpuLayers auto`
3. Then add `--device CUDA0,CUDA1`
4. Then add `--split-mode layer`
5. If startup fails, lower `--ctx-size` from `131072`
6. Tune `--tensor-split` last

### 5. 用 API 測試 `llama-server` / Testing `llama-server` With The API

查目前載入模型：  
Check the currently loaded model:

```powershell
Invoke-RestMethod http://127.0.0.1:8080/v1/models
```

用 PowerShell 呼叫 chat completions：  
Call chat completions from PowerShell:

```powershell
$body = @{
  model = "Qwen3.5-27B-Claude-4.6-Opus-Reasoning-Distilled-v2.gguf"
  messages = @(
    @{ role = "user"; content = "請用繁體中文自我介紹" }
  )
  temperature = 0.7
} | ConvertTo-Json -Depth 6

Invoke-RestMethod `
  -Uri "http://127.0.0.1:8080/v1/chat/completions" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body
```

### 6. `llama-quantize.exe` 常用法 / Common `llama-quantize.exe` Usage

基本語法：  
Basic syntax:

```powershell
.\bin\llama-quantize.exe input-f16.gguf output.gguf Q4_K_M 8
```

範例：  
Example:

```powershell
.\bin\llama-quantize.exe model-f16.gguf model-q4km.gguf Q4_K_M 8
```

常見量化類型：  
Common quantization types:

- `Q4_K_M`
  常見平衡點，速度、大小、品質通常較均衡。  
  A common balance point for speed, size, and quality.

- `Q5_K_M`
  品質較高，但檔案也更大。  
  Higher quality, but larger file size.

- `Q8_0`
  更接近高精度，但資源需求更高。  
  Closer to high precision, but requires more resources.

- `F16` / `BF16`
  高精度格式。  
  High precision formats.

- `COPY`
  不量化，只做複製或格式處理。  
  No quantization, only copying or format handling.

注意：  
Notes:

- 最好從 `F16`、`BF16` 或 `F32` 來源量化。  
  It is best to quantize from `F16`, `BF16`, or `F32`.

- 不建議從已量化模型再反覆量化。  
  Re-quantizing an already quantized model is generally not recommended.

### 7. 結構化輸出 / Structured Output

用 JSON Schema 限制輸出：  
Constrain output with JSON Schema:

```powershell
.\bin\llama-cli.exe -m "C:\path\model.gguf" -p "輸出一個人物 JSON" -j "{ \"type\": \"object\" }"
```

用 grammar 限制輸出：  
Constrain output with a grammar:

```powershell
.\bin\llama-cli.exe -m "C:\path\model.gguf" --grammar-file ".\grammars\json.gbnf" -p "輸出 JSON"
```

### 8. 依這台機器的建議 / Recommendations For This Machine

因為這台是 RTX 5070 Ti，VRAM 為 16 GB，建議先這樣用：  
Because this machine uses an RTX 5070 Ti with 16 GB VRAM, start with these recommendations:

- `--gpu-layers auto`
  先讓程式自動決定，不要一開始就用 `all`。  
  Let the program decide automatically instead of forcing `all` at the beginning.

- `-c 131072`
  目前 launcher 的統一起手預設就是 `131072`；如果顯存或穩定性不夠，再往下調整。  
  The launcher now uses `131072` as the unified starting default; only lower it if VRAM headroom or stability is insufficient.

- CPU threads 不確定時，先讓目前腳本自動處理。  
  If you are unsure about CPU threads, let the current launcher script choose them automatically first.

- 平常要穩定開 API，優先使用 [Start_LCPP.ps1](PS1/Start_LCPP.ps1)。<br>
  For stable day-to-day API serving, prefer [Start_LCPP.ps1](PS1/Start_LCPP.ps1).

### 9. 最常用速查 / Most Useful Quick Commands

```powershell
.\bin\llama-cli.exe --help
.\bin\llama-server.exe --help
.\bin\llama-server.exe --version
.\bin\llama-server.exe --list-devices
.\bin\llama-server.exe -m "C:\path\model.gguf" --port 8080 --gpu-layers auto
.\bin\llama-cli.exe -m "C:\path\model.gguf" -cnv
.\bin\llama-quantize.exe input-f16.gguf output.gguf Q4_K_M 8
```

### 10. 官方參考 / Official References

- [llama.cpp README](https://github.com/ggml-org/llama.cpp#quick-start)
- [llama-server README](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
- [GBNF Guide](https://github.com/ggml-org/llama.cpp/blob/master/grammars/README.md)
- [llama-quantize README](https://github.com/ggml-org/llama.cpp/blob/master/tools/quantize/README.md)

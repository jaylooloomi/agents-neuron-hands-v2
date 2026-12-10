# CLAUDE.md

hands v2（Agents Neuron Hands）工具專案：把工作經驗、操作習慣、規範與流程／SOP 沉澱成可追溯、可重用、可修訂的成果。

## 接續工作先讀

1. [PROGRESS.md](PROGRESS.md)：交付對照、證據、阻塞與下一步。
2. [docs/開發Agent閱讀指南.md](docs/開發Agent閱讀指南.md) 與 [docs/confirmed-decisions.md](docs/confirmed-decisions.md)：產品規格（planning 交接版本）。
3. [docs/dev/engineering-decisions.md](docs/dev/engineering-decisions.md)：已採用的工程細節。

## 開發

```bash
uv venv .venv --python 3.14 && uv pip install --python .venv/Scripts/python.exe -e ".[dev]"
.venv/Scripts/python.exe -m pytest -q
```

- 程式：`src/hands/`（core 規則、storage、cache、api、sync、cli）；skills 原稿：`skills/`；測試：`tests/`。
- 業務規則只寫在 core，API 與 CLI 不重複實作。

## 規則

- 在 `feature/hands-v2` 分支提交；合併主分支、推送工具程式碼需使用者另行授權。
- 測試一律用隔離的 HANDS_HOME、CLAUDE_CONFIG_DIR 與本機 bare Git 遠端；不得把測試內容推到正式資料遠端。
- 不啟用未指定的排程或開機自啟；首階段不接 hooks、不做工作中自動載入、不做跨機寫入。
- skill 文字使用繁體中文；宿主無法驗證時標明未驗證，不用模擬測試冒充宿主驗收。

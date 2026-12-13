#!/usr/bin/env python3
"""在隔離的 HANDS_HOME 建立與設計圖（01｜三欄工作台）相同的範例資料，供瀏覽器驗收用。

    .venv/Scripts/python.exe scripts/mockup_fixture.py --home <空的資料夾>
    .venv/Scripts/hands.exe ui --home <同一個資料夾> --no-open

加上 --sessions <空的資料夾> 時，另外在那裡（當成 CLAUDE_CONFIG_DIR）寫示意對話並建立處理紀錄，
給「已沉澱的對話」驗收用（scripts/mockup_sessions.py）；啟動服務時要把 CLAUDE_CONFIG_DIR 設成同一個資料夾。

- 拒絕 ~/.hands（正式資料），也拒絕已經有成果的工作庫。
- 服務埠設 0，由系統分配，不和正式服務的 48731 衝突。
- 同步接本機 bare Git 遠端：home 旁邊的 mockup-remote.git；資料專案放在 home 底下。服務啟動後會快照並推送，
  頂部才會顯示「已同步」。
- 成果用 HandsCore 建立（業務規則在 core）：共 154 筆，類型與領域的數量和設計圖相同。
  示意用的填充成果先建；設計圖的四張卡片最後依序建立；「資料修改前的一致備份流程」再修訂成第 2 版，
  並做 56 次任務讀取。
- 所有內容都是示意文字，不含真實對話（docs/dev/specs/frontendspec.md 第 8 節）。
"""

from __future__ import annotations

import argparse
import random
import sqlite3
import sys
import time
import uuid
from contextlib import closing
from pathlib import Path

from hands.config import default_config, write_config
from hands.core.service import HandsCore
from hands.paths import MEMORY_REPO_DIRNAME, HomeLayout
from hands.storage import schema
from hands.sync import git, repo
from mockup_sessions import SampleSessions

KIND_COUNTS = {"experience": 79, "preference": 27, "standard": 16, "procedure": 32}
DOMAIN_COUNTS = {
    "engineering": 42,
    "research": 18,
    "product": 20,
    "market": 12,
    "business": 17,
    "management": 24,
    "operations": 21,
}
KIND_LABELS = {"experience": "經驗", "preference": "偏好與習慣", "standard": "規範與標準", "procedure": "流程"}
DOMAIN_NAMES = dict(schema.INITIAL_DOMAINS)
BASES = ("observation", "user_directive", "inference")
TASK_READS = 56
SEED = 20261213

BACKUP_STEPS = (
    "## 目標\n"
    "在進行資料修改前，先完成一致且可還原的備份，確保發生錯誤時能快速恢復，降低資料風險。\n"
    "\n"
    "## 操作步驟\n"
    "1. **確認變更範圍：**釐清要修改的資料範圍、影響面與預期結果。\n"
    "2. **建立備份：**依資料類型採取適當方式備份（例如：資料庫快照、匯出檔、版本標記）。\n"
    "3. **執行修改：**依計畫進行資料修改，並記錄關鍵操作（時間、範圍、執行者、變更內容）。\n"
    "4. **驗證與保留：**檢查修改結果是否符合預期，並保留備份至約定的保存期限。\n"
    "\n"
    "```sql\n"
    "-- 範例：修改前先建立備份表（以資料庫為例）\n"
    "CREATE TABLE users_backup_20250126 AS\n"
    "SELECT * FROM users;\n"
    "```\n"
)
BACKUP_CHECKPOINTS = (
    "\n"
    "## 檢查點\n"
    "- [x] 已確認變更範圍與影響。\n"
    "- [x] 已完成備份，且可還原驗證。\n"
    "- [x] 修改後已驗證結果正確。\n"
    "- [x] 備份已依規定保存（含保存位置與期限）。\n"
)

# 設計圖的四張卡片，依建立順序排列；清單依更新時間由新到舊，所以最後建立的排第一。
MOCKUP_CARDS = (
    {
        "title": "交付前確認測試結果",
        "summary": "在正式交付或發布前，先確認關鍵測試（如單元、整合與主要情境）已通過，並記錄結果，降低回溯成本。",
        "keywords": ["交付", "測試結果", "發布前檢查"],
        "kind": "experience",
        "domain": "engineering",
        "content_md": (
            "## 背景\n"
            "曾在測試還沒全部通過時交付，事後才發現主要情境失敗，回溯與修正的成本很高。\n"
            "\n"
            "## 做法\n"
            "1. 交付前列出關鍵測試：單元、整合與主要使用情境。\n"
            "2. 逐項執行並記錄結果；有失敗就先修正，不帶著失敗交付。\n"
            "3. 把測試結果附在交付說明中。\n"
            "\n"
            "## 結果\n"
            "交付後需要回溯的情況明顯減少。\n"
        ),
        "applies_when": "正式交付或發布前。",
        "basis": "observation",
        "suggested_prompt": "交付前照這筆經驗列出關鍵測試並逐項執行；全部通過後再交付，並把測試結果附在交付說明中。",
    },
    {
        "title": "先列選項，再比較取捨",
        "summary": "面對方案選擇時，先完整列出可行選項，再從關鍵面向（價值、成本、風險、時間）進行比較與取捨。",
        "keywords": ["方案比較", "取捨", "決策"],
        "kind": "preference",
        "domain": "product",
        "content_md": (
            "## 習慣\n"
            "做決定前先把可行選項全部列出來，不急著採用第一個想到的方案。\n"
            "\n"
            "## 比較面向\n"
            "- 價值\n"
            "- 成本\n"
            "- 風險\n"
            "- 時間\n"
        ),
        "applies_when": "需要在多個方案之間做選擇時。",
        "basis": "user_directive",
    },
    {
        "title": "API 路由命名與驗證",
        "summary": "定義 API 路由的命名規則與驗證做法，提升可讀性、一致性與安全性。",
        "keywords": ["API", "路由", "命名", "輸入驗證"],
        "kind": "standard",
        "domain": "engineering",
        "content_md": (
            "## 命名\n"
            "- 路由用小寫英文與連字號，資源名稱用複數。\n"
            "- 版本放在路徑開頭，例如 `/v1/`。\n"
            "\n"
            "## 驗證\n"
            "- 所有輸入在進入業務邏輯前先驗證。\n"
            "- 驗證失敗時回傳一致的錯誤格式，並指出是哪個欄位。\n"
        ),
        "applies_when": "新增或修改 API 路由時。",
        "basis": "user_directive",
    },
    {
        "title": "資料修改前的一致備份流程",
        "summary": "在進行資料修改（如批次更新、結構調整、刪除）前，確保有一致、可還原的備份，以降低風險並提升復原效率。",
        "keywords": ["資料備份", "資料修改", "還原", "風險控制", "變更管理"],
        "kind": "procedure",
        "domain": "engineering",
        "content_md": BACKUP_STEPS,
        "applies_when": (
            "對正式或共用的資料進行大範圍修改（更新、刪除、結構調整）\n"
            "高風險或難以即時驗證結果的資料變更\n"
            "需要保留修改前版本以便追溯或回復"
        ),
        "basis": "observation",
        "suggested_prompt": (
            "照這筆流程，先確認變更範圍並建立可還原的備份，再執行資料修改；"
            "每一步完成後檢查結果，最後依檢查點逐項回報。"
        ),
    },
)


def fail(message: str) -> int:
    print(f"錯誤：{message}", file=sys.stderr)
    return 1


def source(number: int) -> dict[str, str]:
    return {"agent_tool": "claude-code", "session_id": f"mockup-session-{number:04d}", "session_title": "示意對話"}


def filler_pairs() -> list[tuple[str, str]]:
    """填充成果的（類型, 領域）：總數扣掉設計圖四張卡片之後，各自的數量。"""
    kinds = dict(KIND_COUNTS)
    domains = dict(DOMAIN_COUNTS)
    for card in MOCKUP_CARDS:
        kinds[card["kind"]] -= 1
        domains[card["domain"]] -= 1
    kind_list = [kind for kind, count in kinds.items() for _ in range(count)]
    domain_list = [domain for domain, count in domains.items() for _ in range(count)]
    rng = random.Random(SEED)
    rng.shuffle(kind_list)
    rng.shuffle(domain_list)
    return list(zip(kind_list, domain_list, strict=True))


def filler(number: int, kind: str, domain: str, source_of=source) -> dict:
    label = KIND_LABELS[kind]
    name = DOMAIN_NAMES[domain]
    payload = {
        "request_id": str(uuid.uuid4()),
        "title": f"示意{label}：{name}範例 {number:03d}",
        "summary": "示意用的範例成果，只用來重現設計圖上的類型與領域數量，內容沒有實際意義。",
        "keywords": ["示意", label, name],
        "kind": kind,
        "domain": domain,
        "content_md": f"## 說明\n這是第 {number:03d} 筆示意成果，用來重現設計圖上的類型與領域數量。\n",
        "applies_when": "瀏覽器驗收時，用來填滿清單與數量。",
        "basis": BASES[number % len(BASES)],
        "sources": [source_of(number)],
    }
    if kind in ("procedure", "experience"):  # 新增流程或經驗時，建議 prompt 必填
        payload["suggested_prompt"] = "這是示意用的建議 prompt，只用來填滿畫面。"
    return payload


def count_memories(db_path: Path) -> int:
    with closing(sqlite3.connect(db_path)) as conn:
        return conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]


def prepare_sync(home: Path) -> tuple[Path, Path]:
    """建立本機 bare 遠端與資料專案；遠端已存在時拒絕，避免混進上一次的快照。"""
    remote = home.parent / "mockup-remote.git"
    if remote.exists():
        raise SystemExit(fail(f"{remote} 已存在；請先刪除，或換一個 --home。"))
    result = git.run_git(None, "init", "--bare", "-b", "main", str(remote))
    if not result.ok:
        raise SystemExit(fail(f"無法建立本機遠端：{result.output}"))
    repo_dir = home / MEMORY_REPO_DIRNAME
    repo.clone(str(remote), repo_dir)
    for key, value in (("user.name", "hands-mockup"), ("user.email", "hands-mockup@example.invalid")):
        git.run_git(repo_dir, "config", key, value)
    repo.ensure_structure(repo_dir, "main")
    return remote, repo_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="在隔離的 HANDS_HOME 建立與設計圖相同的範例資料")
    parser.add_argument("--home", required=True, help="範例用的 HANDS_HOME；不能是 ~/.hands")
    parser.add_argument("--sessions", metavar="CLAUDE_CONFIG_DIR", help="另外寫示意對話與處理紀錄（已沉澱的對話）；要用空的資料夾，不能是 ~/.claude")
    args = parser.parse_args(argv)

    home = Path(args.home).expanduser().resolve()
    production = (Path.home() / ".hands").resolve()
    if home == production or production in home.parents:
        return fail(f"{home} 是正式資料的位置，不能放範例資料。")
    layout = HomeLayout(home)
    if layout.db_path.exists() and count_memories(layout.db_path) > 0:
        return fail(f"{layout.db_path} 已經有成果；範例資料只寫進空的工作庫。")
    samples = None
    if args.sessions:
        try:
            samples = SampleSessions(Path(args.sessions).expanduser().resolve())
        except ValueError as exc:
            return fail(str(exc))

    layout.ensure_dirs()
    remote, repo_dir = prepare_sync(home)
    config = default_config()
    config["memory_repo_dir"] = str(repo_dir)
    config["memory_remote"] = str(remote)
    config["skills_dir"] = str(home / "skills")
    config["service"]["port"] = 0
    write_config(layout, config)
    if not layout.db_path.exists():
        schema.initialize(layout.db_path)

    if samples:
        samples.write()  # 本機遠端建好之後才寫，失敗時不會留下寫了一半的示意對話
    core = HandsCore(layout.db_path)
    for number, (kind, domain) in enumerate(filler_pairs(), start=1):
        core.create(filler(number, kind, domain, samples.filler_source if samples else source))

    created = []
    for index, card in enumerate(MOCKUP_CARDS, start=1):
        time.sleep(0.02)  # 讓更新時間有先後，清單順序才和設計圖相同
        origin = samples.card_source(index) if samples else source(900 + index)
        result = core.create({**card, "request_id": str(uuid.uuid4()), "sources": [origin]})
        created.append(result["id"])

    backup_id = created[-1]
    time.sleep(0.02)
    core.update(
        backup_id,
        {
            "request_id": str(uuid.uuid4()),
            "expected_revision": 1,
            "changes": {"content_md": BACKUP_STEPS + BACKUP_CHECKPOINTS},
            "change_reason": "補上檢查點",
        },
    )
    for _ in range(TASK_READS):
        core.get({"ids": [backup_id], "purpose": "task", "request_id": str(uuid.uuid4())})

    counts = None
    if samples:
        samples.record(core)
        counts = samples.check(core)

    total = count_memories(layout.db_path)
    print(f"範例資料已建立：{total} 筆成果。")
    print(f"HANDS_HOME：{home}")
    print(f"本機遠端：{remote}")
    print(f"「{MOCKUP_CARDS[-1]['title']}」：{backup_id}（第 2 版，任務讀取 {TASK_READS} 次）")
    print(f"啟動畫面：hands ui --home \"{home}\" --no-open")
    if counts:
        print(f"已沉澱的對話：{counts['all']} 段（有新訊息 {counts['new_messages']}、沒有新訊息 {counts['no_new']}、"
              f"紀錄檔已不在 {counts['file_missing']}、無法判斷 {counts['unknown']}）")
        print(f"CLAUDE_CONFIG_DIR：{samples.root}（啟動服務前設成這個資料夾）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

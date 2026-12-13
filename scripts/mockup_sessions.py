"""mockup_fixture.py 的 --sessions：在隔離的 CLAUDE_CONFIG_DIR 寫示意對話，並建立處理紀錄（0.3.3「已沉澱的對話」）。

內容都是虛構的示意文字，不含真實對話（frontendspec 第 8 節）。處理紀錄照實際的流程建立：
- 批次沉澱：建立批次工作，再把每個項目標為 done（core.batches，等同 POST v1/batches 與 PATCH .../items）。
- 單次沉澱：記一筆處理紀錄（core.sessions.record，等同 POST v1/sessions/claude-code/<id>/progress）。

6 段示意對話涵蓋每一種狀態（frontendspec 第 14 節）：
- api：批次處理，之後只多了宿主寫的紀錄（工具結果、提醒）→ 沒有新訊息；
- backup：批次處理，之後使用者又問了 3 次 → 有 3 則新訊息（最後處理，清單第一筆，寬版會自動選它）；
- tests：單次沉澱 → 沒有新訊息；
- migration：批次處理後紀錄檔被刪掉 → 紀錄檔已不在；
- options：沒有處理紀錄，只出現在成果的來源裡 → 依成果來源推定、沒有新訊息；
- legacy session 01：session ID 不是一般的格式 → 無法判斷。
另外 6 段較早的對話只出現在成果來源裡，給填充成果當來源，讓清單不只 6 筆。
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from hands.core import transcripts

AGENT_TOOL = "claude-code"
NAMESPACE = uuid.UUID("5d0b8f0e-3c1a-4f2e-9b7d-2a6c1e4f8b93")  # 固定的命名空間：重跑時 session ID 相同
JOB_TITLE = "昨天的對話"
LEGACY_ID = "legacy session 01"
LEGACY_TITLE = "早期匯入的對話"

# 名稱 → （標題、專案資料夾、幾天前、對話）
SESSIONS: dict[str, tuple[str, str, int, tuple[tuple[str, str], ...]]] = {
    "api": (
        "整理 API 路由的命名與驗證規則",
        "D:/work/orders-api",
        1,
        (
            ("user", "訂單 API 的路由命名不一致，幫我整理一套規則。"),
            ("assistant", "我先列出現有的路由，再依資源與動作分類，找出不一致的地方。"),
            ("user", "路徑要用複數名詞，還是把動作寫進路徑？"),
            ("assistant", "資源用複數名詞，動作交給 HTTP 方法；只有不屬於任何資源的操作才用動詞。"),
            ("user", "輸入驗證的規則也一起寫進去。"),
            ("assistant", "已整理成路由命名與驗證的規則，包含錯誤回應的格式。"),
        ),
    ),
    "backup": (
        "資料修改前的備份與還原演練",
        "D:/work/data-tools",
        1,
        (
            ("user", "這次要批次修正客戶資料，動手前先幫我做備份。"),
            ("assistant", "先確認要改的範圍，再建立一致的快照，並記下還原方式。"),
            ("user", "快照做完，要怎麼確認真的能還原？"),
            ("assistant", "在測試環境還原一次，比對筆數與檢查碼。"),
            ("user", "好，照這個流程做。"),
            ("assistant", "備份與還原演練都完成了，可以開始修改。"),
        ),
    ),
    "tests": (
        "交付前的測試檢查清單",
        "D:/work/orders-api",
        2,
        (
            ("user", "交付前要檢查哪些測試結果？幫我列一份清單。"),
            ("assistant", "單元測試、整合測試與靜態檢查，加上失敗後重跑的紀錄。"),
            ("user", "測試全過，但覆蓋率下降，要擋下來嗎？"),
            ("assistant", "下降超過約定的門檻就擋下來，先補測試再交付。"),
            ("user", "幫我沉澱這段對話。"),
            ("assistant", "已沉澱：新增 1 筆、更新 1 筆。"),
        ),
    ),
    "migration": (
        "舊報表系統的資料庫遷移",
        "D:/work/data-tools",
        3,
        (
            ("user", "舊報表系統的資料庫要搬到新的伺服器，先幫我規劃步驟。"),
            ("assistant", "先盤點資料表與相依的排程，再決定停機的時間。"),
            ("user", "搬遷時報表會中斷多久？"),
            ("assistant", "先用複寫同步，切換時只需要幾分鐘。"),
        ),
    ),
    "options": (
        "討論需求時先列選項",
        "D:/work/team-notes",
        4,
        (
            ("user", "討論新功能時，我希望你先列出幾個選項。"),
            ("assistant", "好，我會先列 2 到 3 個選項，再比較取捨。"),
            ("user", "每個選項都要寫優缺點和成本。"),
            ("assistant", "了解，之後都照這個格式。"),
        ),
    ),
}

# backup 處理之後，使用者又問的 3 則訊息（之間夾著助手的回覆）
NEW_TURNS = (
    ("user", "還原演練要多久做一次比較好？"),
    ("assistant", "大量修改前都做一次，平常每月一次。"),
    ("user", "資料超過 50 GB 時，快照會不會太慢？"),
    ("assistant", "可以改用增量快照，或只備份會改到的資料表。"),
    ("user", "把這兩點補進備份流程。"),
    ("assistant", "好，我會在流程裡加上演練的頻率與大量資料的做法。"),
)

# 較早的對話：只出現在成果來源裡
OLDER = (
    ("ci-cache", "調整 CI 快取設定", "D:/work/infra-scripts"),
    ("weekly", "整理週會紀錄的格式", "D:/work/team-notes"),
    ("deploy-retry", "部署腳本加上重試", "D:/work/infra-scripts"),
    ("login-timeout", "排查登入逾時", "D:/work/orders-api"),
    ("api-docs", "API 文件的範例寫法", "D:/work/orders-api"),
    ("config-names", "設定檔的命名慣例", "D:/work/data-tools"),
)

# 哪些填充成果與設計圖卡片引用哪段示意對話；其餘填充成果輪流引用較早的對話。
FILLER_SOURCES = {1: "api", 2: "api", 3: "backup", 4: "backup", 5: "tests", 6: "migration", 7: "migration", 8: "options"}
CARD_SOURCES = {1: "tests", 2: "options", 3: "api", 4: "backup"}  # MOCKUP_CARDS 的順序（從 1 起算）

# api、tests、options 與 6 段較早的對話沒有新訊息
EXPECTED = {"all": 12, "new_messages": 1, "no_new": 9, "file_missing": 1, "unknown": 1}


def session_id(name: str) -> str:
    return str(uuid.uuid5(NAMESPACE, name))


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _entry(sid: str, cwd: str, role: str, content: Any, at: datetime, **extra: Any) -> dict[str, Any]:
    return {
        "type": role,
        "message": {"role": role, "content": content},
        "timestamp": _iso(at),
        "sessionId": sid,
        "cwd": cwd,
        "uuid": str(uuid.uuid4()),
        "isSidechain": False,
        **extra,
    }


def _turn(sid: str, cwd: str, role: str, text: str, at: datetime) -> dict[str, Any]:
    content = text if role == "user" else [{"type": "text", "text": text}]
    return _entry(sid, cwd, role, content, at)


def _append(path: Path, entries: list[dict[str, Any]]) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        for item in entries:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")


class SampleSessions:
    def __init__(self, claude_dir: Path) -> None:
        real = (Path.home() / ".claude").resolve()
        if claude_dir == real or real in claude_dir.parents:
            raise ValueError(f"{claude_dir} 是 Claude Code 的正式設定資料夾，不能放示意對話。")
        projects = claude_dir / "projects"
        if projects.exists() and any(projects.iterdir()):
            raise ValueError(f"{projects} 已經有對話紀錄；示意對話只寫進空的資料夾。")
        self.root = claude_dir
        # hands 從 CLAUDE_CONFIG_DIR 找對話紀錄；之後啟動服務時也要設同一個資料夾。
        os.environ["CLAUDE_CONFIG_DIR"] = str(claude_dir)
        self.paths: dict[str, Path] = {}
        self.cwd: dict[str, str] = {}

    # ------------------------------------------------------------------ 對話紀錄

    def write(self) -> None:
        now = datetime.now(timezone.utc)
        for name, (_title, cwd, days, turns) in SESSIONS.items():
            self._write(name, cwd, turns, now - timedelta(days=days, hours=3))
        for index, (name, title, cwd) in enumerate(OLDER):
            turns = (
                ("user", f"{title}：先幫我看看現況。"),
                ("assistant", "我先整理目前的做法與問題。"),
                ("user", "照你的建議調整。"),
                ("assistant", "已調整完成，並記下原因。"),
            )
            self._write(name, cwd, turns, now - timedelta(days=6 + index * 2, hours=5))

    def _write(self, name: str, cwd: str, turns: tuple[tuple[str, str], ...], start: datetime) -> None:
        sid = session_id(name)
        folder = transcripts.projects_root() / transcripts.encode_project(cwd)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{sid}.jsonl"
        _append(path, [_turn(sid, cwd, role, text, start + timedelta(minutes=3 * i)) for i, (role, text) in enumerate(turns)])
        self.paths[name] = path
        self.cwd[name] = cwd

    # ------------------------------------------------------------------ 成果的來源

    def _source(self, name: str) -> dict[str, str]:
        title = SESSIONS[name][0] if name in SESSIONS else next(t for n, t, _ in OLDER if n == name)
        return {"agent_tool": AGENT_TOOL, "session_id": session_id(name), "session_title": title, "locator": "示意位置"}

    def filler_source(self, number: int) -> dict[str, str]:
        name = FILLER_SOURCES.get(number) or OLDER[(number - 1) % len(OLDER)][0]
        return self._source(name)

    def card_source(self, index: int) -> dict[str, str]:
        return self._source(CARD_SOURCES[index])

    # ------------------------------------------------------------------ 處理紀錄

    def _memories(self, core: Any, name: str) -> list[str]:
        found = core.sessions.get(AGENT_TOOL, session_id(name))["session"]
        return [item["id"] for item in found.get("memory_list") or []]

    def _result(self, core: Any, name: str, **extra: Any) -> dict[str, Any]:
        ids = self._memories(core, name)
        return {"created": ids[:1], "updated": ids[1:], "skipped": 0, "conflicts": 0, "coverage": "全部對話", **extra}

    def record(self, core: Any) -> None:
        # 單次沉澱（較早處理，排在批次之後）
        core.sessions.record(
            AGENT_TOOL,
            session_id("tests"),
            {
                "request_id": f"distill-{session_id('tests')[:8]}-mockup",
                "session_title": SESSIONS["tests"][0],
                "fingerprint": transcripts.fingerprint_of(self.paths["tests"]),
                "result": self._result(core, "tests", skipped=2, coverage="這段對話的全部內容"),
            },
        )
        # 批次沉澱：backup 最後處理，所以是清單第一筆
        order = [("legacy", LEGACY_ID, LEGACY_TITLE), *((name, session_id(name), SESSIONS[name][0]) for name in ("migration", "api", "backup"))]
        items = []
        for name, sid, title in order:
            path = self.paths.get(name)
            items.append({"agent_tool": AGENT_TOOL, "session_id": sid, "session_title": title, "fingerprint": transcripts.fingerprint_of(path) if path else None})
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        job = core.batches.create(
            {"request_id": f"batch-mockup-{yesterday}", "title": JOB_TITLE, "scope": {"since": yesterday, "until": yesterday}, "items": items}
        )
        results = {
            "legacy": {"created": [], "updated": [], "skipped": 0, "conflicts": 0, "coverage": "全部對話", "note": "只是確認環境設定，沒有值得保存的內容。"},
            "migration": self._result(core, "migration", conflicts=1, coverage="全部對話；開頭有壓縮摘要，摘要之前的原文讀不到"),
            "api": self._result(core, "api", skipped=1),
            "backup": self._result(core, "backup"),
        }
        for name, sid, _title in order:
            core.batches.update_item(job["id"], {"agent_tool": AGENT_TOOL, "session_id": sid, "status": "done", "result": results[name]})
        # 處理之後：紀錄檔被刪掉、宿主多寫了紀錄、使用者又問了 3 次（時間用現在，不寫未來的時間）
        self.paths["migration"].unlink()
        later = datetime.now(timezone.utc)
        sid, cwd = session_id("api"), self.cwd["api"]
        _append(
            self.paths["api"],
            [
                _entry(sid, cwd, "assistant", [{"type": "tool_use", "id": "toolu_mockup", "name": "Bash", "input": {"command": "git status"}}], later),
                _entry(sid, cwd, "user", [{"type": "tool_result", "tool_use_id": "toolu_mockup", "content": "nothing to commit"}], later),
                _entry(sid, cwd, "user", "<system-reminder>示意的宿主提醒</system-reminder>", later, isMeta=True),
                _turn(sid, cwd, "assistant", "工作樹是乾淨的。", later),
            ],
        )
        sid, cwd = session_id("backup"), self.cwd["backup"]
        _append(self.paths["backup"], [_turn(sid, cwd, role, text, later + timedelta(milliseconds=i)) for i, (role, text) in enumerate(NEW_TURNS)])

    def check(self, core: Any) -> dict[str, int]:
        """確認每種狀態的數量和設計的一樣，不一樣時丟出錯誤。"""
        counts = core.sessions.list(limit=200)["counts"]
        if counts != EXPECTED:
            raise RuntimeError(f"已沉澱的對話的狀態數量不對：{counts}，預期 {EXPECTED}")
        return counts

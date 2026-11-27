"""当班会话：把重复接入设备回放 HTTP 通道得到的断续事件持久化为本地状态。

状态文件保存 ``cursor`` 与已收取的全部 ``rows``。每取一页就原子落盘，
因此进程被中断（暂停）后，再次执行同一 pull 命令即可从游标恢复，结果与
一次性导入完整 scene 完全一致（幂等：按 seq 去重）。
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


def new_state(url: str | None = None) -> dict:
    return {"schema": "trialdesk.session/v1", "url": url, "cursor": 0,
            "rows": [], "updated_at_ms": int(time.time() * 1000)}


def load_state(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists():
        return new_state()
    with p.open(encoding="utf-8") as fh:
        state = json.load(fh)
    state.setdefault("rows", [])
    state.setdefault("cursor", 0)
    return state


def save_state(path: str | Path, state: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at_ms"] = int(time.time() * 1000)
    # 同目录临时文件 + os.replace，保证中断时不会写坏状态。
    fd, tmp = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def merge_rows(state: dict, rows: list[dict]) -> dict:
    """按 seq 幂等合并；cursor 不小于任何已见连续位置。"""
    by_seq = {r["seq"]: r for r in state.get("rows", [])}
    for r in rows:
        by_seq[r["seq"]] = r
    merged = [by_seq[k] for k in sorted(by_seq)]
    state["rows"] = merged
    if merged:
        state["cursor"] = max(int(state.get("cursor", 0)), merged[-1]["seq"])
    return state


def fetch_page(base_url: str, after: int, limit: int = 16, timeout: float = 5.0) -> dict:
    query = urlencode({"after": after, "limit": limit})
    url = base_url.rstrip("/") + "/events?" + query
    with urlopen(url, timeout=timeout) as reply:  # noqa: S310 (本地回环工具)
        return json.load(reply)


def fetch_devices(base_url: str, timeout: float = 5.0) -> dict:
    with urlopen(base_url.rstrip("/") + "/devices", timeout=timeout) as reply:  # noqa: S310
        return json.load(reply)


def pull_pages(
    state_path: str | Path,
    base_url: str,
    *,
    limit: int = 16,
    max_pages: int | None = None,
) -> dict:
    """从持久化游标继续拉取，每页落盘（可随时中断/恢复）。

    返回本次执行的摘要 ``{pages, new_events, cursor, caught_up}``。
    """
    path = Path(state_path)
    state = load_state(path)
    state["url"] = base_url
    pages = 0
    new_events = 0
    caught_up = False
    while True:
        if max_pages is not None and pages >= max_pages:
            # 主动“暂停”：游标已在上一页落盘，下次执行同一命令即可恢复。
            save_state(path, state)
            break
        page = fetch_page(base_url, int(state["cursor"]), limit=limit)
        events = page.get("events", [])
        before_seqs = {r["seq"] for r in state["rows"]}
        merge_rows(state, events)
        new_events += sum(1 for e in events if e["seq"] not in before_seqs)
        state["cursor"] = int(page.get("cursor", state["cursor"]))
        pages += 1
        save_state(path, state)  # 每页一个恢复点
        if len(events) < limit:
            # 短页（含空页）表示服务端已无更多事件。
            caught_up = True
            break
    return {"pages": pages, "new_events": new_events,
            "cursor": state["cursor"], "caught_up": caught_up,
            "total_rows": len(state["rows"]), "state_path": str(path)}

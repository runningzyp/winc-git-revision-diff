#!/usr/bin/env python3
"""GitLens-style file revision stepper for Winc.

Supports three actions:
  - prev:    Compare with previous revision (steps backward commit-by-commit)
  - working: Compare current viewed revision (or HEAD) with working file
  - next:    Compare with next revision (steps forward commit-by-commit)
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Any

MAX_COMMITS = 200
MAX_TITLE_CHARS = 78


def find_git() -> str:
    candidates = [
        shutil.which("git"),
        "/opt/homebrew/bin/git",
        "/usr/local/bin/git",
        "/usr/bin/git",
        r"C:\Program Files\Git\cmd\git.exe",
        r"C:\Program Files (x86)\Git\cmd\git.exe",
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return "git"


GIT_BIN = find_git()


@dataclass
class CommitEntry:
    sha: str
    short_sha: str
    rel_path: str
    date: str
    author: str
    subject: str


@dataclass
class FileSession:
    file_path: str
    repo_root: str
    rel_path: str
    commits: list[CommitEntry]
    index: int = 0          # Left-side commit index (0 = HEAD, 1 = HEAD~1, ...)
    mode: str = "adjacent"  # "adjacent" (commits[i] vs commits[i-1]/working) or "working"
    diff_id: str = ""
    diff_open: bool = False


class State:
    def __init__(self) -> None:
        self.req_id: int = 0
        self.active_file: str | None = None
        self.active_is_diff: bool = False
        self.last_diff_file: str | None = None
        self.sessions: dict[str, FileSession] = {}
        self.diff_id_to_file: dict[str, str] = {}
        self.pending_requests: dict[int, tuple[str, str]] = {}


STATE = State()


def read_message() -> dict[str, Any] | None:
    length = None
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        line = line.strip()
        if not line:
            break
        name, _, value = line.partition(b":")
        if name.lower() == b"content-length":
            length = int(value)
    if length is None:
        return None
    raw = sys.stdin.buffer.read(length)
    if not raw:
        return None
    return json.loads(raw)


def _write_json(payload: dict[str, Any]) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
    sys.stdout.buffer.flush()


def notify(message: str) -> None:
    _write_json({"jsonrpc": "2.0", "method": "winc/notify", "params": {"message": message}})


def send_request(method: str, params: dict[str, Any], tag: str = "") -> int:
    STATE.req_id += 1
    rid = STATE.req_id
    STATE.pending_requests[rid] = (method, tag)
    _write_json({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
    return rid


def run_git(cwd: str, args: list[str], binary: bool = False) -> tuple[int, Any, str]:
    try:
        proc = subprocess.run(
            [GIT_BIN, "-C", cwd, *args],
            capture_output=True,
            timeout=10,
        )
    except Exception as exc:
        return 1, (b"" if binary else ""), str(exc)
    stderr = proc.stderr.decode("utf-8", errors="replace").strip()
    if binary:
        return proc.returncode, proc.stdout, stderr
    return proc.returncode, proc.stdout.decode("utf-8", errors="replace"), stderr


def find_repo_root(file_path: str) -> str | None:
    parent = os.path.dirname(file_path)
    if not parent or not os.path.isdir(parent):
        return None
    rc, out, _ = run_git(parent, ["rev-parse", "--show-toplevel"])
    if rc != 0:
        return None
    root = out.strip()
    return root if root else None


def load_file_history(repo_root: str, file_path: str) -> tuple[str, list[CommitEntry]]:
    real_root = os.path.realpath(repo_root)
    real_file = os.path.realpath(file_path)
    rel_path = os.path.relpath(real_file, real_root).replace(os.sep, "/")

    marker = "__WINC_COMMIT__"
    fmt = f"{marker}%x00%H%x00%h%x00%cs%x00%an%x00%s"
    rc, out, _ = run_git(
        real_root,
        [
            "-c",
            "core.quotepath=false",
            "log",
            "--follow",
            f"--max-count={MAX_COMMITS}",
            "--name-only",
            f"--format={fmt}",
            "--",
            rel_path,
        ],
    )
    if rc != 0 or not out.strip():
        return rel_path, []

    commits: list[CommitEntry] = []
    cur_meta: list[str] | None = None
    cur_path: str | None = None

    def flush() -> None:
        nonlocal cur_meta, cur_path
        if cur_meta and len(cur_meta) >= 6:
            commits.append(
                CommitEntry(
                    sha=cur_meta[1],
                    short_sha=cur_meta[2],
                    rel_path=cur_path or rel_path,
                    date=cur_meta[3],
                    author=cur_meta[4],
                    subject=cur_meta[5],
                )
            )
        cur_meta = None
        cur_path = None

    for raw_line in out.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith(marker + "\x00"):
            flush()
            cur_meta = line.split("\x00", 5)
        elif cur_meta is not None and cur_path is None:
            cur_path = line

    flush()
    return rel_path, commits


def read_commit_text(repo_root: str, entry: CommitEntry) -> tuple[str | None, str | None]:
    rc, data, err = run_git(repo_root, ["show", f"{entry.sha}:{entry.rel_path}"], binary=True)
    if rc != 0:
        return None, err or f"git show 失败 ({entry.short_sha})"
    if b"\x00" in data[:8192]:
        return None, f"{entry.short_sha} 是二进制文件，无法文本对比"
    return data.decode("utf-8", errors="replace"), None


def working_differs_from_commit(repo_root: str, file_path: str, entry: CommitEntry) -> bool:
    rc, commit_bytes, _ = run_git(repo_root, ["show", f"{entry.sha}:{entry.rel_path}"], binary=True)
    if rc != 0:
        return True
    try:
        disk_bytes = pathlib.Path(file_path).read_bytes()
    except OSError:
        return True
    return disk_bytes != commit_bytes


def format_side_title(prefix: str, filename: str) -> str:
    # Keep filename at the end so Winc's winc_syntax::detect() always detects the language extension.
    suffix = f" · {filename}"
    max_prefix = max(8, MAX_TITLE_CHARS - len(suffix))
    if len(prefix) > max_prefix:
        prefix = prefix[: max_prefix - 1] + "…"
    return f"{prefix}{suffix}"


def format_commit_prefix(entry: CommitEntry, is_head: bool = False) -> str:
    head_tag = " HEAD" if is_head else ""
    date_short = entry.date[5:] if len(entry.date) >= 10 else entry.date
    subj = entry.subject.strip()
    if len(subj) > 22:
        subj = subj[:21] + "…"
    return f"{entry.short_sha}{head_tag} ({date_short}) {subj}"


def format_tab_title(filename: str, left_label: str, right_label: str, pos: str) -> str:
    title = f"{filename} · {left_label} ↔ {right_label} {pos}"
    if len(title) > MAX_TITLE_CHARS:
        title = title[: MAX_TITLE_CHARS - 1] + "…"
    return title


def open_diff(session: FileSession) -> None:
    filename = os.path.basename(session.file_path)
    total = len(session.commits)
    left_commit = session.commits[session.index]
    left_text, err = read_commit_text(session.repo_root, left_commit)
    if err is not None or left_text is None:
        notify(err or "无法读取历史提交内容")
        return

    left_title = format_side_title(
        format_commit_prefix(left_commit, is_head=(session.index == 0)),
        filename,
    )

    if session.mode == "working" or session.index == 0:
        right_side: dict[str, Any] = {
            "title": format_side_title("工作区", filename),
            "path": session.file_path,
        }
        tab_title = format_tab_title(
            filename,
            left_commit.short_sha + ("(HEAD)" if session.index == 0 else ""),
            "工作区",
            f"[{session.index + 1}/{total}]",
        )
    else:
        right_commit = session.commits[session.index - 1]
        right_text, rerr = read_commit_text(session.repo_root, right_commit)
        if rerr is not None or right_text is None:
            notify(rerr or "无法读取对比提交内容")
            return
        right_side = {
            "title": format_side_title(
                format_commit_prefix(right_commit, is_head=(session.index - 1 == 0)),
                filename,
            ),
            "text": right_text,
        }
        tab_title = format_tab_title(
            filename,
            left_commit.short_sha,
            right_commit.short_sha + ("(HEAD)" if session.index - 1 == 0 else ""),
            f"[{session.index + 1}/{total}]",
        )

    diff_id = session.diff_id or f"git-rev:{session.file_path}"
    session.diff_id = diff_id
    session.diff_open = True
    STATE.diff_id_to_file[diff_id] = session.file_path
    STATE.last_diff_file = session.file_path
    STATE.active_is_diff = True

    send_request(
        "winc/showDiff",
        {
            "id": diff_id,
            "title": tab_title,
            "left": {"title": left_title, "text": left_text},
            "right": right_side,
        },
        tag=diff_id,
    )


def resolve_target_file(context: dict[str, Any]) -> tuple[str | None, bool]:
    """Return (file_path, came_from_normal_file_tab)."""
    ctx_path = context.get("path")
    if isinstance(ctx_path, str) and ctx_path and os.path.isfile(ctx_path):
        STATE.active_file = ctx_path
        return ctx_path, True

    if STATE.active_is_diff and STATE.last_diff_file and os.path.isfile(STATE.last_diff_file):
        return STATE.last_diff_file, False
    if STATE.last_diff_file and STATE.last_diff_file in STATE.sessions:
        sess = STATE.sessions[STATE.last_diff_file]
        if sess.diff_open and os.path.isfile(STATE.last_diff_file):
            return STATE.last_diff_file, False
    if STATE.active_file and os.path.isfile(STATE.active_file):
        return STATE.active_file, False
    return None, False


def ensure_session(file_path: str, refresh: bool) -> FileSession | None:
    if not refresh and file_path in STATE.sessions:
        sess = STATE.sessions[file_path]
        if sess.commits:
            return sess

    repo_root = find_repo_root(file_path)
    if not repo_root:
        notify(f"「{os.path.basename(file_path)}」不在 Git 仓库中")
        return None
    rel_path, commits = load_file_history(repo_root, file_path)
    if not commits:
        notify(f"「{os.path.basename(file_path)}」暂无 Git 提交历史")
        return None

    prev_sess = STATE.sessions.get(file_path)
    sess = FileSession(
        file_path=file_path,
        repo_root=repo_root,
        rel_path=rel_path,
        commits=commits,
        index=0,
        mode="adjacent",
        diff_id=prev_sess.diff_id if prev_sess else f"git-rev:{file_path}",
        diff_open=prev_sess.diff_open if prev_sess else False,
    )
    STATE.sessions[file_path] = sess
    return sess


def handle_action(action: str, context: dict[str, Any]) -> None:
    file_path, from_editor = resolve_target_file(context)
    if not file_path:
        notify("请先打开一个 Git 仓库中的文件")
        return

    filename = os.path.basename(file_path)

    if action == "prev":
        if from_editor or not STATE.active_is_diff or file_path not in STATE.sessions or not STATE.sessions[file_path].diff_open:
            sess = ensure_session(file_path, refresh=True)
            if not sess:
                return
            if working_differs_from_commit(sess.repo_root, file_path, sess.commits[0]):
                sess.index = 0
                sess.mode = "adjacent"
            elif len(sess.commits) >= 2:
                sess.index = 1
                sess.mode = "adjacent"
            else:
                notify(f"「{filename}」工作区无改动，且没有更早的提交")
                return
            open_diff(sess)
            return

        sess = ensure_session(file_path, refresh=False)
        if not sess:
            return
        if sess.index + 1 >= len(sess.commits):
            notify(f"已到达「{filename}」的最早提交（共 {len(sess.commits)} 个）")
            return
        sess.index += 1
        sess.mode = "adjacent"
        open_diff(sess)

    elif action == "working":
        if from_editor or not STATE.active_is_diff or file_path not in STATE.sessions or not STATE.sessions[file_path].diff_open:
            sess = ensure_session(file_path, refresh=True)
            if not sess:
                return
            sess.index = 0
            sess.mode = "working"
            open_diff(sess)
            return

        sess = ensure_session(file_path, refresh=False)
        if not sess:
            return
        sess.mode = "working"
        open_diff(sess)

    elif action == "next":
        if from_editor or not STATE.active_is_diff or file_path not in STATE.sessions or not STATE.sessions[file_path].diff_open:
            notify(f"「{filename}」当前已是最新版本")
            return

        sess = ensure_session(file_path, refresh=False)
        if not sess:
            return
        if sess.index <= 0:
            notify(f"「{filename}」当前已是最新版本")
            return
        sess.index -= 1
        sess.mode = "adjacent"
        if sess.index == 0 and not working_differs_from_commit(sess.repo_root, file_path, sess.commits[0]):
            notify(f"已回到「{filename}」最新提交（工作区无未提交更改）")
        open_diff(sess)


def main() -> None:
    while True:
        msg = read_message()
        if msg is None:
            return

        if "method" not in msg and "id" in msg:
            rid = msg.get("id")
            if isinstance(rid, int):
                STATE.pending_requests.pop(rid, None)
            err = msg.get("error")
            if isinstance(err, dict) and err.get("message"):
                notify(f"Git 历史对比出错：{err['message']}")
            continue

        method = msg.get("method")
        params = msg.get("params") or {}

        if method == "winc/activeEditorChanged":
            path = params.get("path")
            doc = params.get("document")
            if isinstance(path, str) and path:
                STATE.active_file = path
                STATE.active_is_diff = False
            elif doc is None:
                if STATE.last_diff_file and STATE.last_diff_file in STATE.sessions:
                    STATE.active_is_diff = STATE.sessions[STATE.last_diff_file].diff_open
            else:
                STATE.active_is_diff = False

        elif method == "winc/diffClosed":
            diff_id = params.get("id")
            if isinstance(diff_id, str) and diff_id in STATE.diff_id_to_file:
                fpath = STATE.diff_id_to_file[diff_id]
                if fpath in STATE.sessions:
                    STATE.sessions[fpath].diff_open = False
                if STATE.last_diff_file == fpath:
                    STATE.active_is_diff = False

        elif method == "winc/action":
            action = params.get("action")
            context = params.get("context") or {}
            if isinstance(action, str):
                handle_action(action, context)

        elif method == "winc/exit":
            return


if __name__ == "__main__":
    main()

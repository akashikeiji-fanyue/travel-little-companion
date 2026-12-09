"""把存档放在一个 GitHub 仓库里，给没有持久磁盘的部署环境用。

每次动作：先从仓库取最新存档 → 在本机临时文件上玩 → 有变化才写回仓库（一次提交）。
写回时带着取到时的版本号，如果这期间别人也改了存档，GitHub 会拒绝，这次动作就不算数。

只用标准库。环境变量：
    LITTLE_COMPANION_GITHUB_REPO    例如 yourname/your-private-repo。设了它才启用。
    LITTLE_COMPANION_GITHUB_PATH    存档在仓库里的路径，默认 pet_state.json
    LITTLE_COMPANION_GITHUB_TOKEN   只对那一个仓库有“Contents 读写”权限的令牌。请用平台的密钥功能设置。
    LITTLE_COMPANION_GITHUB_BRANCH  可选，默认用仓库的默认分支
"""

from __future__ import annotations

import base64
import json
import os
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from little_companion.storage import GameError


class GitHubStore:
    def __init__(self, repo: str, path: str, token: str, branch: str | None = None,
                 api: str = "https://api.github.com", commit_message: str = "little companion"):
        self.repo_url = f"{api.rstrip('/')}/repos/{repo}"
        self.url = f"{self.repo_url}/contents/{urllib.parse.quote(path.strip('/'))}"
        self.where = f"github:{repo}/{path.strip('/')}"
        self.token, self.branch, self.commit_message = token, branch, commit_message
        self.local = Path(tempfile.mkdtemp(prefix="little-companion-")) / "pet_state.json"
        self._sha: str | None = None
        self._text: str | None = None
        self.last_pushed = False  # 最近一次动作有没有真的写回仓库

    def _request(self, method: str, body: dict | None = None, url: str | None = None) -> tuple[int, dict]:
        url = url or self.url + (f"?ref={urllib.parse.quote(self.branch)}" if self.branch and method == "GET" else "")
        req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None, headers={
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "little-companion",
            "Content-Type": "application/json",
        })
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, {}
        except (urllib.error.URLError, TimeoutError) as e:
            raise GameError("storage_error", f"连不上存档所在的仓库（{e}）。这次没有做任何改动。")

    def pull(self) -> None:
        """取最新存档放到本机临时文件。仓库里还没有存档时，本机也没有。"""
        status, data = self._request("GET")
        if status == 404:
            # GitHub 对“文件不存在”和“这个令牌看不到这个仓库”都回 404。必须分清，不然会把进不了门当成家里没鸟。
            repo_status, _ = self._request("GET", url=self.repo_url)
            if repo_status != 200:
                raise GameError("storage_error", f"找不到存档所在的仓库，或者令牌没有它的权限（HTTP {repo_status}）。"
                                                 "请检查仓库名和令牌。这次没有做任何改动。")
            self._sha = self._text = None
            self.local.unlink(missing_ok=True)
            return
        if status != 200 or "content" not in data:
            raise GameError("storage_error", f"读取仓库里的存档失败（HTTP {status}）。请检查令牌和仓库设置。这次没有做任何改动。")
        self._sha = data["sha"]
        self._text = base64.b64decode(data["content"]).decode("utf-8")
        self.local.write_text(self._text, encoding="utf-8")

    def push(self) -> bool:
        """本机存档有变化才写回。返回是否真的写了。"""
        self.last_pushed = False
        if not self.local.exists():
            return False
        text = self.local.read_text(encoding="utf-8")
        if text == self._text:
            return False
        body = {"message": self.commit_message, "content": base64.b64encode(text.encode("utf-8")).decode("ascii")}
        if self._sha:
            body["sha"] = self._sha
        if self.branch:
            body["branch"] = self.branch
        status, data = self._request("PUT", body)
        if status in (409, 422):
            raise GameError("save_conflict", "刚才有别人也动了存档，这次的动作没有保存。请重新来一次。")
        if status not in (200, 201):
            raise GameError("storage_error", f"写回仓库失败（HTTP {status}），这次的动作没有保存。请检查令牌是否有写权限。")
        self._sha, self._text = data.get("content", {}).get("sha"), text
        self.last_pushed = True
        return True


def from_env() -> GitHubStore | None:
    repo = os.environ.get("LITTLE_COMPANION_GITHUB_REPO")
    if not repo:
        return None
    token = os.environ.get("LITTLE_COMPANION_GITHUB_TOKEN")
    if not token:
        raise SystemExit("设置了 LITTLE_COMPANION_GITHUB_REPO，但没有设置 LITTLE_COMPANION_GITHUB_TOKEN。")
    return GitHubStore(
        repo,
        os.environ.get("LITTLE_COMPANION_GITHUB_PATH", "pet_state.json"),
        token,
        os.environ.get("LITTLE_COMPANION_GITHUB_BRANCH") or None,
        os.environ.get("LITTLE_COMPANION_GITHUB_API", "https://api.github.com"),
        os.environ.get("LITTLE_COMPANION_GITHUB_COMMIT_MESSAGE", "little companion"),
    )

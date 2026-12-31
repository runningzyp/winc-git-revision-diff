# Git 历史版本对比 (GitLens 风格) — Winc 插件

[English](README.md) · 简体中文

将 VS Code **GitLens** 经典的单文件历史版本对比三件套移植到 [Winc](https://github.com/DEEIX-AI/Winc) 编辑器的轻量代码插件。

## 功能特点

在顶部工具栏（及编辑区/标签右键菜单）提供三个按钮，**在 Diff 对比标签页中也可持续点击，原地刷新同一个 Diff 标签**：

| 图标 | 功能 | 快捷键 | 行为说明 |
| --- | --- | --- | --- |
| `←○` | 与上一版本比较 | `⌥[`（Win/Linux：`Alt+[`） | 首次点击：工作区有改动时对比 `HEAD ↔ 工作区`，干净时对比 `HEAD~1 ↔ HEAD`；在 Diff 页继续点击沿 `git log --follow`（支持跨重命名追踪）逐个提交往前翻 |
| `—○—` | 与当前工作区比较 | `⇧⌥[`（Win/Linux：`Shift+Alt+[`） | 将当前正在查看的历史提交（或 `HEAD`）直接与可编辑的本地工作区文件对比 |
| `○→` | 与下一版本比较 | `⌥]`（Win/Linux：`Alt+]`） | 在 Diff 页沿着历史往回翻到较新的提交 |

## 运行要求

- Winc `>= 0.4.0`
- 本机已安装 `git`
- 本机已安装 Python 3（macOS / Linux 使用 `python3`，Windows 使用 `py`）

## 安装方式

### 方式一：从 Git 地址一键安装（推荐，支持后续一键更新）

1. 打开 Winc → **设置 → 插件 → 添加插件 → 从 Git 地址安装**。
2. 粘贴仓库地址：
   ```text
   https://github.com/runningzyp/winc-git-revision-diff.git
   ```
3. 点击 **安装**，并在插件列表中 **启用 / 批准权限** 即可生效。

### 方式二：从 Release 下载 `.zip` 离线安装

1. 前往 [Releases](https://github.com/runningzyp/winc-git-revision-diff/releases) 下载最新版本的 `.zip` 压缩包。
2. 打开 Winc → **设置 → 插件 → 添加插件**，选择下载的 `.zip` 安装并启用。

## 许可协议

[MIT](LICENSE)

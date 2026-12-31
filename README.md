# Git Revision Diff (GitLens Style) for Winc

English · [简体中文](README.zh-CN.md)

A lightweight [Winc](https://github.com/DEEIX-AI/Winc) code plugin that brings VS Code **GitLens**-style file revision navigation to Winc's toolbar and native diff view.

## Features

Three toolbar buttons (and editor/tab context menu items + shortcuts) that stay usable **inside the diff tab** and update the same diff tab in place:

| Icon | Action | Shortcut | Behavior |
| --- | --- | --- | --- |
| `←○` | Previous Revision | `Alt+[` (`⌥[`) | First click compares `HEAD ↔ Working` (if dirty) or `HEAD~1 ↔ HEAD` (if clean). Keep clicking to step backward through `git log --follow` (rename-aware). |
| `—○—` | Compare with Working File | `Shift+Alt+[` (`⇧⌥[`) | Compares the currently viewed commit (or `HEAD`) directly against your live editable working file. |
| `○→` | Next Revision | `Alt+]` (`⌥]`) | Steps forward through the file's commit history back toward newer revisions. |

## Requirements

- Winc `>= 0.4.0`
- `git` on `PATH`
- Python 3 (`python3` on macOS/Linux, `py` launcher on Windows)

## Installation

### Method 1: Install from Git URL (Recommended)

1. Open Winc → **Settings → Plugins → Add Plugin → Install from Git URL**.
2. Paste:
   ```text
   https://github.com/runningzyp/winc-git-revision-diff.git
   ```
3. Click **Install**, then enable and approve permissions (`python3`/`py` and file read access).

### Method 2: Install from Release ZIP

1. Download `runningzyp.git-revision-diff-1.0.0.zip` from [Releases](https://github.com/runningzyp/winc-git-revision-diff/releases).
2. Open Winc → **Settings → Plugins → Add Plugin** and select the downloaded `.zip` file.

## License

[MIT](LICENSE)

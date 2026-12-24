# screenshot

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Author:** Mark Susol

The `/ss` skill loads your latest screenshots into a Claude Code session, so you
do not have to drag files in. macOS and Linux; needs `python3`.

## Usage

| Command | What it does |
|---|---|
| `/ss` | Loads the latest screenshot |
| `/ss 3` | Loads the 3 latest (20 at most) |
| `/ss 1,3-4` | Loads the latest, 3rd and 4th, skipping the 2nd |
| `/ss 3-3` | Loads only the 3rd latest |
| `/ss 2 --dir ~/Desktop` | Uses another folder this one time |
| `/ss --set-dir ~/Pictures/Screenshots` | Saves your folder for every later run |

If another command already uses `/ss`, call it as `/screenshot:ss`.

## Which folder is used

The first of these that applies:

1. `--dir`
2. The folder saved with `--set-dir` (in `~/.config/claude-screenshot/dir`)
3. `~/ScreenShots`, if it exists (`/Users/<you>` on macOS, `/home/<you>` on Ubuntu)
4. macOS only: the folder set in the screenshot Options menu

GNOME on Ubuntu saves to `~/Pictures/Screenshots`, so run `--set-dir` once there.
Folder names are case-sensitive on Linux.

Only PNG, JPEG, GIF and WebP files are loaded, ordered by modification time.

## macOS: set where screenshots are saved

1. Press **Command-Shift-5**. The screenshot toolbar appears.
2. Click **Options**.
3. Under **Save to**, choose **Other Location…**.
4. Press **Command-Shift-H** to go to your home folder.
5. Click **New Folder**, name it `ScreenShots`, and click **Create**.
   If the folder already exists, just select it.
6. Click **Choose**.
7. Press **Esc** to close the toolbar.

The setting also applies to Command-Shift-3 and Command-Shift-4. Holding Control
with those copies to the clipboard and saves no file. With **Show Floating
Thumbnail** on, the file is written a few seconds after capture.

## Installation

```zsh
./deploy.zsh
```

Or manually:

```zsh
claude plugin marketplace add msusol/claude-code-plugins
claude plugin install screenshot@losus-ai
```

To remove it: `claude plugin uninstall screenshot@losus-ai`.

## Tests

```zsh
python3 -I tests/test_latest_screenshots.py
```

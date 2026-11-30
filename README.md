# Dotfiles

使用 chezmoi 管理 Windows 和 Linux 的个人配置。运行 `chezmoi apply` 部署。

## mpv

配置源码位于 [`dot_config/mpv`](dot_config/mpv)。Linux 部署到 `~/.config/mpv`。Windows 部署到 `%APPDATA%\mpv`，并创建指向它的 `~/.config/mpv` 目录链接。若 mpv 优先读取 `portable_config`，将 `MPV_HOME` 设为 `%APPDATA%\mpv`。

在 PATH 中准备 Python 3.10 或更新版本，命令名为 `python`。首次运行 `chezmoi apply` 会下载并安装 ModernZ 和 thumbfast。扩展保存在 chezmoi 源目录，Git 忽略这四个文件。运行以下命令可下载最新版并通过 chezmoi 部署。

```sh
python "$HOME/.local/bin/update-mpv-assets.py"
```

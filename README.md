# Dotfiles

使用 chezmoi 管理 Windows 和 Linux 的个人配置。

## 部署

在新机器上安装 Git 和 chezmoi，然后运行以下命令。chezmoi 会检出远端默认分支并部署其中的配置。

```sh
chezmoi init --apply https://github.com/0nikod/chezmoi.git
```

已初始化的机器运行 `chezmoi update` 拉取并部署远端更新。编辑本地源目录后，运行 `chezmoi apply` 部署本地改动。

## Starship

提示符配置位于 [`dot_config/starship.toml`](dot_config/starship.toml)，部署到 `~/.config/starship.toml`。安装 Starship 后，Windows 的 Git Bash 和 Linux 的 Zsh 会在启动时加载它。在终端中启用 Nerd Font 来显示 Git 和语言图标。

## mpv

配置、ModernZ、图标字体和 thumbfast 存在 [`dot_config/mpv`](dot_config/mpv)。Linux 部署到 `~/.config/mpv`。Windows 部署到 `%APPDATA%\mpv`。若 mpv 优先读取 `portable_config`，将 `MPV_HOME` 设为 `%APPDATA%\mpv`。

## Rime

Windows 的目标目录是 `%APPDATA%\Rime`。安装小狼毫后，运行 `chezmoi apply`，再从小狼毫菜单选择「重新部署」。

仓库包含雾凇拼音、`melt_eng` 和双语提示。雾凇拼音默认加载 `rime-qwen-freq` 的 `cs_ai` 词表与 `qwen14b-zh-hans.gram` 语法模型，并启用上下文联想。Rime 在本机维护编译缓存、用户词库及运行状态。

## 更新上游文件

在一台机器上用 Python 3.10 或更新版本运行更新命令。命令把更新写入 chezmoi 源目录。检查差异、试部署并提交后，其他机器可以拉取同一提交。

```sh
python "$HOME/.local/bin/update-mpv-assets.py"
python "$HOME/.local/bin/update-rime-assets.py" --qwen v0.4.1
```

mpv 命令默认更新到 ModernZ 的最新发布版和 thumbfast 的远端 HEAD。可以用 `--modernz` 和 `--thumbfast` 指定版本。

Rime 命令的 `--ice` 和 `--bilingual` 接受 Git 提交 SHA，`--qwen` 接受发布标签。脚本要求仓库中有 qwen-freq 的词表和语法模型。更新雾凇拼音时，脚本保留 `cs_ai` 导入。更新 qwen-freq 时，脚本在解压前校验发布文件的 SHA-256。上游版本和许可记录在 [`.asset-sources`](.asset-sources)。

## GitHub Actions

将 [**Update upstream assets**](.github/workflows/update-assets.yml) 工作流推送到默认分支后，GitHub Actions 会在每周一 12:23（北京时间）检查全部上游版本。发现变化后，工作流生成并验证补丁。Rime 文件变化时，Windows 任务会用小狼毫引擎编译词库，并检查语法模型、术语候选和双语提示。

在仓库的 **Settings → Actions → General** 中启用 **Allow GitHub Actions to create and approve pull requests**。权限启用后，工作流在验证通过时创建或刷新同一个普通 PR，由维护者合并。

手动运行默认使用预览模式，可以选择 `all`、`mpv` 或 `rime`。从默认分支手动创建或刷新 PR 时，选择 `all` 并关闭预览。个人词典继续通过 Rime 和 OneDrive 同步。

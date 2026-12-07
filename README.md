# Dotfiles

使用 chezmoi 管理 Windows 和 Linux 的个人配置。拉取本仓库后，运行 `chezmoi apply` 部署该提交中的文件。

Windows 的 Git Bash 使用仓库提供的 Bash 启动配置。安装 Starship 后，Bash 会加载 Starship 提示符。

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

GitHub Actions 的 **Update upstream assets** 每周一 12:23（北京时间）检查全部上游版本。有变化时会生成补丁并验证。Rime 文件变化时，Windows 任务会使用小狼毫的引擎编译词库，并检查语法模型、术语候选和双语提示。验证通过后，工作流创建或刷新同一个普通 PR，由维护者合并。

手动运行默认只预览，可以选择 `all`、`mpv` 或 `rime`。从默认分支手动发布时，选择 `all` 并关闭预览。仓库需要允许 GitHub Actions 创建 PR。个人词典继续由 Rime 和 OneDrive 同步。

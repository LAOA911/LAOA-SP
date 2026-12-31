# LAOA SP

**TikTok 美区带货参考视频复刻 · Codex Skill**

上传参考视频，得到按原片时间线编写的中文视频生成提示词。适合需要保留演示动作、替换美国家庭人物与场景的创作者。

[下载完整 ZIP](https://github.com/LAOA911/LAOA-SP/archive/refs/heads/main.zip) · [查看技能说明](tiktok-us-remake/SKILL.md) · [本地视频分析配置](tiktok-us-remake/references/inspection.md)

## 快速安装

1. 下载 ZIP 并解压。找到直接包含 `SKILL.md` 的 `tiktok-us-remake` 文件夹。
2. 把这个文件夹完整复制到 Codex 的技能目录。Windows 默认目录为 `%USERPROFILE%\.codex\skills\`，macOS 和 Linux 默认为 `~/.codex/skills/`。若已设置 `CODEX_HOME`，使用其中的 `skills` 目录。
3. 在 Codex 新对话中上传参考片。需要锁定具体商品时，同时附上商品图和规格。用下面的指令开始。

```text
$tiktok-us-remake 复刻这个视频，保留原片动作与切点，给我 3 个不同的美国家庭版本。
```

## 默认效果

- **动作与剪辑**　逐帧核对切点、手部接触位置、方向、次数、停顿和道具状态。根据已有动作呈现商品卖点。
- **人物与场景**　按产品用途匹配美国住宅室内外场景，随机选择合适的季节、天气和穿搭。每版使用同一条时间线，默认采用美国白人角色，可自行指定。
- **手机随拍**　保留原片构图和机位，采用日常家庭记录质感。
- **声音与语言**　中文提示词，默认无对白、旁白和口播。需要对白时明确写“保留原片对白”，台词按对应语种输出。环境声与动作声按原片节奏处理。
- **时长**　每段最多 15 秒，短片保留原长，长片分段连续交付。

## 本地分析环境

逐帧工具需要 Python 3.10 或以上版本、Pillow、NumPy、FFmpeg 和 FFprobe。Windows 下可使用 Memo 自带工具。语音转写可选用 Memo Whisper small，画面文字识别可选用 RapidOCR。其他系统需自行配置兼容工具路径。

在技能目录下可运行以下命令检查本机依赖。

```sh
python -m pip install Pillow numpy
python scripts/inspect_video.py doctor
```

仓库只包含技能说明、工作流程与脚本。视频、语音模型、OCR 模型和第三方程序需自行准备。分析脚本在本地运行。最终还原程度取决于参考素材和所用生成模型，生成后应对照原片复核。

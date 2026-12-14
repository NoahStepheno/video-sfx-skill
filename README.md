# Video SFX · 口播音效设计

[English](README.en.md) · [动手示例](examples/README.md) · [命令参考](.agents/skills/video-sfx/references/workflow.md) · [常见问题](docs/troubleshooting.md) · [参与贡献](CONTRIBUTING.md)

给一条带原声的 MP4 和同版 SRT，生成可编辑的 Markdown 音效分镜。核对画面和台词后，试听一段，再导出**独立音效轨**和**混音预览**。可以让 AI 助手协助编排，也可以独立使用本地浏览器制作台或命令行。

## 同一段口播，三种音效

**[▶ 试听三版连播（23.7 秒）](https://github.com/NoahStepheno/video-sfx-skill/raw/refs/heads/main/examples/voiceover/comparison.mp4)** · [仓库内的 MP4（2.7 MB）](examples/voiceover/comparison.mp4)

打开声音，听同一段 7.9 秒的真人口播。先看红色成本柱升起，再听“净亏损”三个字。哪一版让你更容易听清金额？

[![三版连播时间表。0 秒只听人声和配乐，7.9 秒起听原版 Remotion 音效，15.8 秒起听 Video SFX 的木质轻叩、低音渐起和沉重落底。](examples/voiceover/comparison.svg)](examples/voiceover/comparison.mp4)

三版都保留人声和配乐。第二版沿用原剪辑的 Remotion 预设，第三版用 Video SFX 的实录拟音，人工核对了[收入](.agents/skills/video-sfx/assets/sounds/fx-badge.wav)、[成本](.agents/skills/video-sfx/assets/sounds/fx-cost.wav)和[净亏损](.agents/skills/video-sfx/assets/sounds/fx-deficit.wav)三个落点。此片参与过[音效设计验证](docs/音效优化与验证计划.md)，展示的是审阅后的效果。

## 选择编排风格

- **克制叙事**是默认风格。少量提示转折或揭晓，保留语气和停顿。
- 两种风格均可为普通切镜配轻音效。普通点音之间最少相隔 **1.2 秒**，涉及重音时保留 3.8 秒间隔。同组连击和收束仍跟随实际动作。
- **科技口播（实验）**根据核实过的动作时间编排连续点音。一句话可有多个动作，一个动作也可跨句。没有动作表时先生成待核分镜。
- 给[字幕动画配音效](.agents/skills/video-sfx/references/direction.md#字幕动画与叙事重点)时，先选出要强调的信息。[示例动作表](.agents/skills/video-sfx/references/caption-actions.csv)中，线索和滚动文字的独立点音为紧随其后的标题重音让位。分镜会标明哪一项获保留。
- 两种风格都可选用 [25 个合成音与 24 个实录拟音](.agents/skills/video-sfx/assets/README.md)，也可接入个人素材。工具不生成配乐，不分离已有混音，也不会自动判断每个画面动作的含义。

## 快速开始

源码运行需要 Python 3.9+、FFmpeg 和 FFprobe。请安装带 libx264、AAC、PCM 及常用滤镜的 [FFmpeg](https://ffmpeg.org/download.html)，把两个可执行文件所在目录加入 `PATH`。核心功能只需 Python 标准库。

```sh
git clone https://github.com/NoahStepheno/video-sfx-skill.git
cd video-sfx-skill
python3 .agents/skills/video-sfx/scripts/sfx.py doctor
```

Windows 可把 `python3` 换成 `py -3`。自检应显示媒体工具路径、49 个声音及 PCM 转换结果。没有原片时，可以先跑[两秒四张卡片示例](examples/README.md)，从生成片源到修改第三个声音都可在本地完成。

### 在浏览器制作

```sh
python3 .agents/skills/video-sfx/scripts/sfx.py studio
```

1. 选择带音轨的 MP4 和同一剪辑版的 SRT，可附加 Markdown 视频分镜。点“生成音效初稿”。默认项目在原片旁的 `片名-音效制作/`。
2. 在“校时与版本”核对首、中、尾的字幕，再审阅音效。初稿来自本地规则，需要人或助手看画面、听原声后决定取舍。
3. 点“制作样片”试听混音和独立轨。默认 25 秒，可选 20–30 秒，短片按实际长度。确认后点“导出全片”。
4. 点“退出制作台”关闭服务。下次点“打开已有项目”，选择含 `音效分镜.md` 的文件夹。

### 在 Codex 中使用

在此仓库打开 Codex，指定输入文件。例如将 `原片.mp4` 和 `口播.srt` 放在本地 `videos/` 目录，再发送以下请求。

> $video-sfx 为 videos/原片.mp4 和 videos/口播.srt 设计音效。只突出结果揭晓，反问前留白，先给我看分镜。

默认先确认分镜，再确认样片。也可以说“跳过样片，直接出全片”，或“第二次数字上升的声音再轻一点，其他地方不动”。助手无法运行命令时，可用制作台建项，交给助手修改 `音效分镜.md`，再用“校验并导入 Markdown”导回同一项目。

换工作区时复制整个 [video-sfx 目录](.agents/skills/video-sfx/)，确保目标为 `.agents/skills/video-sfx/SKILL.md`，保留素材、脚本和许可证。单独复制 Skill 仍需上述运行环境。

### 在命令行制作

在仓库根目录执行，按实际情况替换文件名。以下命令把输入和项目都放在 Git 忽略的 `videos/` 下。

```sh
python3 .agents/skills/video-sfx/scripts/sfx.py plan "videos/原片.mp4" "videos/口播.srt" --out "videos/制作"
# 先阅读 videos/制作/核对/校时.md，复听原声并编辑 videos/制作/音效分镜.md
python3 .agents/skills/video-sfx/scripts/sfx.py check "videos/制作"
python3 .agents/skills/video-sfx/scripts/sfx.py sample "videos/制作" --seconds 25
# 试听后再导出
python3 .agents/skills/video-sfx/scripts/sfx.py full "videos/制作"
```

可选参数 `--board "视频分镜.md"` 会另存合并稿，保留原稿。需要连续打点时，另选输出目录，按[科技口播动作表](.agents/skills/video-sfx/references/workflow.md#科技口播动作表)填写本片的证据与时间。动作表只用于初稿，后续用 `edit` 或改 Markdown。

## 导出与修改

| 项目内的路径 | 用途 |
| --- | --- |
| `音效分镜.md` | 当前可编辑时间表。保留项目标记、原台词和表头，素材列用 `-` 表示留白 |
| `核对/` | 校时提示、画面概览和 `inspect` 抽取的帧与原声 |
| `素材目录.csv`、`制作记录.md` | 查找可用素材、参数变化及导出记录 |
| `版本/v0001/全片/独立音效.wav` | 只含新增音效，从原片零点开始，48 kHz、24 位单声道 PCM |
| `版本/v0001/全片/完整预览.mp4` | 复制第一路视频流，将第一条原声音轨与新增音效混为双声道 AAC |
| `版本/v0001/全片/复核.md` | 核对起音、落点、峰值、重叠与片头片尾截断 |

`v0001` 只是示例。改动经 `check` 保存后生成新版本，同版重复导出另建目录。可在“校时与版本”恢复旧分镜，再次导出。备份整个项目时保留隐藏的 `.sfx/` 和原片。回到剪辑软件时，将独立 WAV 与原片零点对齐，避免给已混音的预览重复加声。

## 运行范围与隐私

- 制作台只监听本机。媒体处理在本地完成，交给 AI 助手的内容受客户端数据设置影响。分享问题前请阅读[隐私和安全说明](SECURITY.md)。
- macOS Apple Silicon 已验证源码和本地制作流程。Windows x64 试用包待实机验证，Google Antigravity 待客户端验证。其他平台可尝试源码命令行。
- 本仓库提供源码和音效。`dist/` 下的本地试用包、演示及参考视频不随 Git 分发。已有试用包可参考[制作台说明](tools/使用说明.md)。

## 更多文档

| 目标 | 从这里开始 |
| --- | --- |
| 判断何时配声、何时留白 | [声音判断](.agents/skills/video-sfx/references/direction.md) · [实录拟音与分轨工程](.agents/skills/video-sfx/references/foley.md) |
| 对齐字幕、局部换声、使用个人库、恢复旧版 | [命令与参数](.agents/skills/video-sfx/references/workflow.md) · [排错指南](docs/troubleshooting.md) |
| 运行测试、构建试用包、复现听评 | [贡献指南](CONTRIBUTING.md) · [维护与构建](docs/development.md) · [实验记录](docs/音效优化与验证计划.md) |
| 反馈与协作 | [提交问题](https://github.com/NoahStepheno/video-sfx-skill/issues/new/choose) · [行为准则](CODE_OF_CONDUCT.md) · [变更记录](CHANGELOG.md) |

## 许可

项目代码和文档采用 [MIT](LICENSE)。原创合成音使用 CC0 1.0，实录拟音由三套 CC0 录音加工而成，详见[音效来源与许可](.agents/skills/video-sfx/assets/README.md)。口播对比视频中的画面、人声、配乐及第三方素材各自适用原有许可。

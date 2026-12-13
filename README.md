# Video SFX · 口播音效设计

给助手一份带原声的 MP4 和同版 SRT。助手对照台词、画面动作和停顿编排音效，本地制作台负责生成试听和导出文件。保留原声和已有配乐。

## 想让观众注意什么？

| 视频里发生的事 | 可以这样告诉助手 |
|---|---|
| 讲故事，转折靠语气 | “只在揭晓结果时加一声，反问前留白。” |
| 演示操作，需要听出完成的瞬间 | “用实录拟音，按钮按下时轻扣一下，光标移动保持安静。” |
| 讲解数据，图表和卡片连续变化 | “用科技口播模式。卡片依次落定时用同一种短音，最后的总计再加重。” |

**编排决定何时发声。** 默认的「克制叙事」突出少数关键节点。可选的「科技口播（实验）」按已核实的动作试排，适合产品演示、教程和数据解说。一次动作可以跨句，一句话也可以有多个动作。

**选材决定声音的质感。** 两种编排都能使用[实录拟音](.agents/skills/video-sfx/references/foley.md)。例如，纸张摩擦带出展开过程，清脆按扣提示操作完成。可以按[动作查找 24 个实录音效](.agents/skills/video-sfx/assets/foley.csv)，也可以选合成音或个人素材。效果评估见[优化与验证记录](docs/音效优化与验证计划.md)。

## 开始试用

在这个仓库里打开 Codex，直接说

> $video-sfx 给这个文件夹里的口播做音效，保留转折处的停顿，先给我看分镜。

也可以指定流程，例如“跳过样片，直接出全片”或“第二次数字上升的声音再轻一点，其他地方不动”。调整会生成新版本，旧分镜和导出结果保留。

| 入口 | 安装与使用 | 本次验证 |
|---|---|---|
| [Skill](.agents/skills/video-sfx/SKILL.md) | 仓库内已就位。换工作区时复制整个 `.agents/skills/video-sfx/` 目录，或将构建好的 Skill 压缩包解压到目标项目的 `.agents/skills/`，确保路径为 `.agents/skills/video-sfx/SKILL.md` | Codex 已发现并试用。Google Antigravity 为首期适配目标，待客户端验收 |
| macOS Apple Silicon | 解压 `dist/VideoSFX-macOS-arm64.zip`，双击包内的 `VideoSFX.app` | 已在 Apple Silicon 机器上验证命令和本地浏览器制作流程 |
| Windows x64 | 解压 `dist/VideoSFX-Windows-x64.zip`，双击 `VideoSFX.exe`。供助手调用的入口是 `VideoSFX-CLI.exe` | 已构建并校验组件与架构，尚未在 Windows 运行 |

本地试用包都带运行环境，可在默认浏览器操作。无需单独配置 Python 或 FFmpeg。制作台仅监听本机，退出时点页面右上角“退出制作台”。文件、素材和渲染都在本地处理。交给 AI 助手查看的资料遵循该客户端的数据处理设置。程序没有开发者签名或公证。试用包和演示保存在本机 `dist/`，不随 Git 源码提交。请保留完整目录。更多说明见 [使用说明](tools/使用说明.md)。

## 从审阅到交付

1. **看分镜**。本地规则产生初稿、原片概览与校时提示。让助手看候选时刻附近的真实画面、听原声，确认是跟口播、跟动作，还是提前收声。可选的原视频分镜只接受 Markdown。原稿保留，合并稿另存。
2. **试听**。分镜确认后默认做 25 秒样片，可选 20–30 秒，短片按实际长度。既能听混音，也能单听新增音效。用户可指定起点、跳过样片或跳过等待。
3. **导出**。`版本/v编号/全片/独立音效.wav` 是从原片零点开始的 48 kHz、24 位单声道 PCM。`完整预览.mp4` 保留原视频流，将第一条原声音轨与新增音效混成双声道 AAC。`复核.md` 记录起音、落点、时长和峰值。
4. **修改**。让助手按镜号、时间、原句或动作调整，也可手改 `音效分镜.md`。保持原字幕、表头和项目标记。`制作记录.md` 可查看参数差异。制作台“校时与版本”支持恢复，再次导出即可。

已有项目可点“打开已有项目”，选择含 `音效分镜.md` 的目录。助手无法调用本机命令时，可先在制作台生成项目，再让助手修订此分镜，最后用“校验并导入 Markdown”接回。选择同一原片、字幕与校准值生成的音效方案。原视频分镜和合并稿供参考。

### 科技口播试排

告诉助手“用科技口播，先核对连续动作和原声”，或在制作台切换风格。源码版可以先生成待核分镜，核对后参考[同一短音连续出现](.agents/skills/video-sfx/references/actions.csv)或[最后一项加重](.agents/skills/video-sfx/references/foley-actions.csv)填写动作 CSV。先替换示例中的镜号、字幕、时间与依据。不要直接把示例动作套用到另一条片。

```sh
python3 .agents/skills/video-sfx/scripts/sfx.py plan "原片.mp4" "口播.srt" --style tech --out "科技试排"
python3 .agents/skills/video-sfx/scripts/sfx.py plan "原片.mp4" "口播.srt" --style tech --out "科技试排" --actions "动作.csv"
```

未核实的位置保留原声。相同动作组可连续使用一种点音，独立强调仍有 3.8 秒间隔保护。原声已有的动作在表中标“已有”。动作表只用于初稿，随后按编号修改 Markdown 或用 `edit`，重复运行保留手改。详见 [字段与用法](.agents/skills/video-sfx/references/workflow.md#科技口播动作表)。

### 可选视频分镜

支持按镜头分段的标题稿和表格稿。例如

| 镜号 | 台词 | 画面 | 时间 |
|---|---|---|---|
| 004 | 订单量 | 柱形开始上升 | 00:12–00:13 |
| 005 | 翻了三倍。 | 末柱停稳 | 00:13–00:14.4 |

同一声音可跨镜，合并稿用相同编号标记延续。只有时间和句子能确定对应关系时才自动关联。无法匹配的内容会提示复核。新版本仍可沿用已有的声音决定。

### 素材与语音

内置 [25 个原创合成音效与 24 个实录拟音](.agents/skills/video-sfx/assets/README.md)，含氛围、渐强、冲击、过渡和拟音。在“保存位置、字幕校时与个人素材库”中加入自己的声音，按需记住目录。个人库单个素材使用前 30 秒。项目固定实际用过或试听过的声音副本，素材移动后可复现。保留项目内的 `.sfx` 文件夹。

默认以 SRT 为准。已有 faster-whisper 和本地缓存模型时可用源码版 `align` 单独检查某个词。试用包不包含模型，缺少模型照常制作。自动初稿需要助手或创作者复核。具体创作原则见 [如何判断一处声音该不该出现](.agents/skills/video-sfx/references/direction.md)。

## 源码与验收

源码运行需 Python 3.9+ 与 FFmpeg、FFprobe，FFmpeg 需要 libx264、AAC、PCM 和常用滤镜。无需安装其他 Python 包。入口脚本先检测环境，缺少组件会给出引导。Windows 使用 `scripts\start.cmd`。完整参数、个人库、修改与恢复见 [命令表](.agents/skills/video-sfx/references/workflow.md)。

```sh
sh .agents/skills/video-sfx/scripts/start.sh doctor
python3 .agents/skills/video-sfx/scripts/sfx.py plan "原片.mp4" "口播.srt" --out "制作"
python3 .agents/skills/video-sfx/scripts/sfx.py sample "制作" --seconds 25
python3 .agents/skills/video-sfx/scripts/sfx.py full "制作"
python3 -m unittest discover -s tests -v
```

回归测试用系统 FFmpeg 生成独立合成片源。设 `VIDEO_SFX_BIN` 可指定被测 FFmpeg 和 FFprobe 目录。设 `VIDEO_SFX_CLI` 可同时检查封装后的命令入口。覆盖同句四次入场、组内节奏和独立强调、已有声音留白、重叠与过载、连续与重复原句、乱序镜头、项目版本、素材改名、原声音轨延时、可变帧率、短片、整段留白、样片从声音中途接入与局部修改。

维护者可在 Apple Silicon 上用 Python 3.12、PyInstaller 6.22.3、Go、Xcode 命令行工具、pkg-config 和 make 执行 `python tools/pack.py`，也可单独指定 `skill`、`mac` 或 `win`。首次构建需要下载校验过的依赖。`tools/build-media-mac.sh` 从源码编译媒体工具。`tools/design_bank.py` 用 NumPy 和 SciPy 重建合成素材。实录拟音单独存放在 [foley.csv](.agents/skills/video-sfx/assets/foley.csv) 与 sounds/fx-*.wav，使用原文件即可。`tools/demo.py` 使用 macOS 本地配音、Pillow 和系统 FFmpeg 生成一分钟示范片，仅供本机试听。

复现实验用 [tools/audition.py](tools/audition.py)。默认从 `dist/示例` 读取原片、字幕、视频分镜和 v0003，输出到新的 `dist/音效验证` 轮次。若没有本机基线，先用 `tools/demo.py` 生成片源，再运行以下命令。重建版会单独标记，输出目录不能与既有轮次重名。

```sh
python3 tools/audition.py --source .build/示范原片 --out dist/重建对照
python3 tools/audition.py --source .build/示范原片 --out dist/重建对照 --more
```

在 Windows 仓库中把试用包解压到 `dist/` 后，`tools\test-windows.cmd` 可用包内解释器和媒体工具执行回归测试，覆盖命令行、手动导入与本机试听接口。

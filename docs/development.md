# 维护与构建

[贡献指南](../CONTRIBUTING.md) · [排错](troubleshooting.md) · [试用包使用说明](../tools/使用说明.md)

在仓库根目录运行命令。日常开发使用源码即可。`.build/` 是本机构建缓存，`dist/` 存放打包和试听结果，`videos/` 留给本地片源。这三个目录均不提交。

## 代码导览

| 路径 | 职责 |
| --- | --- |
| [SKILL.md](../.agents/skills/video-sfx/SKILL.md) 与 [references/](../.agents/skills/video-sfx/references/) | 助手工作流、编排依据、命令约定与动作表 |
| [sfx.py](../.agents/skills/video-sfx/scripts/sfx.py) | 命令解析、自检、可选的本地词级定位 |
| [studio.py](../.agents/skills/video-sfx/scripts/studio.py) 和 [studio.html](../.agents/skills/video-sfx/scripts/studio.html) | 本机 HTTP 服务、文件选择、审阅与播放 |
| [story.py](../.agents/skills/video-sfx/scripts/story.py) | SRT 和分镜解析、镜头关联、候选编排及 Markdown 校验 |
| [project.py](../.agents/skills/video-sfx/scripts/project.py) | 输入校验、项目创建、版本保存、回退与导出报告 |
| [bank.py](../.agents/skills/video-sfx/scripts/bank.py) | 内置与个人素材索引、内容校验和项目副本 |
| [media.py](../.agents/skills/video-sfx/scripts/media.py) | 调用 FFmpeg、提取画面和原声、渲染独立轨及混音 |

CLI 和浏览器共用项目逻辑。`plan` 以 MP4 内容摘要、字幕文本和校准偏移识别输入，创建 `.sfx/` 和首版分镜。`音效分镜.md` 是可编辑时间表。`check` 校验并保存有变化的版本，`sample` 和 `full` 按这个时间表导出。内部时间以毫秒计，48 kHz 下每毫秒对应 48 个单声道采样。修改时间计算时要覆盖跨样片边界的声音。

## 开发与测试

```sh
python3 .agents/skills/video-sfx/scripts/sfx.py doctor
python3 -m unittest discover -s tests -v
```

[测试套件](../tests/test_sfx.py)用系统 FFmpeg 生成临时片源，覆盖原声音轨延时、可变帧率、留白、分镜合并、动作表、素材固定、样片与全片一致性、恢复和本机制作台请求。测试期间需要能在回环地址监听临时端口。回归结果不能代替实际试听。

| 可选环境变量 | 含义 |
| --- | --- |
| `VIDEO_SFX_BIN` | 源码优先查找 FFmpeg 和 FFprobe 的目录。封装入口使用包内工具，测试造片仍直接调用 `PATH` 上的 `ffmpeg` |
| `VIDEO_SFX_CLI` | 让涉及 CLI 子进程的测试调用指定的完整可执行文件路径，其他测试仍导入源码 |
| `VIDEO_SFX_HOME` | 存放 `library.txt` 的配置目录，默认在用户主目录的 `.video-sfx/` |

## 打包

[pack.py](../tools/pack.py) 支持 `skill`、`mac` 和 `win`，可一次指定多个目标。省略目标会构建全部。打包会更新 `dist/` 下的同名 ZIP 和 `SHA256SUMS.txt`。先备份要保留的旧包，分发前检查清单中是否混入其他本地 ZIP。

### 仅制作 Skill

```sh
python3 tools/pack.py skill
python3 -m zipfile -t dist/video-sfx-skill.zip
```

该目标仅使用标准库。将 ZIP 解压到工作区的 `.agents/skills/` 下，得到 `video-sfx/SKILL.md`。目录内的 [LICENSE](../.agents/skills/video-sfx/LICENSE) 与[根许可证](../LICENSE)保持一致，便于单独复制 Skill。归档包含脚本、音效、来源和参考资料，不含 Python 或媒体工具。打包前检查 Skill 目录，避免把调试文件一起收进去。

### macOS Apple Silicon

现有构建使用 Python 3.12.12、PyInstaller 6.22.3、Xcode 命令行工具、pkg-config、make 和 curl。使用独立虚拟环境。首次构建会运行 [build-media-mac.sh](../tools/build-media-mac.sh)，下载并校验 FFmpeg 和 x264 的源码，再编译媒体工具。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install PyInstaller==6.22.3
.venv/bin/python tools/pack.py mac
```

输出为 `dist/VideoSFX-macOS-arm64.zip`。打包脚本使用本地临时签名并运行 `doctor`。可使用包内入口和媒体工具复测。

```sh
app="$PWD/dist/VideoSFX-macOS-arm64/VideoSFX.app/Contents"
VIDEO_SFX_BIN="$app/Frameworks/bin" VIDEO_SFX_CLI="$app/MacOS/VideoSFX" python3 -m unittest discover -s tests -v
```

### Windows x64

在上述构建机安装 Go 和 curl。打包脚本会下载并核对嵌入式 CPython 和 FFmpeg 归档，用 Go 交叉编译[两个启动入口](../tools/launcher.go)，检查 EXE 的目标架构。

```sh
python3 tools/pack.py win
```

输出为 `dist/VideoSFX-Windows-x64.zip`。在 Windows 仓库中解压到 `dist/VideoSFX-Windows-x64/` 后，用命令提示符执行 `tools\test-windows.cmd`。另用 `VideoSFX.exe` 实测文件选择、中文路径、试听、导出、重开与退出。交叉编译和架构检查不能证明客户端可用。

### 分发前检查

- 仅使用本轮产物。在 macOS 可运行 `(cd dist && shasum -a 256 -c SHA256SUMS.txt)`。解压后核对入口和目录，分别运行自检、回归和一次真实导出。
- 检查桌面包 `licenses/VideoSFX.txt`、`Audio-Credits.md`、两份音效目录和第三方声明。依赖版本、来源和构建配置见[随包说明](../tools/使用说明.md)、[打包脚本](../tools/pack.py)及[媒体构建脚本](../tools/build-media-mac.sh)。
- 当前桌面包用于本地验证。对外分发前核对每个第三方组件的许可证与对应源码交付安排、目标平台签名和公证状态，记录实际验证范围。更新[变更记录](../CHANGELOG.md)。

## 可选的素材与听评工具

- [design_bank.py](../tools/design_bank.py) 需要 NumPy 与 SciPy，会重写合成 WAV 和 `library.csv`。在独立工作副本运行，检查二进制差异。保留 `foley.csv` 和 `fx-*.wav`，它们来自单独的[录音来源](../.agents/skills/video-sfx/assets/README.md)。
- [demo.py](../tools/demo.py) 需要 macOS 的 `say`、Tingting 声音、Hiragino Sans GB 字体、Pillow 和系统 FFmpeg。它会在 `.build/示范原片/` 生成一分钟的原片、字幕和视频分镜。
- [audition.py](../tools/audition.py) 默认读取本机 `dist/示例/` 及其中的 v0003 基线。新克隆可用以下命令生成重建版。每次完整实验选新的输出目录，`--more` 继续同一轮。详见[实验记录](音效优化与验证计划.md)。

```sh
python3 tools/demo.py
python3 tools/audition.py --source .build/示范原片 --out dist/重建对照
python3 tools/audition.py --source .build/示范原片 --out dist/重建对照 --more
```

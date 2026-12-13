# 参与 Video SFX

欢迎提交可复现的问题、音效听评、文档修正和代码变更。讨论与评审请遵守[行为准则](CODE_OF_CONDUCT.md)。潜在漏洞请按[安全说明](SECURITY.md)私下报告。

## 反馈问题或建议

先在 [Issues](https://github.com/NoahStepheno/video-sfx-skill/issues) 搜索相同现象。给出操作系统与架构、源码提交号或试用包版本、使用入口、复现步骤、预期和实际结果。涉及 FFmpeg 时附上已隐藏本地路径的 `doctor` 输出。

音效问题请给出**时间、编号、听到的现象与想要的变化**。例如“1.230 秒的 A3 遮住了数字，降低 3 dB 后在手机外放上更清楚”。注明试听设备、原声是否已有配乐，以及比较时哪些条件保持不变。可用[四张卡片示例](examples/README.md)代替私人片源。

## 开发环境

1. Fork 仓库并克隆自己的副本，从 `main` 创建主题分支。
2. 按[快速开始](README.md#快速开始)配置 Python、FFmpeg 和 FFprobe。源码测试需要系统 `ffmpeg` 在 `PATH` 上，支持 `lavfi` 合成输入。无需下载模型、真实视频或试用包。
3. 从仓库根目录执行以下命令。在 Windows 上可用 `py -3` 代替 `python3`。

```sh
python3 .agents/skills/video-sfx/scripts/sfx.py doctor
python3 -m unittest discover -s tests -v
git diff --check
```

要验证当前源码，直接执行 `sfx.py`。启动脚本可能优先运行已有试用包。模块分工、可选工具和各平台打包步骤见[维护与构建](docs/development.md)。

## 按变更类型验证

| 改动 | 建议验证 |
| --- | --- |
| 编排、动作表或 Markdown | 在 [tests/test_sfx.py](tests/test_sfx.py) 增加最小输入，核对编号、留白、同组动作、手改后重跑与回退 |
| 媒体处理 | 用合成片源比较样片和全片的同一时间窗，检查音轨起点、重叠、边界、采样数和峰值 |
| 本地制作台 | 在浏览器新建、重开、导入并导出一次，检查其他窗口已修改分镜时的提示 |
| 声音素材 | 说明来源、许可和加工方式，登记稳定编号、时长、触点和建议峰值。保留已有音色和编号，换音色时新增编号 |
| 文档或打包 | 在干净目录运行示例，检查相对链接、归档目录结构、许可文件和自检结果 |

手工听评请区分测量值和主观感受。涉及默认编排变更时，附一组同底轨、同时间窗的对照，说明实际听过哪些段落。可参考[听评记录](docs/音效优化与验证计划.md#单轮记录模板)。

## 提交 Pull Request

- 一个 PR 聚焦一个问题。说明动机、用户可见变化、验证命令、运行平台和未验证范围。新增参数时同步更新[制作命令](.agents/skills/video-sfx/references/workflow.md)和相关示例。
- 提交前用 `git status --short`、`git diff --cached --stat` 和 `git diff --cached --check` 检查暂存区。不要提交个人素材、真实字幕、制作项目、缓存或本机试用包。
- 仅提交有权分享的内容。代码与文档采用 [MIT](LICENSE)，新增音频需明确允许随仓库及独立 Skill 再分发，按[素材说明](.agents/skills/video-sfx/assets/README.md)登记。

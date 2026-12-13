# 常见问题

[快速开始](../README.md#快速开始) · [命令参考](../.agents/skills/video-sfx/references/workflow.md) · [安全报告](../SECURITY.md)

本文从仓库根目录运行源码。Windows 可将 `python3` 换成 `py -3`。示例中的项目路径和分镜编号请替换成自己的值。修复之前先复制未保存的编辑内容。

## 自检通过，为什么制作样片时仍然报错？

`doctor` 检查媒体工具、内置库和 PCM 读写。视频编码、滤镜以及特定输入的解码能力需要在实际制作时验证。

```sh
python3 .agents/skills/video-sfx/scripts/sfx.py doctor
python3 .agents/skills/video-sfx/scripts/sfx.py --help
ffmpeg -version
ffprobe -version
```

- 找不到程序时，把包含两个可执行文件的目录加入 `PATH`，或在当前终端设置 `VIDEO_SFX_BIN`。例如 macOS 和 Linux 可用 `export VIDEO_SFX_BIN="/path/to/bin"`，PowerShell 可用 `$env:VIDEO_SFX_BIN = 'C:\ffmpeg\bin'`。再次运行 `doctor`，确认实际路径。
- 提示 `Unknown encoder 'libx264'`、`Unknown encoder 'aac'` 或缺少滤镜时，换用包含相应功能的 FFmpeg。测试和[合成示例](../examples/README.md)另外需要 `PATH` 中的系统 FFmpeg 支持 `lavfi`。
- `start.sh` 和 `start.cmd` 可能优先运行已解压的试用包。修改了源码却看不到变化时，用上面的 Python 入口。桌面包缺少组件时重新完整解压。

## 无法建项，或字幕与原片错位

1. 确认输入是现有的 `.mp4` 与 `.srt` 文件。MP4 需要视频流和音频流。多音轨视频请先确认第一条音轨就是要混入的底轨。
2. SRT 推荐 UTF-8。每条字幕使用唯一序号，开始时间按顺序排列，结束晚于开始，条目间空一行。末条字幕校准后超出片尾 0.5 秒以上会拒绝建项。参考[最小字幕](../examples/cards.srt)。
3. 核对 `核对/校时.md` 的开头、中段和结尾。若台词始终比字幕晚 200 ms，可另建项目运行下列命令。若偏差逐渐扩大或中途跳变，先找到同一剪辑版的字幕。

```sh
python3 .agents/skills/video-sfx/scripts/sfx.py plan videos/input.mp4 videos/input.srt --offset-ms 200 --out videos/aligned
```

正偏移让字幕时间向后移动，原 SRT 保持不变。动作表的落点使用原片绝对时间，无需再叠加偏移。更换 MP4 内容、字幕、偏移或风格时请选择新的空目录。

## 初稿没有声音或缺少某个素材

- 运行 `check` 看实际有声条数。`-` 表示留白。科技口播模式需要[经过核对的动作表](../.agents/skills/video-sfx/references/workflow.md#科技口播动作表)或手工指定声音。已手改的项目请使用 `edit`，比较另一组动作时另建项目。
- 旧项目保留创建时的素材索引。检查项目内的 `素材目录.csv`。旧索引没有 `fx-` 时，可在新版中新建项目做对照。
- 个人库移动后，用 `library --set "新目录" --project "videos/制作"` 重新索引。若提示项目内副本改变，从备份恢复对应文件。不要手改 `.sfx/index.csv` 或更换同名 WAV。

## 导入、手改或恢复失败

只导入同一 MP4、字幕和偏移生成的 `音效分镜.md`。原视频分镜和合并稿 `视频分镜（含音效）.md` 供参考。保留首部项目标记、音效表头与完整原台词表，每条字幕都要被至少一行引用。编号不可重复，留白也要写原因。

```sh
python3 .agents/skills/video-sfx/scripts/sfx.py check "videos/制作"
```

制作台提示其他窗口已修改时，先另存当前文本，重开项目并比较差异。需要恢复时，从 `版本/` 选一个确实存在的版本号。恢复前另存当前草稿，恢复后重新导出。

```sh
python3 .agents/skills/video-sfx/scripts/sfx.py restore "videos/制作" v0002
python3 .agents/skills/video-sfx/scripts/sfx.py full "videos/制作"
```

若原片移动，保留 `.sfx/`，把同名、内容相同的原片放回项目目录的上一级。也可用新路径、相同字幕与原偏移再次执行 `plan`，将 `--out` 指向已有项目。

## 听起来太响、对不齐或预览没有画面

- 落点是希望听到动作的时刻。渲染会减去素材的提前量，`复核.md` 中的起音通常更早。裁长从素材开头算，必须超过素材落点，设为 0 可恢复全长。
- 提示过载时，在对应时间附近检查重叠，减少一处声音，或把其中一处降低 3 dB。例如 `python3 .agents/skills/video-sfx/scripts/sfx.py edit "videos/制作" --id A3 --delta -3`。重新导出，在相同时间窗复听人声。
- 全片复制原视频流，浏览器可能无法解码。先用系统播放器打开导出的 MP4，再比较转为 H.264 的样片。若只有制作台打不开，可用 `studio --no-browser` 启动，在同一台机器打开终端输出的新地址。

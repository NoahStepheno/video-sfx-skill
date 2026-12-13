# 两秒示例 · 四张卡片

[返回首页](../README.md) · [动作表字段](../.agents/skills/video-sfx/references/workflow.md#科技口播动作表)

本例让四张卡片分别在 0.250、0.780、1.230 和 1.620 秒出现，配同一种短音，再单独调轻第三次。全程使用合成画面、静音音轨、[一条字幕](cards.srt)和[四个动作](../.agents/skills/video-sfx/references/actions.csv)。它演示音画同步和版本管理，无法检验真人口播是否被遮盖。

## 1. 生成片源

从仓库根目录运行。需要系统 FFmpeg 支持 `lavfi`、`drawbox`、libx264 和 AAC。下方命令适用于 macOS、Linux 终端及 PowerShell，Windows 把 `python3` 换成 `py -3`。输出位于已忽略的 `dist/`，无需下载示例视频。

```sh
python3 -c "from pathlib import Path; Path('dist').mkdir(exist_ok=True)"
ffmpeg -n -v error -f lavfi -i "color=c=0x102335:s=480x270:r=100:d=2,drawbox=x=20:y=75:w=95:h=120:c=0x89DDD2:t=fill:enable='gte(t,0.250)',drawbox=x=135:y=75:w=95:h=120:c=0x89DDD2:t=fill:enable='gte(t,0.780)',drawbox=x=250:y=75:w=95:h=120:c=0x89DDD2:t=fill:enable='gte(t,1.230)',drawbox=x=365:y=75:w=95:h=120:c=0x89DDD2:t=fill:enable='gte(t,1.620)'" -f lavfi -i "anullsrc=r=48000:cl=stereo:d=2" -c:v libx264 -pix_fmt yuv420p -c:a aac dist/cards.mp4
```

`-n` 会拒绝覆盖已有文件。若上次已成功生成 `dist/cards.mp4`，直接复用即可。

## 2. 生成分镜并导出

```sh
python3 .agents/skills/video-sfx/scripts/sfx.py plan dist/cards.mp4 examples/cards.srt --style tech --actions .agents/skills/video-sfx/references/actions.csv --out dist/cards-project
python3 .agents/skills/video-sfx/scripts/sfx.py check dist/cards-project
python3 .agents/skills/video-sfx/scripts/sfx.py full dist/cards-project
```

首次运行应显示 `v0002`、4 条记录、4 个声音。`v0001` 是待核初稿，`v0002` 应用了动作表。打开 `dist/cards-project/版本/v0002/全片/完整预览.mp4`，观察四次入场。用同目录的 `复核.md` 核对落点。`card` 的设计触点在素材开头后 3 ms，因此第一次起音在 0.247 秒。

## 3. 只改第三声，再恢复

```sh
python3 .agents/skills/video-sfx/scripts/sfx.py edit dist/cards-project --id A3 --delta -3
python3 .agents/skills/video-sfx/scripts/sfx.py full dist/cards-project
```

比较 `v0002` 和 `v0003` 的 `复核.md`。A3 的目标峰值应从 −25 变为 −28 dBFS，四个落点都不变。两次导出保留在各自的版本下。

```sh
python3 .agents/skills/video-sfx/scripts/sfx.py restore dist/cards-project v0002
python3 .agents/skills/video-sfx/scripts/sfx.py check dist/cards-project
```

首次按顺序操作后，恢复得到 `v0004`，版本历史仍在。要交付这个版本，再执行 `full`。重复运行 `plan` 会保留已有修改，实际版本以命令输出为准。

换成自己的视频时，使用对应的 SRT 和新的输出目录。按片中真实动作另填 CSV，或省略 `--style tech` 和 `--actions` 使用默认风格。

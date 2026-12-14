# Video SFX

[简体中文](README.md) · [Worked example](examples/README.md) · [CLI reference](.agents/skills/video-sfx/references/workflow.md)

Video SFX adds sound effects to Chinese-language narration videos. Start with an **MP4 with audio** and **matching SRT subtitles**. Review a Markdown cue sheet, audition a short mix, then export a separate effects track and a mixed video. The interface, cue sheets and detailed guides are in Chinese.

## One voiceover, three mixes

**[▶ Listen to all three mixes (23.7 seconds)](https://github.com/NoahStepheno/video-sfx-skill/raw/refs/heads/main/examples/voiceover/comparison.mp4)** · [MP4 in this repository (2.7 MB)](examples/voiceover/comparison.mp4)

The same 7.9 seconds of Mandarin narration play three times. Watch the red cost bar rise, then listen as the net loss appears. Which mix makes the figures easiest to hear?

[![At 0 seconds, hear the voice and music alone. At 7.9 seconds, hear the original Remotion effects. At 15.8 seconds, hear the Video SFX wood tap, bass rise and low impact.](examples/voiceover/comparison.en.svg)](examples/voiceover/comparison.mp4)

All three mixes keep the voice and music. The second uses the original edit’s Remotion presets. The third uses Video SFX Foley timed by hand to [revenue](.agents/skills/video-sfx/assets/sounds/fx-badge.wav), [costs](.agents/skills/video-sfx/assets/sounds/fx-cost.wav) and [net loss](.agents/skills/video-sfx/assets/sounds/fx-deficit.wav). This reviewed example was part of [development testing](docs/音效优化与验证计划.md).

## Choose a style

Use the local browser studio, run the CLI, or ask a coding assistant to review timing and revise the cue sheet. The default style makes sparse suggestions. The experimental `tech` style accepts a CSV of verified actions, including multiple events per subtitle. Without that CSV, it leaves the cues pending review. The tool does not separate an existing mix or compose music.

Both styles allow light cues at ordinary cuts. Leave at least 1.2 seconds between independent taps and 3.8 seconds when either cue is an accent. In the [example action sheet](.agents/skills/video-sfx/references/caption-actions.csv), two independent taps before the reveal yield to that accent. The cue sheet identifies the retained event and its time. Grouped sequences keep their existing timing rules.

## Run from source

Install Python 3.9+ and put `ffmpeg` and `ffprobe` on your `PATH`. Use an [FFmpeg build](https://ffmpeg.org/download.html) with libx264, AAC, PCM and audio/video filters. The core workflow needs no third-party Python packages. On Windows use `py -3` in place of `python3`.

```sh
git clone https://github.com/NoahStepheno/video-sfx-skill.git
cd video-sfx-skill
python3 .agents/skills/video-sfx/scripts/sfx.py doctor
python3 .agents/skills/video-sfx/scripts/sfx.py studio
```

The browser studio listens on loopback. Choose your MP4 and SRT, then click **生成音效初稿** to draft cues. Review the original audio and frames before clicking **制作样片** for a sample or **导出全片** for the full export. Close the service with **退出制作台**.

For Codex, open this repo or copy the complete [.agents/skills/video-sfx](.agents/skills/video-sfx/) directory to the same path in your workspace. Ask `$video-sfx` to prepare a cue sheet first. Check your assistant's data settings before sharing footage.

## CLI workflow

Place your files under `videos/` or replace the paths below. For a synthetic input, follow the commands in the [two-second example](examples/README.md).

```sh
python3 .agents/skills/video-sfx/scripts/sfx.py plan videos/input.mp4 videos/input.srt --out videos/project
# Review videos/project/音效分镜.md before continuing.
python3 .agents/skills/video-sfx/scripts/sfx.py check videos/project
python3 .agents/skills/video-sfx/scripts/sfx.py sample videos/project --seconds 25
python3 .agents/skills/video-sfx/scripts/sfx.py full videos/project
```

Find the full export under `videos/project/版本/vNNNN/全片/`. Align `独立音效.wav` (48 kHz, 24-bit mono PCM) to time zero in your editor. `完整预览.mp4` copies the first video stream and mixes the first original audio stream with the effects as stereo AAC. `复核.md` lists timing, peaks and overlaps. Keep the original MP4 and the entire project, including `.sfx/`, to resume work.

The source workflow has been tested on Apple Silicon. Windows x64 packages and Google Antigravity still need verification on their target systems. Local preview packages are excluded from Git.

## Project resources

See the [contribution guide](CONTRIBUTING.md), [build instructions](docs/development.md), [security policy](SECURITY.md), [code of conduct](CODE_OF_CONDUCT.md) and [changelog](CHANGELOG.md).

Code and documentation use the [MIT License](LICENSE). The 25 synthetic sounds are CC0 1.0. The 24 layered Foley effects use CC0 recordings. See the [audio credits](.agents/skills/video-sfx/assets/README.md) for sources. The footage, narration, music and third-party assets in the comparison video retain their original terms.

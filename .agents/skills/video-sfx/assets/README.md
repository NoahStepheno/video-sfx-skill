# 内置音效

内置 25 个原创合成音效与 24 个实录分层拟音。Skill 中的 WAV 位于 `assets/sounds/`，代码和文档的 MIT 许可与音效来源分别列明。

- [原创合成音效](library.csv)由仓库的 `tools/design_bank.py` 生成，按 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) 提供。
- [实录拟音](foley.csv)采用下表列出的 CC0 录音制作，编号以 `fx-` 开头。重建合成库不会改动它们。
- 用户的片源、人声、个人库及第三方工具不在上述声明内。

## 实录拟音

以下三套采样来自项目已有的 CC0 录音包。拟音经过变速、滤波、裁剪、包络和分层，不含参考视频声音、创作者人声或配乐。

| 来源与许可 | 使用的录音 | 作用 |
|---|---|---|
| [OwlishMedia · 202 More Sound Effects](https://opengameart.org/content/202-more-sound-effects) · CC0 | Cloth_01、Cloth_02、Money_02、Stationery_10、Stationery_11、Key_Lock_Door_25 | 滑动、纸面、金属与机械收合 |
| [Kenney · UI Sound Effects](https://opengameart.org/content/51-ui-sound-effects-buttons-switches-and-clicks) · CC0 | switch10、switch11、switch24 | 扣合、短点和连续计数 |
| [Vehicle · Fantasy Accessory SFX Library](https://opengameart.org/content/fantasy-accessory-sfx-library) · CC0 | wood-bowl-put-wood-03、wood-bowl-hit-wood-spoon-01、bottle-clay-uncork-01、bottle-glass-uncork-02、coinflip-02 | 木质主体、回弹、沉落和钱币尾音 |

24 个 `fx-` 文件均为 48 kHz 单声道 WAV。目录中的“落点”表示从文件起点到设计触点的时长，四舍五入到毫秒。文件总时长向上取整。建议峰值由一次真人口播试配中各素材的线性增益中位数乘以对应 WAV 峰值后换算为 dBFS。实际混音请对照人声和背景音乐复核。

`library.csv` 中的落点是听觉设计标记，单位为毫秒。渲染时按目标落点反推起音时间，用每个音效的实际最大振幅计算增益。

## 科技口播候选筛选记录

原有 15 个编号和音频保持不变。以下 10 个新编号均为本仓库原创合成，按上述 CC0 1.0 随库分发，无外部采样。设计落点和建议峰值可在 `library.csv` 中查阅。下表的电平只用于起步，感知位置与听感仍待真人复听。

| 编号 | 场景与强弱 | 全长 / 落点 ms | 建议 dBFS | 筛选状态与复听要点 |
|---|---|---:|---:|---|
| card | 卡片双叩，中轻 | 116 / 3 | −25 | 已出对照，连用四次是否像报警 |
| snap | 干点击，轻 | 82 / 2 | −26 | 已出对照，检查硬边是否抢字 |
| pop | 圆润弹出，中轻 | 140 / 6 | −25 | 已出对照，低音量是否清楚 |
| dot | 细点，轻 | 76 / 3 | −28 | 已出对照，检查尖刺 |
| slide | 明亮上滑，轻 | 162 / 92 | −26 | 已出对照，检查尾音 |
| sweep | 柔和上滑，中轻 | 194 / 114 | −25 | 已出换声和第二点降 3 dB 对照，检查遮字 |
| glint | 明亮前拍，中 | 224 / 8 | −24 | 待配对复听，避免抢后拍 |
| knock | 短低击，中重 | 310 / 9 | −23 | 待核手机外放重量 |
| title | 章节切入，重 | 530 / 15 | −22 | 待核尾音是否侵入下句 |
| rustle | 纸面展开，轻 | 420 / 173 | −27 | 待核材质与可见动作是否一致 |

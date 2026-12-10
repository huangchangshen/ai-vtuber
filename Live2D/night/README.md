# 深夜电台 · 夜景说明

页面入口：`/Live2D/night.html`（主程序启动后访问 `http://127.0.0.1:12345/Live2D/night.html`）。

## 换背景图

把你的图命名为 `bg.jpg`、`bg.png` 或 `bg.webp`，放到本目录（`Live2D/night/`）即可。
页面加载时会自动探测并淡入，内置的雨窗夜景会自动隐藏。

建议：

- 尺寸 1080×1920（竖屏），或至少保持 9:16。
- 画面整体偏暗、留出中间和下方的文字区域；太亮会压不住字幕。
- 不需要抠图，整张图直接铺满。

## 声音

- 环境声在项目根目录 `ambient/`：`rain.mp3`、`fireplace.mp3`、`night.mp3`、`soft-noise.mp3`。
  换素材直接替换同名文件；重新生成用 `tools/night/make_ambient.py`。
- 人声 3D 处理在 `utils/night/night_audio.py`，配置在 `config.json` 的 `night.audio`：
  - `pan_pattern`：每句话的左右方位
  - `pan_amount`：左右偏移幅度
  - `side_gain` / `haas_*`：立体声展宽
  - `echo_delays` / `echo_decays`：短反射/房间感
  - `highpass_hz` / `lowpass_hz`：声音的远近和柔和度
- 真正的气声耳语需要一段干净的人声参考（30 秒以上），用 Fish Audio / GPT-SoVITS 克隆；
  edge-tts 只能做“慢速温柔女声”，不是真耳语。

## 故事

- 文本放在项目根目录 `night_stories/*.txt`，每个文件一个故事，空行分段。
- 配置在 `config.json` 的 `night.story`：
  - `idle_seconds`：多久没人说话开始讲故事
  - `cooldown_seconds`：两个故事之间至少隔多久
  - `paragraph_max_chars`：每段最多多少字（越短，弹幕插队等待越短）

## 字幕

字幕服务是 `tools/caption_printer.py`（5500 端口），口型/声波是
`tools/songroom_lipsync.py`（写 `out/songroom/mouth.json`）。
夜景页面读 `http://127.0.0.1:5500/state` 和 `/out/songroom/mouth.json`。

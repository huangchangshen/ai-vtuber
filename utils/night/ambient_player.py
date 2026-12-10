"""深夜电台的本地环境声播放器。

和 BGM 播放器的区别：
- 只读本地 ambient/ 目录，不联网、不依赖网易云，避免版权和限流问题；
- 循环播放，按 ambient.rotate_seconds 轮换；
- 说话时平滑压低音量，说完再抬回来。
"""
import json
import os
import random
import threading
import time

from utils.audio_handle.ducking import clamp_ratio
from utils.audio_handle.playback_stream import PlaybackStream
from utils.my_log import logger


class AmbientPlayer:
    def __init__(self, config, is_voice_busy, is_song_busy=None):
        self.config = config
        self.is_voice_busy = is_voice_busy
        self.is_song_busy = is_song_busy or (lambda: False)
        # BGM 用 channel 2，点歌用 3，这里用 4，互不抢通道
        self.stream = PlaybackStream(4)
        self._running = False
        self._thread = None
        self._files = []
        self._index = 0
        self._current = None
        self._level = 1.0
        self._started_at = 0.0
        self._last_missing_log = 0.0

    def _settings(self):
        cfg = self.config.get("ambient") or {}
        return {
            "enable": bool(cfg.get("enable", False)),
            "dir": cfg.get("dir", "ambient"),
            "volume": float(cfg.get("volume", 0.32)),
            "duck_ratio": clamp_ratio(cfg.get("duck_ratio"), 0.22),
            "rotate_seconds": float(cfg.get("rotate_seconds", 240)),
            "fade_seconds": float(cfg.get("fade_seconds", 2.0)),
        }

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="ambient-player")
        self._thread.start()
        logger.info("[AMBIENT] 环境声播放器已启动")

    def stop(self):
        self._running = False
        self._fade_out(1.0)
        self.stream.stop()
        logger.info("[AMBIENT] 已停止")

    def _scan(self, folder):
        exts = (".mp3", ".wav", ".ogg", ".flac", ".m4a")
        if not os.path.isdir(folder):
            return []
        files = [
            os.path.join(folder, name)
            for name in os.listdir(folder)
            if name.lower().endswith(exts)
        ]
        random.shuffle(files)
        return files

    def _ensure_files(self, cfg):
        if self._files:
            return True
        folder = os.path.join(os.getcwd(), cfg["dir"])
        self._files = self._scan(folder)
        if not self._files:
            now = time.monotonic()
            if now - self._last_missing_log > 30:
                logger.warning(f"[AMBIENT] {folder} 里没有音频文件，先保持安静")
                self._last_missing_log = now
            return False
        logger.info(f"[AMBIENT] 找到 {len(self._files)} 个环境声文件")
        return True

    def _play_next(self, cfg):
        if not self._ensure_files(cfg):
            return
        path = self._files[self._index % len(self._files)]
        self._index += 1
        try:
            self.stream.set_volume(cfg["volume"] * self._level)
            self.stream.load(path)
            self.stream.play(loops=-1)
            self._current = path
            self._started_at = time.monotonic()
            self._publish(path)
            logger.info(f"[AMBIENT] 播放：{os.path.basename(path)}")
        except Exception as e:
            logger.error(f"[AMBIENT] 播放失败 {path}: {e}")
            self._current = None
            self._started_at = time.monotonic()

    def _publish(self, path):
        """给夜景页面写当前环境声，读不到也没关系。"""
        try:
            out = os.path.join(os.getcwd(), "out", "night")
            os.makedirs(out, exist_ok=True)
            data = {
                "track": os.path.splitext(os.path.basename(path))[0],
                "at": time.time(),
            }
            tmp = os.path.join(out, ".ambient.json.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(tmp, os.path.join(out, "ambient.json"))
        except Exception as e:
            logger.debug(f"[AMBIENT] 写入当前曲目失败：{e}")

    def _fade_to(self, target, seconds=2.0):
        start = self._level
        steps = max(1, int(seconds / 0.08))
        for i in range(1, steps + 1):
            self._level = start + (target - start) * i / steps
            cfg = self._settings()
            self.stream.set_volume(cfg["volume"] * self._level)
            time.sleep(0.08)
        self._level = target

    def _fade_out(self, seconds=2.0):
        try:
            self._fade_to(0.0, seconds)
        except Exception:
            pass

    def _loop(self):
        while self._running:
            cfg = self._settings()
            if not cfg["enable"]:
                if self.stream.get_busy():
                    self.stream.stop()
                    self._current = None
                time.sleep(1.0)
                continue

            busy = bool(self.is_voice_busy() or self.is_song_busy())
            target = cfg["duck_ratio"] if busy else 1.0
            if self.stream.get_busy() and abs(self._level - target) > 0.02:
                self._fade_to(target, 2.5 if busy else 4.0)

            if not self.stream.get_busy():
                self._play_next(cfg)
            elif cfg["rotate_seconds"] > 0 and time.monotonic() - self._started_at > cfg["rotate_seconds"]:
                logger.info("[AMBIENT] 轮换环境声")
                self._fade_out(cfg["fade_seconds"])
                self.stream.stop()
                self._current = None
                self._play_next(cfg)
                self._fade_to(1.0, cfg["fade_seconds"])

            time.sleep(0.25)

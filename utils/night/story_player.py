"""没人说话时，自动朗读睡前故事。

设计目标：
- 不联网找故事，故事放在 night_stories/ 的 txt 里；
- 只有直播间安静一段时间才开口，有人说话时自动让位；
- 一次读完一个故事，读完后冷却一段时间，避免一直念。
"""
import os
import random
import re
import threading
import time

import utils.my_global as my_global
from utils.audio import Audio
from utils.message import build as build_message
from utils.my_log import logger


class StoryPlayer:
    def __init__(self, my_handle):
        self.handle = my_handle
        self.config = my_handle.config
        self.audio = my_handle.audio
        self._running = False
        self._thread = None
        self._stories = []
        self._story_index = 0
        self._current_story = None
        self._narrating = False
        self._last_activity = time.monotonic()
        self._last_story_end = 0.0

    def _settings(self):
        cfg = (self.config.get("night") or {}).get("story") or {}
        return {
            "enable": bool(cfg.get("enable", False)),
            "dir": cfg.get("dir", "night_stories"),
            "idle_seconds": float(cfg.get("idle_seconds", 75)),
            "cooldown_seconds": float(cfg.get("cooldown_seconds", 300)),
            "paragraph_max_chars": int(cfg.get("paragraph_max_chars", 110)),
        }

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="night-story")
        self._thread.start()
        logger.info("[STORY] 睡前故事播放器已启动")

    def stop(self):
        self._running = False
        logger.info("[STORY] 已停止")

    def _load_stories(self, folder):
        if self._stories:
            return True
        if not os.path.isdir(folder):
            logger.warning(f"[STORY] 故事目录不存在：{folder}")
            return False
        files = [os.path.join(folder, name) for name in os.listdir(folder) if name.lower().endswith(".txt")]
        files.sort()
        random.shuffle(files)
        self._stories = files
        logger.info(f"[STORY] 载入 {len(files)} 个睡前故事")
        return bool(files)

    def _split_paragraphs(self, text, max_chars):
        text = re.sub(r"\r\n?", "\n", text).strip()
        raw = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        if not raw:
            raw = [text]
        result = []
        for para in raw:
            if len(para) <= max_chars:
                result.append(para)
                continue
            sentences = re.split(r"(?<=[。！？；])", para)
            buf = ""
            for sentence in sentences:
                sentence = sentence.strip()
                if not sentence:
                    continue
                if len(buf) + len(sentence) > max_chars and buf:
                    result.append(buf)
                    buf = sentence
                else:
                    buf += sentence
            if buf:
                result.append(buf)
        return [p for p in result if p.strip()]

    def _busy(self):
        try:
            if Audio.speech_active():
                return True
        except Exception:
            pass
        # 故事是一次性把多段塞进队列的，TTS 合成期间 speech_active 还是 False，
        # 必须同时看两个队列，否则会误判成“读完了”。
        for name in ("message_queue", "voice_tmp_path_queue"):
            queue = getattr(Audio, name, None)
            if queue:
                try:
                    if len(queue) > 0:
                        return True
                except Exception:
                    pass
        if my_global.wait_play_audio_num > 0 or my_global.wait_synthesis_msg_num > 0:
            return True
        if getattr(self.handle, "is_handleing", 0):
            return True
        return False

    def _enqueue(self, paragraph):
        message = build_message(self.config, "idle_time_task", "小夜", paragraph)
        message["content_type"] = "reread"
        self.audio.audio_synthesis(message)

    def _start_story(self, cfg):
        if not self._load_stories(os.path.join(os.getcwd(), cfg["dir"])):
            self._last_story_end = time.monotonic()
            return
        path = self._stories[self._story_index % len(self._stories)]
        self._story_index += 1
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except Exception as e:
            logger.error(f"[STORY] 读取失败 {path}: {e}")
            self._last_story_end = time.monotonic()
            return

        paragraphs = self._split_paragraphs(text, cfg["paragraph_max_chars"])
        if not paragraphs:
            self._last_story_end = time.monotonic()
            return

        self._current_story = os.path.basename(path)
        self._narrating = True
        logger.info(f"[STORY] 开始朗读：{self._current_story}（{len(paragraphs)} 段）")
        for para in paragraphs:
            self._enqueue(para)

    def _loop(self):
        while self._running:
            cfg = self._settings()
            if not cfg["enable"]:
                time.sleep(2.0)
                continue

            now = time.monotonic()
            busy = self._busy()
            if busy:
                self._last_activity = now

            if self._narrating:
                if not busy:
                    self._narrating = False
                    self._current_story = None
                    self._last_story_end = now
                    logger.info("[STORY] 故事读完，进入冷却")
                time.sleep(1.0)
                continue

            idle_for = now - self._last_activity
            cooled = now - self._last_story_end
            if idle_for >= cfg["idle_seconds"] and cooled >= cfg["cooldown_seconds"]:
                self._start_story(cfg)
                self._last_activity = now

            time.sleep(1.0)

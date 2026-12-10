"""把 TTS 的单声道人声处理成「3D 立体轻语」。

处理链：
  高通/低通 -> 轻压缩 -> 立体声化 -> 短反射/房间感 -> Haas 展宽
  -> 按句左右轻偏移 -> 限幅

每句话的方位会轻微变化，配合 Haas 延迟和短反射，戴耳机时会有
“在耳边、在一个小房间里”的感觉。FFmpeg 的 afir 在当前 Windows 构建里
输出异常（几乎静音），所以这里用 aecho 做短反射，稳定且不吃音量。
"""
import itertools
import os
import subprocess

from utils.my_log import logger

_PAN_DEFAULT = ["center", "left", "center", "right", "center", "left"]
_counter = itertools.count()


def _settings(config):
    cfg = (config.get("night") or {}).get("audio") or {}
    return {
        "enable": bool(cfg.get("enable", False)),
        "pan_pattern": cfg.get("pan_pattern") or _PAN_DEFAULT,
        "pan_amount": float(cfg.get("pan_amount", 0.35)),
        "side_gain": float(cfg.get("side_gain", 0.55)),
        "haas_left_ms": float(cfg.get("haas_left_ms", 9)),
        "haas_right_ms": float(cfg.get("haas_right_ms", 13)),
        "echo_delays": cfg.get("echo_delays", [19, 37]),
        "echo_decays": cfg.get("echo_decays", [0.20, 0.12]),
        "echo_in": float(cfg.get("echo_in", 0.82)),
        "echo_out": float(cfg.get("echo_out", 0.72)),
        "highpass_hz": int(cfg.get("highpass_hz", 85)),
        "lowpass_hz": int(cfg.get("lowpass_hz", 11000)),
        "bitrate": str(cfg.get("bitrate", "192k")),
        "gain": float(cfg.get("gain", 1.05)),
    }


def _pan_gains(pan, amount):
    amount = max(0.0, min(0.8, amount))
    if pan == "left":
        return 1.0, 1.0 - amount
    if pan == "right":
        return 1.0 - amount, 1.0
    return 1.0, 1.0


def _next_pan(pattern):
    if not pattern:
        pattern = _PAN_DEFAULT
    return pattern[next(_counter) % len(pattern)]


def process(voice_path, config):
    """就地处理一个 TTS 文件；失败时原样返回。"""
    if not voice_path or not os.path.exists(voice_path):
        return voice_path

    cfg = _settings(config)
    if not cfg["enable"]:
        return voice_path

    pan = _next_pan(cfg["pan_pattern"])
    gl, gr = _pan_gains(pan, cfg["pan_amount"])

    ext = os.path.splitext(voice_path)[1].lower()
    if ext not in (".mp3", ".wav"):
        ext = ".mp3"
    out_path = voice_path + ".night" + ext

    delays = "|".join(str(int(x)) for x in cfg["echo_delays"])
    decays = "|".join(f"{float(x):.2f}" for x in cfg["echo_decays"])

    filter_complex = (
        f"[0:a]highpass=f={cfg['highpass_hz']},lowpass=f={cfg['lowpass_hz']},"
        f"acompressor=threshold=-20dB:ratio=3:attack=8:release=180:makeup=2,"
        f"aformat=channel_layouts=stereo,volume={cfg['gain']},"
        f"aecho={cfg['echo_in']}:{cfg['echo_out']}:{delays}:{decays},"
        f"haas=side_gain={cfg['side_gain']}:left_delay={cfg['haas_left_ms']}:"
        f"right_delay={cfg['haas_right_ms']},"
        f"stereowiden=delay=10:feedback=0.10:crossfeed=0.25:drymix=0.92,"
        f"pan=stereo|c0={gl:.3f}*c0|c1={gr:.3f}*c1,"
        f"alimiter=limit=0.95[out]"
    )

    if ext == ".mp3":
        codec = ["-c:a", "libmp3lame", "-b:a", cfg["bitrate"]]
    else:
        codec = ["-c:a", "pcm_s16le"]

    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", voice_path,
        "-filter_complex", filter_complex,
        "-map", "[out]", "-ar", "44100", "-ac", "2",
        *codec,
        out_path,
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, timeout=40)
        if result.returncode != 0:
            logger.error(f"[NIGHT-AUDIO] ffmpeg 失败：{result.stderr.decode('utf-8', 'replace')[:300]}")
            return voice_path
        os.replace(out_path, voice_path)
        logger.debug(f"[NIGHT-AUDIO] 3D 处理完成：{os.path.basename(voice_path)} pan={pan}")
        return voice_path
    except Exception as e:
        logger.error(f"[NIGHT-AUDIO] 处理异常：{e}")
        try:
            if os.path.exists(out_path):
                os.remove(out_path)
        except Exception:
            pass
        return voice_path


def reset_pan():
    """每场直播开始时重置左右轮换。"""
    global _counter
    _counter = itertools.count()

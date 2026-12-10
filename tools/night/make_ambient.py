"""生成深夜电台用的本地环境声循环（无需版权素材）。

用法：
    .venv\\Scripts\\python tools\\night\\make_ambient.py

会在项目根目录的 ambient/ 下生成 rain.mp3 / fireplace.mp3 / night.mp3 /
soft-noise.mp3，每个约 2 分钟，可无缝循环。依赖 numpy + ffmpeg。
"""
import os
import subprocess
import wave

import numpy as np

SR = 44100
DUR = 120.0
XFADE = 2.0
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "ambient")


def fft_filter(x, low=None, high=None):
    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1.0 / SR)
    if low:
        spec[freqs < low] *= 0.0
    if high:
        spec[freqs > high] *= 0.0
    return np.fft.irfft(spec, len(x))


def pink(n, rng):
    white = rng.standard_normal(n)
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    freqs[0] = 1.0
    spec /= np.sqrt(freqs)
    spec[0] = 0
    x = np.fft.irfft(spec, n)
    return x / (np.max(np.abs(x)) + 1e-9)


def loopify(x, n, fade):
    y = x[:n].copy()
    t = np.linspace(0.0, 1.0, fade, endpoint=False)
    y[:fade] = x[:fade] * (1 - t) + x[n:n + fade] * t
    return y


def normalize(x, peak=0.45):
    m = np.max(np.abs(x))
    return x * (peak / m) if m > 0 else x


def add_bursts(base, rng, count, burst_ms, decay_ms, amp=0.3, filt=6000):
    burst = rng.standard_normal(int(SR * burst_ms / 1000))
    burst *= np.exp(-np.arange(len(burst)) / (SR * decay_ms / 1000))
    burst = fft_filter(burst, high=filt)
    for idx in rng.integers(0, len(base) - len(burst), count):
        base[idx:idx + len(burst)] += burst * rng.uniform(0.2, 1.0) * amp
    return base


def make_rain(seed):
    rng = np.random.default_rng(seed)
    n = int(DUR * SR)
    f = int(XFADE * SR)
    total = n + f

    base = pink(total, rng) * 0.7
    base = fft_filter(base, low=180, high=9000)
    hiss = fft_filter(rng.standard_normal(total), low=1800, high=14000) * 0.16
    drops = add_bursts(np.zeros(total), rng, 2600, 18, 5, amp=0.22, filt=9000)
    slow = 0.85 + 0.15 * np.sin(2 * np.pi * 0.07 * np.arange(total) / SR)
    x = (base + hiss + drops) * slow
    return normalize(loopify(x, n, f))


def make_fireplace(seed):
    rng = np.random.default_rng(seed)
    n = int(DUR * SR)
    f = int(XFADE * SR)
    total = n + f

    brown = np.cumsum(rng.standard_normal(total))
    brown -= np.linspace(brown[0], brown[-1], total)
    brown = fft_filter(brown, low=40, high=700) * 0.5
    hiss = fft_filter(rng.standard_normal(total), low=900, high=5000) * 0.05
    crackle = add_bursts(np.zeros(total), rng, 900, 12, 3, amp=0.5, filt=5000)
    flicker = 0.75 + 0.25 * np.sin(2 * np.pi * 0.33 * np.arange(total) / SR)
    x = (brown + hiss + crackle) * flicker
    return normalize(loopify(x, n, f))


def make_night(seed):
    rng = np.random.default_rng(seed)
    n = int(DUR * SR)
    f = int(XFADE * SR)
    total = n + f

    wind = pink(total, rng) * 0.55
    wind = fft_filter(wind, low=60, high=900)
    lfo = 0.7 + 0.3 * np.sin(2 * np.pi * 0.045 * np.arange(total) / SR)
    wind *= lfo

    # 远处虫鸣：4.3kHz 的三连短音
    crickets = np.zeros(total)
    chirp_len = int(0.028 * SR)
    gap = int(0.042 * SR)
    t = np.arange(chirp_len) / SR
    chirp = np.sin(2 * np.pi * 4300 * t) * np.hanning(chirp_len)
    for start in rng.integers(0, total - (chirp_len + gap) * 3, 220):
        for k in range(3):
            pos = start + k * (chirp_len + gap)
            crickets[pos:pos + chirp_len] += chirp * rng.uniform(0.3, 1.0)
    crickets *= 0.035

    rumble = fft_filter(rng.standard_normal(total), low=20, high=120) * 0.08
    x = wind + crickets + rumble
    return normalize(loopify(x, n, f), peak=0.4)


def make_soft_noise(seed):
    rng = np.random.default_rng(seed)
    n = int(DUR * SR)
    f = int(XFADE * SR)
    total = n + f

    base = pink(total, rng) * 0.8
    base = fft_filter(base, low=90, high=7000)
    air = fft_filter(rng.standard_normal(total), low=2500, high=12000) * 0.04
    x = base + air
    return normalize(loopify(x, n, f), peak=0.35)


def write_stereo(path, left, right):
    data = np.stack([left, right], axis=1)
    pcm = np.clip(data, -1, 1)
    pcm = (pcm * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def export(name, left, right):
    wav = os.path.join(OUT, name + ".wav")
    mp3 = os.path.join(OUT, name + ".mp3")
    write_stereo(wav, left, right)
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", wav, "-b:a", "192k", mp3],
        check=True,
    )
    os.remove(wav)
    print("wrote", mp3, os.path.getsize(mp3) // 1024, "KB")


def main():
    os.makedirs(OUT, exist_ok=True)
    jobs = {
        "rain": make_rain,
        "fireplace": make_fireplace,
        "night": make_night,
        "soft-noise": make_soft_noise,
    }
    for name, fn in jobs.items():
        left = fn(101)
        right = fn(202)
        # 保留一点相关性，听起来像同一个空间
        l = 0.82 * left + 0.18 * right
        r = 0.82 * right + 0.18 * left
        export(name, normalize(l), normalize(r))


if __name__ == "__main__":
    main()

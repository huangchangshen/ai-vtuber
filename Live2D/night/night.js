(() => {
  const stage = document.getElementById('stage');
  const barsBox = document.getElementById('bars');
  const caption = document.getElementById('caption');
  const trackEl = document.getElementById('track');
  const timeEl = document.getElementById('time');
  const dateEl = document.getElementById('date');

  // ---------- 环形声波 ----------
  const BAR_COUNT = 56;
  const barEls = [];
  for (let i = 0; i < BAR_COUNT; i += 1) {
    const bar = document.createElement('i');
    bar.style.transform = `rotate(${(i * 360) / BAR_COUNT}deg) translateY(-152px)`;
    barsBox.appendChild(bar);
    barEls.push(bar);
  }

  // ---------- 雨 ----------
  const canvas = document.getElementById('rain');
  const ctx = canvas.getContext('2d');
  let W = 0, H = 0, dpr = 1;
  let drops = [];

  function resizeRain() {
    const rect = canvas.getBoundingClientRect();
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = Math.max(1, rect.width);
    H = Math.max(1, rect.height);
    canvas.width = Math.floor(W * dpr);
    canvas.height = Math.floor(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    drops = Array.from({ length: 170 }, () => ({
      x: Math.random() * W,
      y: Math.random() * H,
      len: 18 + Math.random() * 54,
      speed: 260 + Math.random() * 520,
      alpha: 0.05 + Math.random() * 0.24,
      width: Math.random() < 0.25 ? 1.6 : 1,
    }));
  }

  let lastRain = performance.now();
  function drawRain(now) {
    const dt = Math.min((now - lastRain) / 1000, 0.05);
    lastRain = now;
    ctx.clearRect(0, 0, W, H);
    for (const d of drops) {
      d.y += d.speed * dt;
      if (d.y > H + d.len) {
        d.y = -d.len - Math.random() * 40;
        d.x = Math.random() * W;
      }
      ctx.beginPath();
      ctx.strokeStyle = `rgba(176, 206, 255, ${d.alpha})`;
      ctx.lineWidth = d.width;
      ctx.moveTo(d.x, d.y);
      ctx.lineTo(d.x - 2, d.y + d.len);
      ctx.stroke();
    }
    requestAnimationFrame(drawRain);
  }

  // ---------- 声音驱动 ----------
  let voice = 0.12;
  let target = 0.12;
  let mouthSeen = false;

  async function pollMouth() {
    try {
      const res = await fetch('/out/songroom/mouth.json', { cache: 'no-store', signal: AbortSignal.timeout(800) });
      if (res.ok) {
        const data = await res.json();
        const peak = Number(data.peak || 0);
        if (Number.isFinite(peak)) {
          target = Math.max(0, Math.min(1, peak * 2.2));
          mouthSeen = true;
        }
      }
    } catch {
      /* 口型服务没起来时，用缓慢呼吸兜底 */
    }
    setTimeout(pollMouth, 220);
  }

  function animateOrb(now) {
    if (!mouthSeen) {
      target = 0.1 + 0.045 * Math.sin(now / 1400);
    }
    voice += (target - voice) * 0.18;
    if (voice < 0.02) voice = 0.02;

    document.documentElement.style.setProperty('--voice', voice.toFixed(3));
    for (let i = 0; i < barEls.length; i += 1) {
      const wave = 0.5 + 0.5 * Math.sin(now / 520 + i * 0.55);
      const h = 6 + voice * (38 + wave * 26) + wave * 2;
      barEls[i].style.height = `${h.toFixed(1)}px`;
      barEls[i].style.opacity = `${(0.28 + voice * 0.5).toFixed(2)}`;
      barEls[i].style.marginTop = `${(-h / 2).toFixed(1)}px`;
    }
    requestAnimationFrame(animateOrb);
  }

  // ---------- 环境声名称 ----------
  const labels = {
    rain: '雨声',
    fireplace: '壁炉',
    night: '夜风与虫鸣',
    'soft-noise': '白噪音',
  };
  const fallbackTracks = ['雨声', '壁炉', '夜风与虫鸣', '白噪音'];
  let fallbackIndex = 0;
  let ambientSeen = false;

  async function pollAmbient() {
    try {
      const res = await fetch('/out/night/ambient.json', { cache: 'no-store', signal: AbortSignal.timeout(800) });
      if (res.ok) {
        const data = await res.json();
        const name = String(data.track || '');
        if (name) {
          ambientSeen = true;
          trackEl.textContent = labels[name] || name;
        }
      }
    } catch {
      /* 读不到就用下面的兜底轮换 */
    }
    setTimeout(pollAmbient, 4000);
  }

  setInterval(() => {
    if (!ambientSeen) {
      fallbackIndex = (fallbackIndex + 1) % fallbackTracks.length;
      trackEl.textContent = fallbackTracks[fallbackIndex];
    }
  }, 26000);

  // ---------- 字幕 ----------
  let lastCaptionId = '';
  let captionTimer = 0;

  async function pollCaptions() {
    try {
      const res = await fetch('http://127.0.0.1:5500/state', { cache: 'no-store', signal: AbortSignal.timeout(800) });
      if (res.ok) {
        const data = await res.json();
        const id = `${data.id}:${data.at}`;
        const age = Date.now() / 1000 - Number(data.at);
        if (data.text && age >= -2 && age < 45 && id !== lastCaptionId) {
          lastCaptionId = id;
          caption.textContent = String(data.text);
          caption.classList.add('show');
          clearTimeout(captionTimer);
          captionTimer = setTimeout(() => caption.classList.remove('show'), 14000);
        }
      }
    } catch {
      /* 字幕服务离线不影响画面 */
    }
    setTimeout(pollCaptions, 320);
  }

  // ---------- 时钟 ----------
  const week = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
  function tickClock() {
    const now = new Date();
    timeEl.textContent = now.toLocaleTimeString('zh-CN', { hour12: false, hour: '2-digit', minute: '2-digit' });
    dateEl.textContent = `${now.getMonth() + 1}月${now.getDate()}日 ${week[now.getDay()]}`;
  }

  // ---------- 自定义背景 ----------
  // 把 1080x1920 的图放到 Live2D/night/bg.jpg（或 bg.png / bg.webp），
  // 页面会自动淡入；没有图就保留内置的雨窗夜景。
  async function loadCustomBackground() {
    const candidates = ['./night/bg.jpg', './night/bg.png', './night/bg.webp'];
    for (const url of candidates) {
      try {
        const res = await fetch(url, { method: 'HEAD', cache: 'no-store' });
        if (res.ok) {
          const layer = document.getElementById('customBg');
          layer.style.backgroundImage = `url("${url}")`;
          stage.classList.add('has-bg');
          return;
        }
      } catch {
        /* 没有这张图就试下一张 */
      }
    }
  }

  // ---------- 启动 ----------
  window.addEventListener('resize', resizeRain);
  resizeRain();
  tickClock();
  setInterval(tickClock, 10000);
  requestAnimationFrame(drawRain);
  requestAnimationFrame(animateOrb);
  loadCustomBackground();
  pollMouth();
  pollAmbient();
  pollCaptions();
})();

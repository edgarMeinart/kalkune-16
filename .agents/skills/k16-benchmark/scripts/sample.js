async (page) => page.evaluate(async () => {
  const res = window.k16?.res;
  if (!res) throw new Error('Wait for ?debug and window.k16 before sampling');
  const previous = res.state();
  let hidden = document.hidden;
  const onVisibilityChange = () => { hidden ||= document.hidden; };
  const nextFrame = () => new Promise(requestAnimationFrame);
  const checkFrame = () => {
    if (hidden) throw new Error('Keep the tab visible throughout the sample');
    if (res.enabled || res.max !== 1 || res.scale !== 1) throw new Error('Render scale changed');
  };
  document.addEventListener('visibilitychange', onVisibilityChange);
  try {
    res.enabled = false;
    res.max = 1;
    await nextFrame();
    let start = await nextFrame();
    checkFrame();
    const resolution = res.state();
    const runs = [];
    for (let run = 0; run < 3; run++) {
      const rawMs = [];
      for (let i = 0; i < 600; i++) {
        const end = await nextFrame();
        checkFrame();
        rawMs.push(end - start);
        start = end;
      }
      const sorted = [...rawMs].sort((a, b) => a - b);
      const percentile = (p) => sorted[Math.ceil(p * sorted.length) - 1];
      runs.push({ rawMs, p50: percentile(0.5), p95: percentile(0.95), p99: percentile(0.99) });
    }
    return { resolution, runs };
  } finally {
    document.removeEventListener('visibilitychange', onVisibilityChange);
    res.max = previous.max;
    res.enabled = previous.enabled;
  }
})

---
name: k16-benchmark
description: Measure Kalkūnes iela 16 startup, frame timing, draw calls and visual changes with Playwright CLI under controlled conditions.
---

# Game benchmarks

## Prepare a repeatable scene

Read AGENTS.md §§5.9, 7–8. Take the machine for yourself first: `tools/agent_queue.py acquire chrome --exclusive --as <name> --why benchmark`; renew the lease during the work and release it after `bench_browser close`. `profile` below is the printed directory. Start `bun run dev` in `web/` and use the address that it prints. From the client root use a dedicated browser session. Keep CLI artifacts outside Git.

```sh
script="$PWD/.agents/skills/k16-benchmark/scripts/sample.js"
evidence=$(mktemp -d)
cd "$evidence"
bench_browser() { mise exec node@24.14.1 -- playwright-cli -s=k16-bench "$@"; }
bench_browser open --profile="$profile" 'http://127.0.0.1:5173/?debug'
bench_browser resize 1600 900
bench_browser run-code 'async page => { await page.waitForFunction(() => !!window.k16, null, { timeout: 120000 }); }'
bench_browser eval '() => { k16.env.setEnv({ hour: 13, rate: 0, weather: 2 }, true); return k16.env.state(); }'
```

Record revision, hardware, driver, actual WebGL renderer, browser mode, viewport, DPR, graphics settings, weather and cache state. Identify software rendering. Use the same setup throughout. For each pose log `k16.place(x, feetY, z, yaw)`, `k16.look(yaw, pitch)`, settled `k16.state()` and `k16.town.state()`. Check tile and console errors. Keep the tab visible and let streaming settle.

## Collect results

```sh
bench_browser --raw run-code --filename "$script" > frames.json
bench_browser --raw eval 'async () => {
  const { res, perf } = k16, saved = res.state();
  try {
    res.enabled = false;
    res.max = 1;
    await new Promise(requestAnimationFrame);
    return await perf(600);
  } finally {
    res.max = saved.max;
    res.enabled = saved.enabled;
  }
}' > draws.json
bench_browser close
```

Inspect both JSON files. The sampler fixes render scale at 100%, checks for hidden frames and scale drift, and restores settings. Report all three runs of 600 intervals, nearest-rank p50, p95 and p99 in ms, plus separate whole-frame draw and triangle medians from `perf`. Frame intervals include display pacing. Record refresh rate, throttling and thermal limits. Use profiling to attribute GPU cost.

Repeat at the street, pond, interior, upper floor and town boundary. Test scopes, driving, first shots and destruction separately. Capture matched views with fixed scale. For deterministic visual comparisons step manually at 1/64 s for multiples of 32 frames. Use real time for performance runs.

Measure navigation to first accepted movement separately on the normal start path. Record time spent at the menu, transferred bytes, cached resources and peak memory with the same tools and timing window. Repeat with fresh and warm profiles. Report shader cache state separately per AGENTS.md. A new profile may reuse driver caches.

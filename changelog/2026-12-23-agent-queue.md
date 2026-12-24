# A queue for the agents on one machine

Date: 2026-12-23. Pull request: [#65](https://github.com/edgarMeinart/kalkune-16/pull/65).

## What changes for the developer

- Several agents work on one Linux machine at the same time. They now take a place for a QA Chrome (`chrome`) or a heavy build (`heavy`) with `tools/agent_queue.py`. The rules are in `AGENTS.md`, section 5.9.
- The number of places follows the machine: the RAM, the VRAM and the cores give the maximum, the free memory decides at each grant.
- `acquire chrome --exclusive` gives the empty machine to a measurement of the frame time (skill `k16-benchmark`).
- Agents can see who holds a place, who waits and why (`status`, `renew`), and can send a message (`tell`).

## How the queue avoids a hang

| Case | Result |
| --- | --- |
| The agent or its command dies | The next agent takes the place back at once and stops the processes that are left. |
| The agent forgets the lease | The lease ends after 10 minutes without `renew`. |
| The command hangs | `run` stops it after `--max`. |
| The agent holds the place and renews for ever | After 45 minutes the renew fails if another agent waits. |
| The first agent in the queue goes away | It holds up nobody after 10 seconds, and loses its place after 3 minutes. |
| The queue does not move | A ticket ends after 60 minutes; the same agent can queue again after 10 minutes. |
| Two agents wait for each other | Not possible: one agent has one lease. |

## Checks

`python3 tools/test_agent_queue.py`: 14 tests, each with real processes: the order, an expired lease, a killed wrapper, a detached child, the end of the queue, 20 agents at once, the size for different machines.

No screenshots: the change is not visible.

## Known limits

- The queue works only between agents that use it. A browser that starts without it (also the one of `street-harness`) counts only through the free memory.
- Linux only. The VRAM is known only for an NVIDIA card.

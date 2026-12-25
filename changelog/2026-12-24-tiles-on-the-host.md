# The tiles come from the host

Date: 2026-12-24. Pull request: https://github.com/edgarMeinart/kalkune-16/pull/80. Asked by the owner: GitHub Pages allows 1 GB for a site, and the new roads and the waters bring 290 tiles.

## What changes

- For the player: the look is the same. The detailed houses, roads and waters come from the game host, where the base tiles already are. If the host does not answer, the simple houses stand there and the page asks again after longer and longer waits; when it answers, the detailed houses come back without a reload.
- A page that was opened before a release keeps its own tiles. Before, it could get a new tile that did not fit its script.
- For the developer: `web/public/detail/*.glb` and `web/public/water/*.glb` are not in git. `tools/tiles.py` indexes, gets, sends and checks them; `web/tiles.json` names them by their content. `AGENTS.md`, section 2x.
- The server program does not change. Its repository has the script of the store (`deploy/remote-files.sh`).

## Numbers

| | Before | After |
|---|---|---|
| The built site | 542 MB | 140 MB |
| Tiles in git | 322 MB in 839 files; 423 MB with the old versions | none new |
| Streamed files on the host | – | 1148 files, 412 MB (650 MB with their `.gz`) |
| First upload | – | 263 MB in 111 s |

## Checks

- `tools/test_tiles.py` 8 tests, `web/test` 66 tests, `tools/test_remote_files.py` of the server repository 8 tests.
- The built page against a test store on the host, over Nīderkūni: 20 tiles with 1357 houses after 15 s.
- The store answers with faults: all 20 tiles stand with the simple houses, 88 requests in one minute for 20 tiles, the detailed houses are back 16 s after the store.
- No tile host at all (it takes the connection and says nothing): the game starts with the far layer, 1 line in the console, all tiles 17 s after the host is back.
- All 1148 files read back and compared by content.

## Pictures

The store away, then back (the same page):

![](img/2026-12-24-tiles-on-the-host/files-down.webp)
![](img/2026-12-24-tiles-on-the-host/files-back.webp)

No tile at all, then all back:

![](img/2026-12-24-tiles-on-the-host/host-away-and-back.webp)

## Limits

- The host is one small machine without a CDN: a player far away loads slower than from GitHub Pages. The address is one line (`host` in `web/tiles.json`), so the files can go to another store.
- The old versions of the tiles stay in the history of the repository: to take them out needs a rewrite of the history.

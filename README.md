# meshtastic-morning-dadjoke

[![CI](https://github.com/rancur/meshtastic-morning-dadjoke/actions/workflows/ci.yml/badge.svg)](https://github.com/rancur/meshtastic-morning-dadjoke/actions/workflows/ci.yml)
[![lint](https://github.com/rancur/meshtastic-morning-dadjoke/actions/workflows/lint.yml/badge.svg)](https://github.com/rancur/meshtastic-morning-dadjoke/actions/workflows/lint.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)

> Daily dad jokes broadcast to your Meshtastic mesh — start your network's morning with a groan.

```
Good morning! Why don't skeletons fight each other? They don't have the guts.
```

```
Good morning! I'm reading a book about anti-gravity. It's impossible to put down.
```

```
Good morning! Did you hear about the cheese factory that exploded? There was nothing left but de-brie.
```

This package fires once a day on a schedule you pick, fetches a dad joke from [icanhazdadjoke.com](https://icanhazdadjoke.com/) (free, no auth), formats it for Meshtastic's payload constraints, and posts it to your mesh via [Yeraze/meshmonitor](https://github.com/Yeraze/meshmonitor). If the API is unreachable it falls through to a YAML pool you control (with a built-in 29-joke fallback so a brand-new install still posts).

Battle-tested on a production home base-station deployment after [The Incident](#why-is-this-so-paranoid-about-double-firing).

---

## Why

A Meshtastic mesh is a community-of-presence radio. Most days the channel is quiet. A scheduled "good morning + dad joke" is a tiny daily ritual that:

- **Tells everyone the mesh is alive** — silent radios drift out of attention. A consistent morning ping reassures the community that the relay infrastructure is still up.
- **Doesn't take up much airtime** — one short message a day, under 220 bytes.
- **Is unambiguously low-stakes** — nobody on the mesh has to acknowledge or act on a dad joke. It's the comms equivalent of saying "good morning" to your coffee shop barista.
- **Builds shared vocabulary** — the mesh has running jokes, recurring puns, and a culture all its own. This adds to it.

---

## What you need

- **Python 3.10+**
- **A reachable MeshMonitor instance** — [Yeraze/meshmonitor](https://github.com/Yeraze/meshmonitor) — with `MM_API_TOKEN` set.
- **A choice of joke source**:
  - `icanhazdadjoke` — free, no auth required, just be a good citizen and identify your User-Agent (already configured).
  - `local_pool` — a YAML file with your own list. Bundle as fallback or as primary.
  - Both, in order — the default. API first, local fallback when offline.

That's it. No NWS, no Tempest, no weather data, no GPS. Just jokes.

---

## Quick install

```bash
git clone https://github.com/rancur/meshtastic-morning-dadjoke.git
cd meshtastic-morning-dadjoke
./scripts/install.sh
```

The interactive installer asks the bare minimum (MeshMonitor URL + token, channel, schedule), runs `morning-dadjoke doctor` to verify the joke source + MeshMonitor + post a one-line test broadcast, and offers to install a systemd timer (default `07:00` local) or print a flock-wrapped cron line.

Full walkthrough in [docs/INSTALL.md](docs/INSTALL.md). All knobs in [docs/CONFIGURATION.md](docs/CONFIGURATION.md). Stuck? [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

---

## What it broadcasts

A real sampling of what the bot actually sent during testing:

```
Good morning! Why don't skeletons fight each other? They don't have the guts.
Good morning! What do you call fake spaghetti? An impasta.
Good morning! I'm reading a book about anti-gravity. It's impossible to put down.
Good morning! Did you hear about the cheese factory that exploded? There was nothing left but de-brie.
Good morning! What's brown and sticky? A stick.
Good morning! Why did the coffee file a police report? It got mugged.
Good morning! I'd tell you a chemistry joke but I know I wouldn't get a reaction.
Good morning! How do you organize a space party? You planet.
Good morning! Why don't programmers like nature? It has too many bugs.
Good morning! I'm on a seafood diet. I see food and I eat it.
```

Each message:

- **Single line, ≤220 bytes UTF-8** (Meshtastic-friendly; configurable). Jokes that exceed the cap are **skipped**, not truncated — punchlines belong intact.
- **Prefix is configurable**. Default is `Good morning!`. Set to `""` for bare jokes.
- **No emoji unless your source produces them** — we don't add anything to the joke text itself.

---

## CLI

```
morning-dadjoke post-dadjoke            # one-shot — fetch + format + post (under flock)
morning-dadjoke post-dadjoke --dry-run  # fetch + format + print, do NOT post
morning-dadjoke post-dadjoke --no-lock  # skip the flock (rarely useful)
morning-dadjoke test-format             # fetch + format ONE joke, print, no post, no lock
morning-dadjoke doctor                  # verify sources + MeshMonitor + post a TEST broadcast
morning-dadjoke install-systemd         # install + enable systemd timer
```

---

## Joke sources

### `icanhazdadjoke` (default)

[icanhazdadjoke.com](https://icanhazdadjoke.com/api) is a free, no-auth dad-joke API. Three things to know:

1. We request `Accept: text/plain` — the response IS the joke text, no JSON parsing.
2. We send a meaningful `User-Agent` identifying this package. The maintainer **explicitly asks** that consumers do this, and we should all be good citizens of free APIs.
3. If the API is down or returns nothing, we fall through to the next source in your `joke.sources` list.

### `local_pool`

A YAML file you control:

```yaml
jokes:
  - "Why don't skeletons fight each other? They don't have the guts."
  - "What do you call fake spaghetti? An impasta."
  - "I'm reading a book about anti-gravity. It's impossible to put down."
```

Point `joke.local_pool_path` at it (`LOCAL_JOKE_POOL_PATH=` env). The source picks one at random per fire. If the file is missing, malformed, or the path is empty, this source falls back to a **built-in 29-joke list** so a fresh install still posts.

You can put `local_pool` *before* `icanhazdadjoke` in your `joke.sources` list to publish from your curated pool by default, only reaching for the API as a backup. Useful for fully-offline deployments or if you want a tighter, theme-specific joke set.

---

## Schedule + the flock guard

The default systemd timer fires `07:00` local, daily. Override at install time with `--on-calendar="*-*-* HH:MM:SS"` (or any systemd [OnCalendar](https://www.freedesktop.org/software/systemd/man/systemd.time.html) expression).

For cron deployments, the suggested line is just:

```cron
0 7 * * * /path/to/.venv/bin/morning-dadjoke post-dadjoke >> /var/log/morning-dadjoke.log 2>&1
```

The flock is built into the CLI. You don't need to wrap the cron line in `flock(1)` — though doing so is fine and gives you defense-in-depth.

### Why is this so paranoid about double-firing?

**The Incident (May 2026):** the script this package was extracted from ran on a single host (a Raspberry Pi base-station) on a single cron line. One morning, the operator noticed **two** good-morning broadcasts arriving on the channel ~2 seconds apart, both with the same `fromNodeId`, but with **different joke text**. Same minute, same originating node, different jokes — that's not a retry, that's not a cron quirk, that's two independent fetches.

After a full investigation:

- The local crontab had exactly **one** matching entry.
- The retry helper returned cleanly on first 2xx — no retry storm path could produce a second joke.
- The local script log showed exactly **one** "fetched joke" line per day.
- The MeshMonitor outbound log showed exactly **one** "sent message" line per day.
- The MeshMonitor message table had **two rows** for the morning: one outbound (what we sent) AND one inbound, claiming `fromNodeId=<our_own_node>`, with **different** joke text and the populated `rxSnr/rxRssi/hopLimit` fields of a received OTA packet.

**Root cause: a mesh-level duplicate, not a host-level duplicate.** Another node somewhere on the regional mesh — most plausibly a public MQTT-to-LoRa bridge with our radio's `lora.config_ok_to_mqtt=true` enabled — was fetching its OWN dad joke and rebroadcasting it onto our LoRa region with `fromNodeId` spoofed to our node. Our radio heard the OTA replay and stored it as a normal received packet.

**The flock guard in this package CAN'T fix that.** That requires turning off MQTT uplink at the radio config layer, or setting `lora.ignore_mqtt=true`.

**But the flock guard DOES fix:**

- Accidental double crontab entries.
- A systemd timer + a cron line both wired up to the same script.
- Two checkouts of this repo on the same host both pointing at the same MeshMonitor.
- A long-running post hitting the retry cap right as the NEXT scheduled fire arrives.

The OS-level flock (we use `fcntl.LOCK_EX | fcntl.LOCK_NB`) guarantees that **only one `morning-dadjoke post-dadjoke` invocation per host can be posting at a time**. The second invocation exits 0 with a "skipping" log line — so cron sees a clean run and doesn't email you about it.

It's defense in depth. It's exactly the right amount of paranoia. Don't disable it.

If you ARE seeing mesh-level duplicates after deploying this: see [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md#the-bot-posted-twice-in-one-morning).

---

## Backends

MeshMonitor itself can be backed by **Postgres** (typical for fixed home / production installs) or **SQLite** (typical for mobile / RV / single-Pi installs). This package speaks only the MeshMonitor HTTP API — `POST /api/v1/messages` returns the same envelope shape regardless of backend, so we don't need to know or care which one you've picked.

If you're not yet running MeshMonitor: SQLite is fine for a single-Pi deployment, Postgres is fine for everything else. Both work.

---

## Architecture

```
+-----------------+   GET (Accept: text/plain)   +-----------------+
| icanhazdadjoke  | <--------------------------- | morning-dadjoke |
| (free, no auth) |                              |   (this pkg)    |
+-----------------+                              |                 |
                                                 |  flock(2) guard |
+-----------------+   YAML load                  |                 |
|  local pool /   | <--------------------------- |                 |
|  builtin (29)   |                              |                 |
+-----------------+                              +--------+--------+
                                                          | POST /api/v1/messages
                                                          v
                                                 +-----------------+
                                                 |   MeshMonitor   |
                                                 |   (Yeraze)      | --> Meshtastic mesh
                                                 +-----------------+
```

Single oneshot per fire. Flock-guarded. Source cascade. Retry envelope on the MeshMonitor POST. No background processes, no state files.

---

## Roadmap

PRs welcome. Known wants:

- [ ] Pluggable content filters (PG-13 only, no politics, no copyrighted-character jokes — opinionated lists).
- [ ] Multi-channel routing (different joke flavor per Meshtastic channel).
- [ ] More joke sources: [official-joke-api](https://github.com/15Dkatz/official_joke_api), local LLM-generated pools, custom RSS-style providers.
- [ ] "Joke of the week" pin via MeshMonitor's pinning feature (when implemented).
- [ ] Dockerfile + GitHub-published image.
- [ ] A `--quiet-week` mode that gracefully suppresses for vacation windows without touching cron / systemd.

---

## Credits

- [icanhazdadjoke.com](https://icanhazdadjoke.com/) — the API that makes this trivial. Be a good citizen, identify your User-Agent.
- [Yeraze/meshmonitor](https://github.com/Yeraze/meshmonitor) — the MeshMonitor HTTP API this depends on.
- [Meshtastic](https://meshtastic.org/) — the off-grid mesh that makes any of this useful.
- The sibling [tempest-meshtastic-weather](https://github.com/rancur/tempest-meshtastic-weather) package for the shared MeshMonitor-client conventions, retry envelope, and installer pattern.

---

## License

[MIT](LICENSE)

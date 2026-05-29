# Configuration reference

Every key in `config.yaml` documented here. Environment variables override YAML — rotate tokens without touching a file.

## `meshmonitor:` — where messages go

| Key | Env override | Default | Notes |
|---|---|---|---|
| `url` | `MESHMONITOR_URL` | `http://localhost:8080` | MeshMonitor HTTP API base. |
| `api_token` | `MESHMONITOR_API_TOKEN` | — | Required. Must match MeshMonitor's `MM_API_TOKEN` env. |
| `channel_index` | `MESHMONITOR_CHANNEL_INDEX` | `0` | `0` = primary channel. |
| `retry_max_attempts` | — | `3` | Per-message retry envelope. |
| `retry_sleep_seconds` | — | `30` | Sleep between attempts. The mesh hop layer is bursty — 30s lets the radio recover. |
| `retry_timeout_seconds` | — | `15` | Per-request HTTP timeout. |

## `joke:` — where the joke comes from

| Key | Env override | Default | Notes |
|---|---|---|---|
| `sources` | `JOKE_SOURCES` (CSV) | `[icanhazdadjoke, local_pool]` | First source to return a usable joke wins. |
| `icanhazdadjoke_url` | `ICANHAZDADJOKE_URL` | `https://icanhazdadjoke.com/` | Endpoint hit with `Accept: text/plain`. |
| `icanhazdadjoke_user_agent` | `ICANHAZDADJOKE_USER_AGENT` | `meshtastic-morning-dadjoke (...github.com/rancur/...)` | The icanhazdadjoke API maintainer **explicitly asks** consumers to identify themselves with a meaningful User-Agent. Be a good API citizen. |
| `icanhazdadjoke_timeout_seconds` | — | `10` | Per-request HTTP timeout. |
| `local_pool_path` | `LOCAL_JOKE_POOL_PATH` | `""` | Path to a YAML file: `{ jokes: [ "...", "..." ] }`. If unset/missing, the `local_pool` source falls back to a bundled 29-joke list so the bot still posts when offline. |

### Source ordering

Sources run in declared order; first one to return a joke that **fits the byte budget** wins. So if you put `local_pool` first, you broadcast from your curated list and only fall through to the API when your YAML is empty (or you remove `local_pool` entirely).

If a joke is too long it's **skipped, not truncated** — the next source gets a chance instead. Punchlines belong intact.

### Local pool YAML format

```yaml
jokes:
  - "Why don't skeletons fight each other? They don't have the guts."
  - "What do you call fake spaghetti? An impasta."
  - "I'm reading a book about anti-gravity. It's impossible to put down."
```

## `message:` — how the broadcast is built

| Key | Env override | Default | Notes |
|---|---|---|---|
| `prefix` | `MESSAGE_PREFIX` | `Good morning!` | Prepended to the joke. Set to `""` for bare joke (no prefix). |
| `max_bytes` | `MESSAGE_MAX_BYTES` | `220` | Hard cap on UTF-8 byte length of the full message. Defaults to a safe Meshtastic payload size. Jokes that overflow are skipped — see source-ordering above. |

## `lockfile:` — double-fire guard

| Key | Env override | Default | Notes |
|---|---|---|---|
| `path` | `LOCKFILE_PATH` | `/var/lock/morning-dadjoke.lock` | The CLI takes an exclusive flock(2) on this path before posting. If a second invocation arrives while the first holds the lock, the second exits **0** with a "skipping" log line — cron treats it as a clean missed run, not an error. See README -> "Why is this so paranoid about double-firing?". |

## `logging:`

| Key | Env override | Default | Notes |
|---|---|---|---|
| `level` | `MORNING_DADJOKE_LOG_LEVEL` | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR`. |

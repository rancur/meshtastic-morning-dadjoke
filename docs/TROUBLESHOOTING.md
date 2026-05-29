# Troubleshooting

## "no joke source produced a usable joke"

Two cases:

1. Every source returned `None`. Run `morning-dadjoke doctor` — each source's status is reported individually.
2. Every joke was too long for the byte budget. Either bump `message.max_bytes` (default `220`) or shorten your local pool.

## MeshMonitor returns 401

Your token doesn't match. MeshMonitor reads `MM_API_TOKEN` at startup; `morning-dadjoke` sends `MESHMONITOR_API_TOKEN` as a Bearer token. These two must be the **same string**. Restart MeshMonitor after changing its env.

## MeshMonitor returns `{"success": false}`

This means MeshMonitor accepted the HTTP request but the underlying Meshtastic node refused. Common causes:

- The node is not connected to MeshMonitor right now (LoRa USB unplugged / TCP node unreachable).
- The channel index you specified doesn't exist on this node. Check the node's channel set.
- MeshMonitor itself is in a degraded state — check its logs.

The CLI retries 3 times by default (`retry_max_attempts`). Tweak via config if your node tends to flap.

## The bot posted twice in one morning

This is the headline incident this package is paranoid about — see the README section "Why is this so paranoid about double-firing?". Three things to verify:

1. **Cron table on this host has exactly ONE entry**: `crontab -l | grep morning-dadjoke`. If two entries — collapse them.
2. **No other host on the mesh is running the same broadcaster**. The flock ONLY protects against duplicate invocations on the same host. If `host-A` and `host-B` both run `morning-dadjoke` and both reach the same mesh, they will both post.
3. **No public MQTT-to-LoRa bridge is replaying your traffic**. If your radio has `mqtt.address` pointed at a public MQTT and `lora.config_ok_to_mqtt=true`, another node somewhere on `msh/US/REGION/...` may be fetching its own joke and broadcasting it with **your `fromNodeId`**. Your node hears the OTA replay and stores it as a received packet — looks like a duplicate, isn't one of *your* cron's.

This is the actual root cause behind the original "double dad joke" incident this package was built around. The flock guard is **defense-in-depth**, not the fix for cause #3. Cause #3 requires turning off the MQTT uplink or setting `lora.ignore_mqtt=true` on the radio.

## "skipping: another morning-dadjoke instance holds /var/lock/morning-dadjoke.lock"

This is **healthy** — the flock guard caught what would have been a duplicate. If you see it for unexpected runs, something is double-scheduling you (two cron lines, cron + systemd both active, etc.).

The CLI exits **0** in this case so cron's MAILTO doesn't spam you with false alerts.

## `icanhazdadjoke` returns 200 but the body is HTML

You probably set the wrong `ICANHAZDADJOKE_URL`, or you're behind a captive portal that's intercepting. Hit the URL with `curl -H 'Accept: text/plain' https://icanhazdadjoke.com/` and verify you get plaintext joke text.

## I want offline-only operation

Set `joke.sources: [local_pool]` and (optionally) provide `local_pool_path: /path/to/jokes.yaml`. The bot will never call the API.

## I want to disable for a single morning

Easiest: `touch /var/lock/morning-dadjoke.lock && chmod 000 /var/lock/morning-dadjoke.lock` won't work (we open with O_CREAT | O_WRONLY). Instead, manually hold the lock during the schedule window:

```bash
flock -n /var/lock/morning-dadjoke.lock sleep 60   # blocks the 07:00 fire
```

Or just disable the timer: `sudo systemctl stop morning-dadjoke.timer`.

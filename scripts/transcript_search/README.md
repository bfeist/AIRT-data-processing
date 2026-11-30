# Apollo 15 transcript search

From the repository root, start the local service and open [Transcript search](http://127.0.0.1:8770/).

```powershell
uv run python scripts/transcript_search/server.py
```

The default bind address is `0.0.0.0` on port `8770`. From another device, open `http://<server-LAN-IP>:8770/` using the server computer’s IPv4 address. Use `--host` to bind a specific interface.

Search for words anywhere in a segment or surround a phrase with double quotes. The tape and mapped-channel filters also work with an empty search. Play opens the segment of the delivered `normalized.wav` at the displayed file offset. **Play context** includes up to 15 seconds before and after the segment from that recording.

Open the archive using a hostname or IP address your recipients can reach, then choose **Copy link** on a result. The link opens that clip with its transcript, timestamps, and both playback options. Recipients can use it while the server is running. If the browser blocks clipboard access, copy the selected URL in the row.

Results run from earliest to latest GET, followed by unplaced clips. Each bar on the GET timeline counts matches starting within a six-hour interval. Select a bar or **Unplaced** to narrow the results, and **All times** to see the full search again. Use the numbered buttons or enter a page number to jump directly.

Each result identifies the tape, delivered folder, and stage-10 track and channel name from `tape_channel_key.tsv`. File position and GET come from the segment row in `timed_transcript.tsv`. UTC is GET added to 1971-07-26 13:34:00 UTC. Where the transcript has no GET placement, both mission clocks show **Unplaced**.

The server defaults to `F:/Apollo_15_30-Track/final`. On startup it builds or reuses a SQLite full-text index under `.local/transcript_search/`. Restart after publishing updated transcripts or a new channel key. Use `--final-root`, `--db`, or `--port` to override the defaults.

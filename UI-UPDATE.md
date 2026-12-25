# Desktop interface

The desktop app is the PySide6 interface in `desktop.py` (start it with `python app.py`). The older Tkinter screen is kept in `legacy_tk.py`.

- Home: status cards, three guided setup steps, and a “Start everything” button when websites are offline.
- Websites: create a missing DNS record with one button; add, open, remove and copy the DNS target. The add form keeps your input after an error.
- DNS status: each hostname is checked with a DNS lookup and one HTTPS request. It shows what visitors get, but cannot prove the record points at this tunnel.
- DNS setup guide: steps for domains bought from any provider.
- Services: only the actions that apply to the current state are enabled.
- Logs: refresh every few seconds while the page is open.

## Behaviour to know
- Adding or removing a domain edits only ZeroPort's own entries in `Caddyfile` and `config.yml`. The previous version of each file is saved next to it as `.bak`.
- Caddy and cloudflared are downloaded from their GitHub releases and checked against the published SHA-256 before installing.

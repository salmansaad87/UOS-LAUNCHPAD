# UOS Launchpad

A private, self-hosted deployment dashboard and local integration plugin for the BRIDGE86 connectivity pilot. Launchpad starts, stops, and restarts one bundled, SHA-256-pinned Python service, checks health and shows its recent startup logs. No Render account, payment card, third-party packages, or cloud service is required to run it locally.

## Start

Requires Python 3.10 or newer. On Windows, double-click `Start-Windows.cmd`; on Linux or macOS run `python3 launchpad.py --open`. Open **http://127.0.0.1:8630** on the host computer, then click **Deploy**. The app generates a fresh BRIDGE86 device code at first start and keeps it outside the repository. The service runs at **http://127.0.0.1:8631** on that same computer. Closing Launchpad normally stops the service. If a hard shutdown leaves an orphan process or stale control-token file, first verify neither dashboard nor worker is running before removing the stale token file.

## Plugin

Run `python plugin.py status`, `start`, `stop`, `restart`, or `logs` from the same user account. Both the dashboard and plugin operate the same service. Each command prints one JSON result and returns a nonzero exit code when the request fails. `python plugin.py connection` additionally shows the device code; do not paste it into logs or version control. Pass `--state PATH` or `--port NUMBER` to both programs if using a nondefault state directory or dashboard port. This is a local CLI integration, not a published ChatGPT or browser-extension plugin.

## Boundaries

The admin dashboard and worker bind to loopback only. Android on a different device cannot use a localhost URL from this host. For phone access, separately configure a trusted private network or authenticated TLS reverse proxy for **only the bridge port**; never publish the dashboard or forward its control port. No remote tunnel, DNS record, external host, or real-device Android connection is configured by this repository. The bundled pilot expects Bearer authentication and accepts only TEST. It provides neither live model calls nor real user-data storage. Launchpad does not clone arbitrary repositories, execute arbitrary build commands, or provide multi-user isolation. Install and run it under an ordinary user account.

## Verify

`python -m unittest discover -s tests -v`. The bundled bridge provenance is in `plugins/bridge86/SOURCE.txt`.

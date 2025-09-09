<h1 align="center">Unofficial Discord Updater</h1>
<p align="center">A friendly discord updater that installs or updates <strong>Discord</strong> and <strong>Vencord</strong> on <strong>Ubuntu</strong> systems. With clear, colorful progress.
</p>
<p align="center">
  <img src="./screenshot.jpg" alt="Screenshot of Discord Updater in action" width="80%" />
  </p>

---

## Features

-   Installs/updates Discord from the official .deb
-   Installs Vencord via the official CLI installer
-   Progress bars for downloads
-   Quiet subprocess output; shows captured logs only on error
-   Cleans up temporary files on success, failure, or Ctrl‑C

## Quick Start

You can run it directly (falls back to a simple title if `pyfiglet` isn’t installed), or use `uv` to include the banner font library.

-   Direct run (no dependencies):

    -   `./discord_updater.py` or `python3 ./discord_updater.py`

-   With banner fonts using uv (recommended):

    -   `uv run --with pyfiglet ./discord_updater.py`

-   Or set up a local venv once:
    -   `uv venv && uv pip install pyfiglet`
    -   `uv run ./discord_updater.py`

You’ll be prompted once for sudo. The script will then:

1. Download the latest Discord `.deb` with a progress bar
2. Install with `dpkg -i` and fix deps via `apt-get -f install -y`
3. Download the latest Vencord CLI and run it with `--install --location=/usr/share/discord`
4. Perform a few sanity checks and offer to launch Discord

## Requirements

-   Debian/Ubuntu (uses `dpkg` and `apt-get`)
-   `sudo` access (cached during the run)
-   Network connectivity to:
    -   `https://discord.com/api/download/stable?platform=linux&format=deb`
    -   `https://github.com/Vendicated/VencordInstaller/releases/latest/...`
-   Optional: `uv` for convenient dependency handling and running

## Usage

-   Run: `uv run --with pyfiglet ./discord_updater.py`
-   If you prefer minimal output: run without installing `pyfiglet` and the banner will gracefully fall back to a simple title.
-   The script preserves `XDG_CONFIG_HOME` when invoking the Vencord installer.

## Troubleshooting

-   dpkg dependency errors

    -   The script automatically runs `sudo apt-get -f install -y` after `dpkg -i`.
    -   If issues persist, rerun the updater; apt may have completed additional steps.

-   Discord not found on PATH

    -   Try launching from your app menu, or run `/usr/bin/discord` directly.

-   Vencord verification
    -   The updater attempts a best‑effort check for files under `/usr/share/discord/resources`.
    -   Installer internals can change; absence here isn’t always a failure.

## Contributing

-   Open issues and PRs at: https://github.com/bluescorpian/discord-updater
-   Ideas welcome: flags (quiet/no‑launch), more checks, additional distributions, etc.

## Acknowledgments

-   Discord is a trademark of Discord Inc.
-   Vencord: https://github.com/Vendicated/Vencord

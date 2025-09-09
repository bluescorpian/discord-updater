#!/usr/bin/env python3
import atexit
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager


# ===============================
# Styling: Colors and Symbols
# ===============================
class Style:
    CYAN = "\033[36m"
    GREEN = "\033[32m"
    RED = "\033[31m"
    YELLOW = "\033[33m"
    PURPLE = "\033[95m"  # Bright magenta/blueish-purple
    RESET = "\033[0m"


class Icons:
    OK = "✓"
    FAIL = "✗"
    DOTS = "…"
    ARROW = "→"
    BULLET = "•"


def colorize(text: str, color: str) -> str:
    return f"{color}{text}{Style.RESET}"


def log_action(msg: str):
    print(f"{colorize(Icons.ARROW, Style.CYAN)} {colorize(msg, Style.CYAN)}")


def log_info(msg: str):
    print(f"{colorize(Icons.DOTS, Style.YELLOW)} {colorize(msg, Style.YELLOW)}")


def log_bullet(msg: str):
    print(f"{Icons.BULLET} {msg}")


def log_ok(msg: str):
    print(f"{colorize(Icons.OK, Style.GREEN)} {colorize(msg, Style.GREEN)}")


def log_fail(msg: str):
    print(f"{colorize(Icons.FAIL, Style.RED)} {colorize(msg, Style.RED)}")


def print_banner():
    try:
        import pyfiglet  # type: ignore
        banner = pyfiglet.figlet_format("Discord Updater", font="slant")
        print(colorize(banner, Style.PURPLE))
    except ImportError:
        log_info("pyfiglet not found - using simple banner")
        print(colorize("=== Discord Updater ===\n", Style.PURPLE))
    except Exception as e:
        log_fail(f"Error creating banner: {e}")
        print(colorize("=== Discord Updater ===\n", Style.PURPLE))


# ===============================
# Utilities
# ===============================
TEMP_PATHS = []
SUDO_STOP = threading.Event()
SUDO_THREAD: threading.Thread | None = None


def register_temp(path: str):
    if path and path not in TEMP_PATHS:
        TEMP_PATHS.append(path)


def cleanup_temp_files():
    for p in TEMP_PATHS:
        try:
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)
            elif os.path.exists(p):
                os.remove(p)
        except Exception:
            pass


def on_exit():
    # Stop sudo keepalive
    SUDO_STOP.set()
    if SUDO_THREAD and SUDO_THREAD.is_alive():
        SUDO_THREAD.join(timeout=1.0)
    # Cleanup temps
    cleanup_temp_files()


atexit.register(on_exit)


def handle_signal(signum, frame):
    log_fail(f"Received signal {signum}. Cleaning up and exiting…")
    # atexit handlers will run
    sys.exit(130)


signal.signal(signal.SIGINT, handle_signal)
signal.signal(signal.SIGTERM, handle_signal)


def human_size(n: float) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    i = 0
    while n >= 1024 and i < len(units) - 1:
        n /= 1024.0
        i += 1
    return f"{n:.1f} {units[i]}"


def progress_line(prefix: str, done: int, total: int | None, width: int = 36):
    if total and total > 0:
        frac = min(1.0, done / total)
        fill = int(frac * width)
        bar = "#" * fill + "-" * (width - fill)
        pct = int(frac * 100)
        return f"{prefix} [{bar}] {pct}% ({human_size(done)} / {human_size(total)})"
    else:
        # Unknown total size
        bar = "#" * (min(done // (64 * 1024), width))  # rough indicator
        return f"{prefix} [{bar:<{width}}] {human_size(done)}"


def download_with_progress(url: str, dest_path: str, label: str):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Safari/537.36",
    })
    log_action(f"Downloading {label}")
    try:
        with urllib.request.urlopen(req) as resp:
            # Check for Discord version in redirect location
            version_info = ""
            if "discord.com" in url:
                location = resp.url or resp.getheader("Location")
                if location:
                    match = re.search(r'discord-(\d+\.\d+\.\d+)\.deb', location)
                    if match:
                        version_info = f" (v{match.group(1)})"
            
            total = resp.getheader("Content-Length")
            total = int(total) if total is not None else None
            received = 0
            chunk = 64 * 1024
            with open(dest_path, "wb") as f:
                while True:
                    data = resp.read(chunk)
                    if not data:
                        break
                    f.write(data)
                    received += len(data)
                    line = progress_line(f"{Icons.DOTS} {label}{version_info}", received, total)
                    # Print in-place updating line
                    print(f"\r{colorize(line, Style.YELLOW)}", end="", flush=True)
        print()  # newline after progress
        log_ok(f"Downloaded {label}{version_info}")
    except urllib.error.URLError as e:
        print()
        log_fail(f"Failed to download {label}: {e}")
        raise


def print_captured_block(kind: str, content: str):
    head = f"--- Captured {kind} ---"
    tail = f"--- End {kind} ---"
    print(colorize(head, Style.YELLOW))
    if content.strip():
        print(content.rstrip())
    print(colorize(tail, Style.YELLOW))


def run_cmd(cmd: list[str], *, sudo: bool = False, env: dict[str, str] | None = None, cwd: str | None = None, check: bool = True, capture_output: bool = True) -> subprocess.CompletedProcess:
    full_cmd = cmd[:]
    if sudo and os.geteuid() != 0:
        full_cmd = ["sudo"] + full_cmd
    
    if capture_output:
        proc = subprocess.run(full_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, cwd=cwd)
    else:
        proc = subprocess.run(full_cmd, text=True, env=env, cwd=cwd)
    
    if check and proc.returncode != 0:
        log_fail(f"Command failed: {' '.join(full_cmd)} (exit {proc.returncode})")
        if capture_output and proc.stdout and proc.stdout.strip():
            print_captured_block("stdout", proc.stdout)
        if capture_output and proc.stderr and proc.stderr.strip():
            print_captured_block("stderr", proc.stderr)
        raise subprocess.CalledProcessError(proc.returncode, full_cmd)
    return proc


def ensure_sudo() -> None:
    if os.geteuid() == 0:
        return
    log_action("Elevating permissions…")
    run_cmd(["sudo", "-v"], check=True)

    def keepalive(stop: threading.Event):
        while not stop.is_set():
            # Refresh cached credentials without prompting
            p = subprocess.run(["sudo", "-n", "true"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if p.returncode != 0:
                # Credentials expired; we won't keep trying aggressively
                break
            stop.wait(60)

    global SUDO_THREAD
    SUDO_THREAD = threading.Thread(target=keepalive, args=(SUDO_STOP,), daemon=True)
    SUDO_THREAD.start()


def mktemp_path(suffix: str = "") -> str:
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    register_temp(path)
    return path


# ===============================
# Install Steps
# ===============================
DISCORD_URL = "https://discord.com/api/download/stable?platform=linux&format=deb"
VENCORD_URL = "https://github.com/Vendicated/VencordInstaller/releases/latest/download/VencordInstallerCli-Linux"


def step_download_discord() -> str:
    deb_path = mktemp_path(suffix=".deb")
    download_with_progress(DISCORD_URL, deb_path, "Discord .deb")
    return deb_path


def step_install_discord(deb_path: str):
    log_action("Installing Discord package")
    run_cmd(["dpkg", "-i", deb_path], sudo=True, check=False)
    log_action("Fixing missing dependencies…")
    run_cmd(["apt-get", "install", "-f", "-y"], sudo=True, check=True)
    log_ok("Discord installation step completed")


def step_download_vencord() -> str:
    cli_path = mktemp_path()
    download_with_progress(VENCORD_URL, cli_path, "Vencord Installer")
    # Make executable
    st = os.stat(cli_path)
    os.chmod(cli_path, st.st_mode | stat.S_IEXEC)
    # no user-facing log; internal detail
    return cli_path


def step_install_vencord(cli_path: str):
    xdg = os.environ.get("XDG_CONFIG_HOME", "")
    env_cmd = ["env", f"XDG_CONFIG_HOME={xdg}", cli_path, "--install", "--debug", "--location=/usr/share/discord"]
    log_action("Running Vencord installer")
    
    result = run_cmd(env_cmd, sudo=True, check=True)
    
    # Extract hash information from debug output
    output = result.stdout + result.stderr
    existing_hash = None
    latest_hash = None
    
    for line in output.split('\n'):
        if "Existing hash is" in line:
            match = re.search(r'Existing hash is (\w+)', line)
            if match:
                existing_hash = match.group(1)
        elif "Latest hash is" in line:
            match = re.search(r'Latest hash is (\w+)', line)
            if match:
                latest_hash = match.group(1)
    
    # Display hash information in success message
    hash_info = ""
    if existing_hash and latest_hash:
        if existing_hash == latest_hash:
            hash_info = f" (hash {latest_hash} - up to date)"
        else:
            hash_info = f" (updated from {existing_hash} to {latest_hash})"
    elif latest_hash:
        hash_info = f" (hash {latest_hash})"
    
    log_ok(f"Vencord installed{hash_info}")


def step_post_install_checks():
    log_action("Verifying installation…")
    # Discord binary
    candidates = [
        "/usr/bin/discord",
        "/usr/share/discord/Discord",
    ]
    found_bin = next((p for p in candidates if os.path.exists(p)), None)
    if not found_bin:
        log_fail("Discord binary not found in expected locations")

    # Desktop entry
    desktop = "/usr/share/applications/discord.desktop"
    if not os.path.exists(desktop):
        log_fail("Desktop entry missing: /usr/share/applications/discord.desktop")


def maybe_launch_discord():
    try:
        ans = input("Launch Discord now? [y/N]: ").strip().lower()
    except EOFError:
        ans = "n"
    if ans == "y":
        log_action("Launching Discord…")
        try:
            subprocess.Popen(["discord"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            log_ok("Discord launched")
        except FileNotFoundError:
            log_fail("'discord' not found on PATH. Try starting from your app menu.")


def main():
    print_banner()
    ensure_sudo()

    # Download Discord
    deb_path = step_download_discord()

    # Install Discord + fix deps
    step_install_discord(deb_path)

    # Download Vencord installer
    cli_path = step_download_vencord()

    # Install Vencord
    step_install_vencord(cli_path)

    # Checks
    step_post_install_checks()

    # Cleanup temp files happens via atexit
    log_ok("All done!")
    maybe_launch_discord()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        handle_signal(signal.SIGINT, None)
    except subprocess.CalledProcessError:
        # Error already logged with captured output
        sys.exit(1)
    except Exception as e:
        log_fail(f"Unexpected error: {e}")
        sys.exit(1)

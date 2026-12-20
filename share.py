"""Start the shared Recovr instance with its existing Windows database."""

import os
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


def prepare(folder):
    database = folder / "shared.db"
    backups = folder / "backups"
    if not database.is_file() or not database.stat().st_size:
        raise SystemExit(f"Missing shared database: {database}. Restore a backup first.")
    backups.mkdir(exist_ok=True)
    target = backups / datetime.now().strftime("shared-%Y%m%d-%H%M%S-%f.db")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as source:
        count = source.execute("SELECT count(*) FROM users").fetchone()[0]
        with closing(sqlite3.connect(target)) as backup:
            source.backup(backup)
            if backup.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise SystemExit("Backup verification failed.")
    print(f"Shared accounts: {count}. Backup: {target}", flush=True)
    return dict(os.environ, DATABASE_URL="", LOSTFOUND_DB_PATH=str(database),
                LOSTFOUND_UPLOAD_DIR=str(folder / "uploads"), LOSTFOUND_COOKIE_SECURE="true",
                LOSTFOUND_SESSION_COOKIE="recovr_shared", LOSTFOUND_STORAGE_BACKEND="local")


def main():
    env = prepare(Path(os.environ["LOCALAPPDATA"]) / "RecovrShared")
    if "--check" in sys.argv:
        return
    url = "http://127.0.0.1:8093"
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
         "--port", "8093", "--limit-concurrency", "20"],
        cwd=ROOT, env=env,
    )
    try:
        for _ in range(60):
            time.sleep(0.5)
            if server.poll() is not None:
                raise SystemExit("Cannot start Recovr. Check whether sharing is already running.")
            try:
                with urlopen(url + "/api/health", timeout=1) as response:
                    if response.status == 200:
                        time.sleep(1)
                        if server.poll() is None:
                            break
            except OSError:
                continue
        else:
            raise SystemExit("Recovr did not start.")
        subprocess.run([str(ROOT / "cloudflared.exe"), "tunnel", "--no-autoupdate",
                        "--protocol", "http2", "--url", url], check=True)
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait()


if __name__ == "__main__":
    main()

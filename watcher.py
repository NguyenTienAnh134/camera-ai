# watcher.py — Giam sat + khoi dong lai Camera AI khi crash (v18).
#
# Chay rieng (khong phai tu app.py):
#   python watcher.py
#
#   - Tim CameraAI.exe canh watcher.py (neu co) hoac chay
#     `python app.py` tu source.
#   - App thoat sach (ma 0, user tat app chu dong) -> watcher dung,
#     khong khoi dong lai.
#   - App crash (ma != 0) -> cho 10 giay roi khoi dong lai, toi da
#     5 lan, sau do dung + ghi log (tranh vong lap vo han neu app
#     loi ngay luc mo).
#   - Log ghi ra watcher.log (canh watcher.py) + in ra console.
#
# Chi dung thu vien chuan, chay duoc tren moi may co Python.
# Cach dung tren Windows + shortcut tuy chon o bo cai dat:
# xem BUILD_WINDOWS.md muc 1 (v18).
import argparse
import os
import subprocess
import sys
import time
from datetime import datetime

MAX_RESTARTS = 5
BACKOFF_SECONDS = 10
LOG_NAME = "watcher.log"


def log_path(base_dir=None):
    base = base_dir or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, LOG_NAME)


def choose_target(base_dir=None):
    """-> ("exe", duong dan) neu co CameraAI.exe canh watcher.py,
    khong thi ("py", duong dan app.py)."""
    base = base_dir or os.path.dirname(os.path.abspath(__file__))
    exe = os.path.join(base, "CameraAI.exe")
    if os.path.exists(exe):
        return ("exe", exe)
    return ("py", os.path.join(base, "app.py"))


def target_command(kind, path):
    """Lệnh chạy app: [exe] hoac [python, app.py]."""
    if kind == "exe":
        return [path]
    return [sys.executable, path]


def run_watcher(target_cmd, max_restarts=MAX_RESTARTS,
                backoff_seconds=BACKOFF_SECONDS, runner=None,
                sleep=None, log_fn=None):
    """Vong lap giam sat. runner(cmd) -> ma thoat (mac dinh
    subprocess.run); sleep(giay) + log_fn(text) co the truyen vao
    de test. Tra 0 neu app thoat sach, 1 neu het so lan khoi dong
    lai (crash lien tuc)."""
    log = log_fn or (lambda msg: print(msg, flush=True))
    run = runner or (lambda cmd: subprocess.run(cmd).returncode)
    wait = sleep or time.sleep
    restarts = 0
    while True:
        try:
            code = run(target_cmd)
        except Exception as e:
            log("[watcher] Khong chay duoc app: %s" % e)
            code = 1
        if code == 0:
            log("[watcher] App thoat sach (ma 0), dung giam sat.")
            return 0
        restarts += 1
        if restarts > max_restarts:
            log("[watcher] App crash lien tuc, da khoi dong lai "
                "%d lan, dung de tranh vong lap vo han. "
                "Kiem tra app.log." % max_restarts)
            return 1
        log("[watcher] App crash (ma %s), khoi dong lai sau %ss "
            "(lan %d/%d)..." % (code, backoff_seconds, restarts,
                                max_restarts))
        wait(backoff_seconds)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Giam sat Camera AI: khoi dong lai khi crash.")
    ap.add_argument("--max-restarts", type=int, default=MAX_RESTARTS,
                    help="So lan khoi dong lai toi da (mac dinh 5).")
    ap.add_argument("--backoff", type=int, default=BACKOFF_SECONDS,
                    help="Cho bao nhieu giay truoc moi lan khoi dong "
                         "lai (mac dinh 10).")
    ap.add_argument("--target", default=None,
                    help="Duong dan .exe / app.py (mac dinh tu tim).")
    ap.add_argument("--log", default=None,
                    help="File log (mac dinh watcher.log canh script).")
    args = ap.parse_args(argv)
    base = os.path.dirname(os.path.abspath(__file__))
    if args.target:
        kind = "exe" if args.target.lower().endswith(".exe") else "py"
        target = (kind, args.target)
    else:
        target = choose_target(base)
    cmd = target_command(*target)
    log_file = args.log or log_path(base)

    def _log(msg):
        line = "%s %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                          msg)
        print(line, flush=True)
        try:
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass

    _log("[watcher] Giam sat: %s" % " ".join(cmd))
    return run_watcher(cmd, max_restarts=args.max_restarts,
                       backoff_seconds=args.backoff, log_fn=_log)


if __name__ == "__main__":
    sys.exit(main())

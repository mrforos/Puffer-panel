#!/usr/bin/env python3
"""
MCForos PufferPanel Manager (python.py)
- Render Web Mode: Automatically runs Flask web dashboard on 0.0.0.0:$PORT when deployed on Render.
- Termux/Linux CLI Mode: Installs, configures, and manages PufferPanel 24/7 via proot-distro & tmux.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import shutil
import socket
import subprocess
import sys
import time


PUFFER_DEB_URL = (
    "https://github.com/pufferpanel/pufferpanel/releases/download/"
    "v3.0.9/pufferpanel_3.0.9_arm64.deb"
)
TMUX_SESSION = "puffer"

DEFAULT_USERNAME = "admin"
DEFAULT_EMAIL = "mdforos9@gmail.com"
DEFAULT_PASSWORD = "?Aa12345"
DEFAULT_IS_ADMIN = True


RENDER_DASHBOARD_HTML = """<!doctype html>
<html lang="bn">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>MCForos PufferPanel Manager</title>
  <style>
    :root { color-scheme: dark; }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: system-ui, -apple-system, 'Segoe UI', sans-serif;
      background: #030712;
      color: #f1f5f9;
      line-height: 1.6;
    }
    .wrap { max-width: 980px; margin: 0 auto; padding: 24px 16px 48px; }
    .header {
      background: #0b0f19;
      border: 1px solid #1e293b;
      border-radius: 16px;
      padding: 20px;
      margin-bottom: 20px;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
    }
    .title { font-size: 1.4rem; font-weight: 700; color: #34d399; margin: 0; }
    .sub { font-size: 0.9rem; color: #94a3b8; margin: 4px 0 0; }
    .badge {
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 0.8rem;
      font-weight: 600;
      background: rgba(16, 185, 129, 0.12);
      color: #34d399;
      border: 1px solid rgba(16, 185, 129, 0.35);
    }
    .warn {
      background: rgba(245, 158, 11, 0.1);
      border: 1px solid rgba(245, 158, 11, 0.35);
      color: #fde68a;
      border-radius: 12px;
      padding: 14px 16px;
      margin-bottom: 20px;
      font-size: 0.9rem;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 16px;
      margin-bottom: 20px;
    }
    .card {
      background: #0b0f19;
      border: 1px solid #1e293b;
      border-radius: 14px;
      padding: 18px;
    }
    .card h3 { margin: 0 0 8px; font-size: 1.05rem; color: #f8fafc; }
    .status-off {
      display: inline-block;
      font-size: 0.78rem;
      color: #fda4af;
      background: rgba(244, 63, 94, 0.12);
      border: 1px solid rgba(244, 63, 94, 0.3);
      padding: 3px 10px;
      border-radius: 999px;
      margin-bottom: 8px;
    }
    .status-on {
      display: inline-block;
      font-size: 0.78rem;
      color: #34d399;
      background: rgba(16, 185, 129, 0.12);
      border: 1px solid rgba(16, 185, 129, 0.3);
      padding: 3px 10px;
      border-radius: 999px;
      margin-bottom: 8px;
    }
    pre {
      background: #020617;
      border: 1px solid #1e293b;
      border-radius: 10px;
      padding: 12px;
      overflow-x: auto;
      font-size: 0.82rem;
      color: #34d399;
      margin: 10px 0 0;
    }
    button.copy {
      margin-top: 10px;
      background: #059669;
      color: #fff;
      border: 0;
      border-radius: 8px;
      padding: 8px 14px;
      font-size: 0.82rem;
      font-weight: 600;
      cursor: pointer;
    }
    button.copy:hover { background: #10b981; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="header">
      <div>
        <h1 class="title">MCForos PufferPanel Manager</h1>
        <p class="sub">Render Web Dashboard — GitHub Codespaces, Termux, Docker ও DuckDNS কন্ট্রোল</p>
      </div>
      <span class="badge">Render Web: সচল</span>
    </div>

    <div class="warn">
      <strong>গুরুত্বপূর্ণ তথ্য:</strong> Render শুধুমাত্র ওয়েব ড্যাশবোর্ড (HTTP/HTTPS) চালাতে পারে।
      Minecraft Bedrock সার্ভারের <strong>UDP পোর্ট (19132)</strong> বা PufferPanel সরাসরি Render-এ চলে না।
      সার্ভার চালাতে আপনার ফোনের <strong>Termux</strong>, <strong>GitHub Codespaces + Playit.gg</strong> অথবা একটি <strong>Linux VPS</strong> ব্যবহার করুন।
    </div>

    <div class="grid">
      <div class="card">
        <span class="status-on">যাচাইকৃত (Render Web)</span>
        <h3>ওয়েব ম্যানেজার ড্যাশবোর্ড</h3>
        <p class="sub">এই Python Flask অ্যাপটি Render সার্ভারে সফলভাবে চালু আছে।</p>
      </div>
      <div class="card">
        <span class="status-off">যাচাই করা হয়নি</span>
        <h3>PufferPanel (Port 8080)</h3>
        <p class="sub">স্থানীয় Termux/Codespaces টার্মিনালে চালু করে পোর্ট যাচাই করতে হবে।</p>
      </div>
      <div class="card">
        <span class="status-off">UDP সীমাবদ্ধ</span>
        <h3>Minecraft Bedrock (19132/UDP)</h3>
        <p class="sub">Codespaces ও Render UDP পোর্ট ফরওয়ার্ডিং সাপোর্ট করে না; Playit.gg বা VPS প্রয়োজন।</p>
      </div>
    </div>

    <div class="card" style="margin-bottom: 16px;">
      <h3>১. Termux-এ অটো সেটআপ কমান্ড</h3>
      <p class="sub">আপনার ফোনের Termux অ্যাপে এই কমান্ডটি চালালে PufferPanel ইনস্টল ও ২৪/৭ চালু হবে:</p>
      <pre id="cmd1">pkg install -y python curl && curl -sSL https://raw.githubusercontent.com/mrforos/Foros-mc-hosting-/main/python.py -o python.py && python3 python.py --auto</pre>
      <button class="copy" onclick="copyText('cmd1', this)">কমান্ড কপি করুন</button>
    </div>

    <div class="card">
      <h3>২. Docker PufferPanel কমান্ড (Codespaces / VPS)</h3>
      <p class="sub">টার্মিনালে PufferPanel ডকার কন্টেইনার চালানোর কমান্ড:</p>
      <pre id="cmd2">docker run -d --name pufferpanel --restart unless-stopped -p 8080:8080 -p 19132:19132/udp -v pufferpanel-config:/etc/pufferpanel -v pufferpanel-data:/var/lib/pufferpanel pufferpanel/pufferpanel:latest</pre>
      <button class="copy" onclick="copyText('cmd2', this)">কমান্ড কপি করুন</button>
    </div>
  </div>
  <script>
    function copyText(id, btn) {
      var text = document.getElementById(id).innerText;
      navigator.clipboard.writeText(text).then(function() {
        var old = btn.innerText;
        btn.innerText = 'কপি হয়েছে!';
        setTimeout(function() { btn.innerText = old; }, 1800);
      });
    }
  </script>
</body>
</html>
"""


def create_web_app():
    try:
        from flask import Flask, jsonify, Response
    except ImportError:
        return None

    web_app = Flask(__name__)

    @web_app.route("/", methods=["GET", "HEAD"])
    def index():
        return Response(RENDER_DASHBOARD_HTML, mimetype="text/html; charset=utf-8")

    @web_app.route("/health", methods=["GET", "HEAD"])
    def health():
        return jsonify({"status": "ok", "service": "mcforos-pufferpanel-manager"})

    return web_app


# Expose WSGI app for Gunicorn on Render (`gunicorn python:app`)
app = create_web_app()


def run_builtin_http_server(port: int) -> None:
    class Handler(BaseHTTPRequestHandler):
        def _send_common_headers(self, content_type: str, length: int) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.end_headers()

        def do_HEAD(self):
            if self.path == "/health":
                body = json.dumps({"status": "ok"}).encode("utf-8")
                self._send_common_headers("application/json", len(body))
            else:
                body = RENDER_DASHBOARD_HTML.encode("utf-8")
                self._send_common_headers("text/html; charset=utf-8", len(body))

        def do_GET(self):
            if self.path == "/health":
                body = json.dumps({"status": "ok"}).encode("utf-8")
                self._send_common_headers("application/json", len(body))
                self.wfile.write(body)
                return

            body = RENDER_DASHBOARD_HTML.encode("utf-8")
            self._send_common_headers("text/html; charset=utf-8", len(body))
            self.wfile.write(body)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f">>> Web server listening on http://0.0.0.0:{port}", flush=True)
    server.serve_forever()


def start_web_server() -> None:
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    if app is not None:
        print(f">>> Flask web dashboard starting on {host}:{port}", flush=True)
        app.run(host=host, port=port)
    else:
        run_builtin_http_server(port)


def is_render_environment() -> bool:
    return bool(
        os.environ.get("RENDER")
        or os.environ.get("RENDER_EXTERNAL_URL")
        or os.environ.get("PORT")
    )


def is_termux_host() -> bool:
    return shutil.which("proot-distro") is not None


def run_cmd(cmd: str, check: bool = False) -> int:
    print(f"\n[CMD] {cmd}")
    proc = subprocess.run(cmd, shell=True)
    if check and proc.returncode != 0:
        raise RuntimeError(f"Command failed with exit code {proc.returncode}")
    return proc.returncode


def run_in_ubuntu(bash_script: str, interactive: bool = False) -> int:
    if is_termux_host():
        return subprocess.run(
            ["proot-distro", "login", "ubuntu", "--", "bash", "-c", bash_script]
        ).returncode
    return subprocess.run(["bash", "-c", bash_script]).returncode


def is_port_open(port: int = 8080, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.5)
        return s.connect_ex((host, port)) == 0


def wait_for_panel(timeout: int = 15) -> bool:
    print("\n>>> PufferPanel পোর্ট 8080 চালু হওয়ার জন্য অপেক্ষা করা হচ্ছে...")
    for _ in range(timeout):
        if is_port_open(8080):
            return True
        time.sleep(1)
    return False


def ensure_termux_tools() -> None:
    if not is_termux_host():
        return
    print("\n>>> [1/4] Termux Wake-Lock এবং প্রয়োজনীয় টুলস (tmux, curl) চেক করা হচ্ছে...")
    subprocess.run("termux-wake-lock", shell=True)
    missing = []
    for pkg in ("tmux", "curl", "wget", "proot-distro"):
        if shutil.which(pkg) is None:
            missing.append(pkg)
    if missing:
        run_cmd(f"pkg update -y && pkg install -y {' '.join(missing)}", check=True)

    rootfs_dir = (
        "/data/data/com.termux/files/usr/var/lib/proot-distro/installed-rootfs/ubuntu"
    )
    if not os.path.exists(rootfs_dir):
        print("\n>>> [2/4] Ubuntu ডাউনলোড ও ইনস্টল হচ্ছে (কিছুক্ষণ অপেক্ষা করুন)...")
        run_cmd("proot-distro install ubuntu", check=True)
    else:
        print(">>> Ubuntu আগে থেকেই ইনস্টল করা আছে।")


def ensure_pufferpanel_installed() -> None:
    print("\n>>> [3/4] Ubuntu-র ভেতরে PufferPanel ও Java 21 সেটআপ করা হচ্ছে...")
    setup_script = f"""
set -e
export DEBIAN_FRONTEND=noninteractive
ln -fs /usr/share/zoneinfo/Asia/Dhaka /etc/localtime 2>/dev/null || true

if ! command -v pufferpanel >/dev/null 2>&1; then
    apt-get update -y
    apt-get install -y curl wget tzdata python3 procps openjdk-21-jre-headless
    dpkg --add-architecture arm64 || true
    curl -sSL -o /tmp/pufferpanel.deb "{PUFFER_DEB_URL}"
    dpkg -i --force-architecture /tmp/pufferpanel.deb || apt-get --fix-broken install -y
    rm -f /tmp/pufferpanel.deb
else
    apt-get install -y python3 procps >/dev/null 2>&1 || true
fi

python3 - << 'PYEOF'
import json, os
path = "/etc/pufferpanel/config.json"
data = {{}}
if os.path.exists(path):
    try:
        with open(path, "r") as f:
            data = json.load(f)
    except Exception:
        data = {{}}
if "security" not in data or not isinstance(data["security"], dict):
    data["security"] = {{}}
data["security"]["forceOpenat"] = True
os.makedirs(os.path.dirname(path), exist_ok=True)
with open(path, "w") as f:
    json.dump(data, f, indent=2)
print(">>> config.json এ forceOpenat=True সফলভাবে সেভ হয়েছে।")
PYEOF
"""
    rc = run_in_ubuntu(setup_script)
    if rc != 0:
        raise RuntimeError("PufferPanel ইনস্টলেশনে সমস্যা হয়েছে।")


def stop_pufferpanel() -> None:
    print("\n>>> পুরোনো PufferPanel ও পোর্ট 8080 পরিষ্কার করা হচ্ছে...")
    if is_termux_host():
        subprocess.run(
            f"tmux kill-session -t {TMUX_SESSION} 2>/dev/null || true", shell=True
        )
    run_in_ubuntu("pkill -9 pufferpanel 2>/dev/null || true")
    time.sleep(1)


def start_pufferpanel() -> None:
    stop_pufferpanel()
    print("\n>>> [4/4] PufferPanel ২৪/৭ ব্যাকগ্রাউন্ডে চালু করা হচ্ছে...")
    if is_termux_host():
        subprocess.run("termux-wake-lock", shell=True)
        cmd = (
            f"tmux new-session -d -s {TMUX_SESSION} "
            "'proot-distro login ubuntu -- pufferpanel run'"
        )
        run_cmd(cmd, check=True)
    else:
        run_in_ubuntu("nohup pufferpanel run > /tmp/pufferpanel.log 2>&1 &")

    if wait_for_panel(15):
        print("\n====================================================")
        print(" [SUCCESS] PufferPanel সফলভাবে চালু হয়েছে!")
        print(" ব্রাউজারে ওপেন করুন: http://localhost:8080")
        print(" (ব্যাকগ্রাউন্ডে রাখতে ফোনের Home বাটন চাপুন)")
        print("====================================================")
    else:
        print("\n[WARNING] পোর্ট 8080 এখনও রেডি হয়নি। লগ চেক করুন (Option 6)।")


def create_admin_user(auto: bool = False) -> None:
    if auto:
        username = DEFAULT_USERNAME
        email = DEFAULT_EMAIL
        password = DEFAULT_PASSWORD
        is_admin = DEFAULT_IS_ADMIN
        print(f"\n>>> Admin অ্যাকাউন্ট সেটআপ করা হচ্ছে ({username} / {email})...")
    else:
        print("\n--- নতুন Admin অ্যাকাউন্ট তৈরি ---")
        username = input(f"Username (ডিফল্ট {DEFAULT_USERNAME}): ").strip() or DEFAULT_USERNAME
        email = input(f"Email (ডিফল্ট {DEFAULT_EMAIL}): ").strip() or DEFAULT_EMAIL
        password = input("Password (ডিফল্ট পাসওয়ার্ড ব্যবহার করতে Enter দিন): ").strip() or DEFAULT_PASSWORD
        admin_ans = input("Admin পারমিশন দেবেন? (Y/n): ").strip().lower()
        is_admin = admin_ans != "n"

    admin_flag = "--admin" if is_admin else ""
    safe_cmd = (
        f'pufferpanel user add --name "{username}" '
        f'--email "{email}" --password "{password}" {admin_flag}'
    )
    rc = run_in_ubuntu(safe_cmd)
    if rc != 0:
        admin_word = "Yes" if is_admin else "No"
        heredoc_cmd = (
            "pufferpanel user add << 'U_EOF'\n"
            f"{username}\n"
            f"{email}\n"
            f"{password}\n"
            f"{password}\n"
            f"{admin_word}\n"
            "U_EOF"
        )
        rc2 = run_in_ubuntu(heredoc_cmd)
        if rc2 == 0:
            print(f">>> [OK] Admin অ্যাকাউন্ট তৈরি হয়েছে: {username} ({email})")
        elif not auto:
            print("\n>>> ইন্টারেক্টিভ মোডে ইউজার তৈরি করা হচ্ছে:")
            run_in_ubuntu("pufferpanel user add", interactive=True)
    else:
        print(f">>> [OK] Admin অ্যাকাউন্ট তৈরি হয়েছে: {username} ({email})")


def install_plugins() -> None:
    print("\n--- সার্ভার প্লাগইন ডাউনলোডার (সাইজ লিমিট ছাড়াই) ---")
    print("1) Geyser-Spigot.jar (Bedrock প্লেয়ারদের জন্য)")
    print("2) Floodgate-Spigot.jar (অ্যাকাউন্ট ছাড়া Bedrock জয়েন)")
    print("3) Playit.gg Plugin (ফ্রি পাবলিক আইপি ও টানেল)")
    print("4) সবগুলো একসাথে ইনস্টল করুন (Geyser + Floodgate + Playit)")
    choice = input("পছন্দ লিখুন (1-4): ").strip()

    urls = []
    if choice in ("1", "4"):
        urls.append(
            (
                "Geyser-Spigot.jar",
                "https://download.geysermc.org/v2/projects/geyser/versions/latest/builds/latest/downloads/spigot",
            )
        )
    if choice in ("2", "4"):
        urls.append(
            (
                "Floodgate-Spigot.jar",
                "https://download.geysermc.org/v2/projects/floodgate/versions/latest/builds/latest/downloads/spigot",
            )
        )
    if choice in ("3", "4"):
        urls.append(
            (
                "playit-minecraft-plugin.jar",
                "https://github.com/playit-cloud/playit-minecraft-plugin/releases/latest/download/playit-minecraft-plugin.jar",
            )
        )

    if not urls:
        print("বাতিল করা হয়েছে।")
        return

    dl_commands = "\n".join(
        [
            f'curl -sSL -o "$SERVER_DIR/plugins/{name}" "{url}" && echo "[OK] {name} ডাউনলোড হয়েছে!"'
            for name, url in urls
        ]
    )

    script = f"""
SERVER_DIR=$(ls -d /var/lib/pufferpanel/servers/* 2>/dev/null | head -n 1)
if [ -z "$SERVER_DIR" ]; then
    echo "[ERROR] কোনো সার্ভার পাওয়া যায়নি! আগে PufferPanel থেকে একটি সার্ভার তৈরি করুন।"
    exit 1
fi
mkdir -p "$SERVER_DIR/plugins"
echo "সার্ভার পাওয়া গেছে: $SERVER_DIR"
{dl_commands}
"""
    run_in_ubuntu(script)


def show_status_and_logs() -> None:
    print("\n--- সিস্টেম স্ট্যাটাস ---")
    running = is_port_open(8080)
    print(
        f"PufferPanel (Port 8080): {'চালু আছে (ONLINE)' if running else 'বন্ধ আছে (OFFLINE)'}"
    )
    if is_termux_host():
        rc = subprocess.run(
            f"tmux has-session -t {TMUX_SESSION} 2>/dev/null", shell=True
        ).returncode
        print(f"Tmux Session ({TMUX_SESSION}): {'Active' if rc == 0 else 'Not running'}")
        if rc == 0:
            print("\nশেষ ১৫ লাইনের লগ:")
            subprocess.run(
                f"tmux capture-pane -pt {TMUX_SESSION} -S -15", shell=True
            )
    else:
        if os.path.exists("/tmp/pufferpanel.log"):
            run_cmd("tail -n 15 /tmp/pufferpanel.log")


def full_setup_and_start() -> None:
    ensure_termux_tools()
    ensure_pufferpanel_installed()
    create_admin_user(auto=True)
    start_pufferpanel()


def main() -> None:
    if "--web" in sys.argv or is_render_environment():
        start_web_server()
        return

    if "--auto" in sys.argv:
        ensure_termux_tools()
        ensure_pufferpanel_installed()
        create_admin_user(auto=True)
        start_pufferpanel()
        return

    while True:
        status_text = "ONLINE (http://localhost:8080)" if is_port_open(8080) else "OFFLINE"
        print("\n====================================================")
        print("   MCForos PufferPanel Python Manager (python.py)   ")
        print(f"   বর্তমান অবস্থা: {status_text}")
        print("====================================================")
        print("1. সম্পূর্ণ সেটআপ ও ২৪/৭ চালু করুন (Full Setup + Start)")
        print("2. শুধু Start / Restart করুন (Port 8080 এরর ফিক্সসহ)")
        print("3. PufferPanel Stop (বন্ধ) করুন")
        print("4. নতুন Admin অ্যাকাউন্ট তৈরি করুন")
        print("5. বড় প্লাগইন ডাউনলোড করুন (Geyser / Floodgate / Playit)")
        print("6. স্ট্যাটাস ও লাইভ লগ দেখুন")
        print("7. ওয়েব ড্যাশবোর্ড মোড চালু করুন (Web UI)")
        print("0. বের হয়ে যান (Exit)")
        choice = input("\nআপনার পছন্দ লিখুন [0-7]: ").strip()

        try:
            if choice == "1":
                full_setup_and_start()
            elif choice == "2":
                ensure_termux_tools()
                start_pufferpanel()
            elif choice == "3":
                stop_pufferpanel()
                print(">>> PufferPanel বন্ধ করা হয়েছে।")
            elif choice == "4":
                create_admin_user()
            elif choice == "5":
                install_plugins()
            elif choice == "6":
                show_status_and_logs()
            elif choice == "7":
                start_web_server()
            elif choice == "0":
                print("ধন্যবাদ! বিদায়।")
                break
            else:
                print("সঠিক সংখ্যা (0-7) লিখুন।")
        except Exception as exc:
            print(f"\n[ERROR] সমস্যা হয়েছে: {exc}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
MCForos PufferPanel Manager (Render Edition)
Lightweight (<60MB RAM) Flask Control Panel + Real Google Drive OAuth Backup/Restore + DuckDNS Server-Side API
"""

from datetime import datetime, timezone
import functools
import hmac
import html as html_lib
import io
import json
import os
from pathlib import Path
import secrets
import socket
import tarfile
import urllib.parse

from flask import Flask, Response, jsonify, redirect, request, session, url_for
import requests
from werkzeug.middleware.proxy_fix import ProxyFix


BASE_DIR = Path(__file__).resolve().parent
SERVER_DATA_DIR = BASE_DIR / "server_data"
SERVER_DATA_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_DRIVE_FILES_URL = "https://www.googleapis.com/drive/v3/files"
GOOGLE_DRIVE_UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files"
GOOGLE_DRIVE_ABOUT_URL = "https://www.googleapis.com/drive/v3/about"
GOOGLE_SCOPES = "https://www.googleapis.com/auth/drive.file"


def _safe_int(value: str, default: int) -> int:
    try:
        parsed = int(str(value).strip())
        return parsed if 1 <= parsed <= 65535 else default
    except Exception:
        return default


def get_config():
    return {
        "admin_username": os.environ.get("ADMIN_USERNAME", "admin").strip() or "admin",
        "admin_email": os.environ.get("ADMIN_EMAIL", "mdforos9@gmail.com").strip() or "mdforos9@gmail.com",
        "admin_password": os.environ.get("ADMIN_PASSWORD", ""),
        "timezone": os.environ.get("TZ", "Asia/Dhaka").strip() or "Asia/Dhaka",
        "pufferpanel_url": os.environ.get("PUFFERPANEL_URL", "").strip(),
        "pufferpanel_port": _safe_int(os.environ.get("PUFFERPANEL_PORT", "8080"), 8080),
        "java_port": _safe_int(os.environ.get("JAVA_PORT", "25565"), 25565),
        "bedrock_port": _safe_int(os.environ.get("BEDROCK_PORT", "19132"), 19132),
        "duckdns_subdomain": os.environ.get("DUCKDNS_SUBDOMAIN", "mcforos").strip() or "mcforos",
        "duckdns_token": os.environ.get("DUCKDNS_TOKEN", "").strip(),
        "google_client_id": os.environ.get("GOOGLE_CLIENT_ID", "").strip(),
        "google_client_secret": os.environ.get("GOOGLE_CLIENT_SECRET", "").strip(),
        "google_redirect_uri": os.environ.get("GOOGLE_REDIRECT_URI", "").strip(),
        "google_drive_folder_id": os.environ.get("GOOGLE_DRIVE_FOLDER_ID", "").strip(),
    }


def get_oauth_redirect_uri(cfg: dict) -> str:
    if cfg.get("google_redirect_uri"):
        return cfg["google_redirect_uri"]
    return request.url_root.rstrip("/") + "/oauth/callback"


def login_required(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("logged_in"):
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "লগইন প্রয়োজন"}), 401
            return redirect(url_for("login_page"))
        return fn(*args, **kwargs)

    return wrapper


def verify_pufferpanel(url: str) -> dict:
    if not url:
        return {"verified": False, "detail": "PUFFERPANEL_URL সেট করা নেই"}
    try:
        resp = requests.get(url, timeout=4, allow_redirects=True)
        return {
            "verified": resp.status_code < 500,
            "detail": f"HTTP {resp.status_code}",
        }
    except Exception:
        return {"verified": False, "detail": "প্যানেলে সংযোগ পাওয়া যায়নি"}


def verify_duckdns(subdomain: str) -> dict:
    domain = f"{subdomain}.duckdns.org"
    try:
        ip = socket.gethostbyname(domain)
        return {"verified": True, "domain": domain, "ip": ip}
    except Exception:
        return {"verified": False, "domain": domain, "ip": None}


def verify_tcp_port(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=2.5):
            return True
    except Exception:
        return False


def refresh_google_token_if_needed() -> str | None:
    token_data = session.get("google_token")
    if not token_data:
        return None
    access_token = token_data.get("access_token")
    if not access_token:
        return None

    # Verify token & read Drive user + storage quota
    try:
        check = requests.get(
            GOOGLE_DRIVE_ABOUT_URL,
            params={"fields": "user(emailAddress,displayName),storageQuota(limit,usage)"},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=5,
        )
        if check.status_code == 200:
            payload = check.json()
            user = payload.get("user", {})
            quota = payload.get("storageQuota", {})
            session["google_user"] = {
                "emailAddress": user.get("emailAddress", ""),
                "displayName": user.get("displayName", ""),
                "quotaLimit": quota.get("limit"),
                "quotaUsage": quota.get("usage"),
            }
            return access_token
    except Exception:
        pass

    refresh_token = token_data.get("refresh_token")
    cfg = get_config()
    if refresh_token and cfg["google_client_id"] and cfg["google_client_secret"]:
        try:
            r = requests.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": cfg["google_client_id"],
                    "client_secret": cfg["google_client_secret"],
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
                timeout=8,
            )
            if r.status_code == 200:
                new_data = r.json()
                session["google_token"] = {
                    "access_token": new_data["access_token"],
                    "refresh_token": new_data.get("refresh_token") or refresh_token,
                }
                return new_data["access_token"]
        except Exception:
            pass
    return None


@app.route("/health", methods=["GET", "HEAD"])
def health():
    cfg = get_config()
    return jsonify(
        {
            "status": "ok",
            "service": "mcforos-pufferpanel-manager",
            "admin_configured": bool(cfg["admin_password"]),
            "google_oauth_configured": bool(
                cfg["google_client_id"] and cfg["google_client_secret"]
            ),
            "duckdns_token_configured": bool(cfg["duckdns_token"]),
        }
    )


@app.route("/login", methods=["GET", "POST"])
def login_page():
    cfg = get_config()
    error = ""
    if request.method == "POST":
        user_input = request.form.get("username", "").strip()
        pass_input = request.form.get("password", "")
        if not cfg["admin_password"]:
            error = "Render-এ ADMIN_PASSWORD এনভায়রনমেন্ট ভ্যারিয়েবল সেট করা হয়নি।"
        else:
            user_ok = hmac.compare_digest(
                user_input, cfg["admin_username"]
            ) or hmac.compare_digest(user_input, cfg["admin_email"])
            pass_ok = hmac.compare_digest(pass_input, cfg["admin_password"])
            if user_ok and pass_ok:
                session["logged_in"] = True
                session["username"] = cfg["admin_username"]
                session["email"] = cfg["admin_email"]
                return redirect(url_for("dashboard"))
            error = "ভুল ইউজারনেম বা পাসওয়ার্ড!"

    env_missing_notice = ""
    if not cfg["admin_password"]:
        env_missing_notice = (
            '<div class="warn">Render Dashboard &gt; Environment Variables-এ '
            '<b>ADMIN_PASSWORD</b> ও <b>SECRET_KEY</b> যোগ করুন।</div>'
        )

    err_html = f'<div class="err">{html_lib.escape(error)}</div>' if error else ""
    html = f"""<!doctype html>
<html lang="bn">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>লগইন - MCForos PufferPanel Manager</title>
  <style>
    body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#030712;color:#f1f5f9;font-family:system-ui,sans-serif;padding:16px}}
    .box{{width:100%;max-width:420px;background:#0b0f19;border:1px solid #1e293b;border-radius:16px;padding:24px}}
    h1{{margin:0 0 6px;color:#34d399;font-size:1.4rem}}
    p{{margin:0 0 18px;color:#94a3b8;font-size:.9rem}}
    label{{display:block;font-size:.8rem;color:#cbd5e1;margin-bottom:6px}}
    input{{width:100%;box-sizing:border-box;padding:12px;border-radius:10px;border:1px solid #334155;background:#020617;color:#fff;margin-bottom:14px}}
    button{{width:100%;padding:12px;border:0;border-radius:10px;background:#059669;color:#fff;font-weight:700;cursor:pointer;font-size:.95rem}}
    button:hover{{background:#10b981}}
    .err{{background:rgba(244,63,94,.14);border:1px solid rgba(244,63,94,.4);color:#fda4af;padding:10px;border-radius:10px;margin-bottom:14px;font-size:.85rem}}
    .warn{{background:rgba(245,158,11,.12);border:1px solid rgba(245,158,11,.4);color:#fde68a;padding:10px;border-radius:10px;margin-bottom:14px;font-size:.85rem}}
  </style>
</head>
<body>
  <div class="box">
    <h1>MCForos Manager</h1>
    <p>অ্যাডমিন অ্যাকাউন্ট দিয়ে নিরাপদে লগইন করুন</p>
    {env_missing_notice}
    {err_html}
    <form method="post">
      <label>Username বা Email</label>
      <input name="username" placeholder="admin / mdforos9@gmail.com" required />
      <label>Password</label>
      <input type="password" name="password" placeholder="Password" required />
      <button type="submit">লগইন করুন</button>
    </form>
  </div>
</body>
</html>"""
    return Response(html, mimetype="text/html; charset=utf-8")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login_page"))


@app.route("/oauth/start")
@login_required
def oauth_start():
    cfg = get_config()
    if not cfg["google_client_id"] or not cfg["google_client_secret"]:
        return (
            "GOOGLE_CLIENT_ID এবং GOOGLE_CLIENT_SECRET Render Environment Variables-এ সেট করা নেই।",
            400,
        )
    state = secrets.token_urlsafe(24)
    session["oauth_state"] = state
    redirect_uri = get_oauth_redirect_uri(cfg)
    params = {
        "client_id": cfg["google_client_id"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return redirect(f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}")


@app.route("/oauth/callback")
@login_required
def oauth_callback():
    oauth_error = request.args.get("error", "").strip()
    if oauth_error:
        session.pop("oauth_state", None)
        return (
            f"Google OAuth বাতিল বা ব্যর্থ হয়েছে: {html_lib.escape(oauth_error)}",
            400,
        )

    state = request.args.get("state", "")
    expected_state = session.pop("oauth_state", "")
    if not state or not expected_state or not hmac.compare_digest(state, expected_state):
        return "Invalid OAuth state", 400
    code = request.args.get("code", "")
    if not code:
        return "Authorization code missing", 400

    cfg = get_config()
    redirect_uri = get_oauth_redirect_uri(cfg)
    resp = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": cfg["google_client_id"],
            "client_secret": cfg["google_client_secret"],
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=10,
    )
    if resp.status_code != 200:
        return f"Google OAuth টোকেন পেতে ব্যর্থ: {resp.status_code}", 400

    token_json = resp.json()
    session["google_token"] = {
        "access_token": token_json.get("access_token", ""),
        "refresh_token": token_json.get("refresh_token", ""),
    }
    refresh_google_token_if_needed()
    return redirect(url_for("dashboard"))


@app.route("/oauth/disconnect", methods=["POST"])
@login_required
def oauth_disconnect():
    session.pop("google_token", None)
    session.pop("google_user", None)
    return jsonify({"ok": True})


@app.route("/api/status")
@login_required
def api_status():
    cfg = get_config()
    puffer = verify_pufferpanel(cfg["pufferpanel_url"])
    duck = verify_duckdns(cfg["duckdns_subdomain"])
    java_ok = (
        verify_tcp_port(duck["domain"], cfg["java_port"])
        if duck["verified"]
        else False
    )
    drive_token = refresh_google_token_if_needed()
    drive_user = session.get("google_user") if drive_token else None

    checks = [
        True,  # Render web panel active
        puffer["verified"],
        duck["verified"],
        java_ok,
        bool(drive_token),
    ]
    progress = int((sum(1 for c in checks if c) / len(checks)) * 100)

    return jsonify(
        {
            "progress": progress,
            "render_web": {"verified": True},
            "pufferpanel": puffer,
            "duckdns": duck,
            "minecraft_java": {
                "verified": java_ok,
                "port": cfg["java_port"],
            },
            "minecraft_bedrock": {
                "verified": False,
                "port": cfg["bedrock_port"],
                "note": "Render ও Codespaces UDP পোর্ট ফরওয়ার্ডিং সমর্থন করে না; Playit.gg বা VPS প্রয়োজন।",
            },
            "google_drive": {
                "verified": bool(drive_token),
                "user": drive_user,
                "oauth_configured": bool(
                    cfg["google_client_id"] and cfg["google_client_secret"]
                ),
                "folder_id": cfg["google_drive_folder_id"],
            },
        }
    )


@app.route("/api/duckdns/update", methods=["POST"])
@login_required
def api_duckdns_update():
    cfg = get_config()
    if not cfg["duckdns_token"]:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "DUCKDNS_TOKEN Render Environment Variables-এ সেট করা নেই।",
                }
            ),
            400,
        )
    body = request.get_json(silent=True) or {}
    ip = str(body.get("ip", "")).strip()
    r = requests.get(
        "https://www.duckdns.org/update",
        params={
            "domains": cfg["duckdns_subdomain"],
            "token": cfg["duckdns_token"],
            "ip": ip,
        },
        timeout=8,
    )
    ok = r.status_code == 200 and r.text.strip() == "OK"
    return jsonify({"ok": ok, "response": r.text.strip()})


@app.route("/api/drive/files")
@login_required
def api_drive_files():
    token = refresh_google_token_if_needed()
    if not token:
        return jsonify({"ok": False, "error": "Google Drive অনুমোদিত নয়"}), 401

    cfg = get_config()
    q_parts = ["trashed = false", "mimeType != 'application/vnd.google-apps.folder'"]
    if cfg["google_drive_folder_id"]:
        q_parts.append(f"'{cfg['google_drive_folder_id']}' in parents")

    r = requests.get(
        GOOGLE_DRIVE_FILES_URL,
        params={
            "q": " and ".join(q_parts),
            "fields": "files(id,name,size,modifiedTime)",
            "orderBy": "modifiedTime desc",
            "pageSize": 20,
        },
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    if r.status_code != 200:
        return jsonify({"ok": False, "error": "ফাইল তালিকা পড়া যায়নি"}), r.status_code
    return jsonify({"ok": True, "files": r.json().get("files", [])})


@app.route("/api/drive/backup", methods=["POST"])
@login_required
def api_drive_backup():
    token = refresh_google_token_if_needed()
    if not token:
        return jsonify({"ok": False, "error": "Google Drive অনুমোদিত নয়"}), 401

    cfg = get_config()
    # Ensure at least metadata snapshot exists in local server_data
    meta_file = SERVER_DATA_DIR / "mcforos-backup-meta.json"
    meta_file.write_text(
        json.dumps(
            {
                "app": "MCForos PufferPanel Manager",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "duckdns": f"{cfg['duckdns_subdomain']}.duckdns.org",
                "java_port": cfg["java_port"],
                "bedrock_port": cfg["bedrock_port"],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(SERVER_DATA_DIR, arcname="server_data")
    buf.seek(0)

    filename = f"mcforos-backup-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.tar.gz"
    metadata = {"name": filename}
    if cfg["google_drive_folder_id"]:
        metadata["parents"] = [cfg["google_drive_folder_id"]]

    files = {
        "metadata": (
            "metadata.json",
            json.dumps(metadata),
            "application/json; charset=UTF-8",
        ),
        "file": (filename, buf.getvalue(), "application/gzip"),
    }
    r = requests.post(
        GOOGLE_DRIVE_UPLOAD_URL,
        params={"uploadType": "multipart"},
        headers={"Authorization": f"Bearer {token}"},
        files=files,
        timeout=30,
    )
    if r.status_code not in (200, 201):
        return jsonify({"ok": False, "error": "Drive-এ ব্যাকআপ আপলোড ব্যর্থ হয়েছে"}), 500
    return jsonify({"ok": True, "file": r.json()})


@app.route("/api/drive/restore", methods=["POST"])
@login_required
def api_drive_restore():
    token = refresh_google_token_if_needed()
    if not token:
        return jsonify({"ok": False, "error": "Google Drive অনুমোদিত নয়"}), 401

    body = request.get_json(silent=True) or {}
    file_id = str(body.get("file_id", "")).strip()
    if not file_id:
        return jsonify({"ok": False, "error": "file_id প্রয়োজন"}), 400

    r = requests.get(
        f"{GOOGLE_DRIVE_FILES_URL}/{urllib.parse.quote(file_id)}",
        params={"alt": "media"},
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    if r.status_code != 200:
        return jsonify({"ok": False, "error": "Drive থেকে ফাইল ডাউনলোড ব্যর্থ"}), 500

    buf = io.BytesIO(r.content)
    root_abs = str(BASE_DIR.resolve())
    with tarfile.open(fileobj=buf, mode="r:gz") as tar:
        safe_members = []
        for member in tar.getmembers():
            if member.issym() or member.islnk() or not (member.isreg() or member.isdir()):
                return jsonify({"ok": False, "error": "অনিরাপদ ফাইল টাইপ ধরা পড়েছে"}), 400
            target_path = os.path.abspath(os.path.join(root_abs, member.name))
            if not (target_path == root_abs or target_path.startswith(root_abs + os.sep)):
                return jsonify({"ok": False, "error": "অনিরাপদ ফাইল পাথ ধরা পড়েছে"}), 400
            safe_members.append(member)
        tar.extractall(path=root_abs, members=safe_members)

    return jsonify({"ok": True, "message": "লোকাল server_data-তে ব্যাকআপ রিস্টোর হয়েছে"})


@app.route("/", methods=["GET", "HEAD"])
def dashboard():
    if request.method == "HEAD":
        return Response("", status=200)
    if not session.get("logged_in"):
        return redirect(url_for("login_page"))

    cfg = get_config()
    callback_url = html_lib.escape(get_oauth_redirect_uri(cfg))
    safe_user = html_lib.escape(str(session.get("username", cfg["admin_username"])))
    safe_email = html_lib.escape(str(session.get("email", cfg["admin_email"])))
    safe_duck = html_lib.escape(cfg["duckdns_subdomain"])
    safe_tz = html_lib.escape(cfg["timezone"])
    safe_puffer_url = html_lib.escape(cfg["pufferpanel_url"] or "সেট করা নেই")
    html = f"""<!doctype html>
<html lang="bn">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>MCForos PufferPanel Manager</title>
  <style>
    :root {{ color-scheme: dark; }}
    * {{ box-sizing: border-box; }}
    body {{ margin:0; background:#030712; color:#f1f5f9; font-family:system-ui,sans-serif; }}
    .wrap {{ max-width:1050px; margin:0 auto; padding:20px 16px 50px; }}
    .top {{ background:#0b0f19; border:1px solid #1e293b; border-radius:16px; padding:18px; display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:12px; margin-bottom:18px; }}
    .title {{ margin:0; color:#34d399; font-size:1.35rem; }}
    .sub {{ margin:4px 0 0; color:#94a3b8; font-size:.86rem; word-break:break-word; }}
    .btn {{ padding:9px 14px; border-radius:10px; border:0; background:#059669; color:#fff; font-weight:600; cursor:pointer; text-decoration:none; font-size:.85rem; display:inline-block; }}
    .btn:hover {{ background:#10b981; }}
    .btn-sec {{ background:#1e293b; color:#e2e8f0; }}
    .btn-danger {{ background:#be123c; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:14px; margin-bottom:18px; }}
    .card {{ background:#0b0f19; border:1px solid #1e293b; border-radius:14px; padding:16px; }}
    .pill {{ display:inline-block; padding:3px 10px; border-radius:999px; font-size:.75rem; font-weight:700; margin-bottom:8px; }}
    .ok {{ background:rgba(16,185,129,.12); color:#34d399; border:1px solid rgba(16,185,129,.35); }}
    .off {{ background:rgba(244,63,94,.12); color:#fda4af; border:1px solid rgba(244,63,94,.35); }}
    .warn {{ background:rgba(245,158,11,.1); border:1px solid rgba(245,158,11,.35); color:#fde68a; border-radius:12px; padding:14px; margin-bottom:18px; font-size:.88rem; }}
    pre {{ background:#020617; border:1px solid #1e293b; padding:12px; border-radius:10px; overflow:auto; color:#34d399; font-size:.8rem; }}
    .row {{ display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin-top:10px; }}
    .file-row {{ display:flex; justify-content:space-between; align-items:center; padding:10px; background:#020617; border:1px solid #1e293b; border-radius:10px; margin-top:8px; gap:10px; }}
    code {{ color:#34d399; background:#020617; padding:2px 6px; border-radius:6px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="top">
      <div>
        <h1 class="title">MCForos PufferPanel Manager</h1>
        <p class="sub">লগইনকৃত অ্যাডমিন: {safe_user} ({safe_email}) • সেটআপ প্রোগ্রেস: <b id="prog">--%</b></p>
      </div>
      <div class="row" style="margin:0">
        <button class="btn" onclick="loadStatus()">স্ট্যাটাস রিফ্রেশ</button>
        <a class="btn btn-sec" href="/logout">লগআউট</a>
      </div>
    </div>

    <div class="warn">
      <strong>সতর্কতা ও স্টোরেজ নির্দেশিকা:</strong> Google Drive লাইভ PufferPanel স্টোরেজ নয়—চলমান সার্ভারের জন্য লোকাল স্টোরেজ প্রয়োজন, আর Google Drive-এ শুধুমাত্র ব্যাকআপ কপি সংরক্ষিত হয়। এছাড়া Render ও Codespaces পোর্ট ফরওয়ার্ডিং Bedrock UDP (19132) সাপোর্ট করে না।
    </div>

    <div class="grid" id="statusGrid"></div>

    <div class="card" style="margin-bottom:16px">
      <h3>সেটআপ কনফিগারেশন সারাংশ</h3>
      <p class="sub">Timezone: <code>{safe_tz}</code> • PufferPanel Port: <code>{cfg['pufferpanel_port']}</code> • Java Port: <code>{cfg['java_port']}</code> • Bedrock UDP Port: <code>{cfg['bedrock_port']}</code></p>
      <p class="sub" style="margin-top:6px">সংযুক্ত PufferPanel URL: <code>{safe_puffer_url}</code></p>
    </div>

    <div class="card" style="margin-bottom:16px">
      <h3>Google Drive ব্যাকআপ ও রিস্টোর (OAuth 2.0)</h3>
      <p class="sub">OAuth Redirect URI (Google Cloud Console-এ Web Application Client-এ এটি যোগ করুন): <code>{callback_url}</code></p>
      <div class="row">
        <a class="btn" href="/oauth/start">Google Drive কানেক্ট করুন</a>
        <button class="btn" onclick="createBackup()">এখনই Backup নিন (Drive-এ আপলোড)</button>
        <button class="btn btn-sec" onclick="loadDriveFiles()">ব্যাকআপ তালিকা দেখুন</button>
        <button class="btn btn-danger" onclick="disconnectDrive(this)">Drive ডিসকানেক্ট</button>
      </div>
      <div id="driveMsg" class="sub" style="margin-top:10px"></div>
      <div id="driveFiles"></div>
    </div>

    <div class="card" style="margin-bottom:16px">
      <h3>DuckDNS ({safe_duck}.duckdns.org)</h3>
      <p class="sub">DuckDNS শুধুমাত্র DNS রেকর্ড আপডেট করে; এটি নিজে থেকে পাবলিক সার্ভার কানেকশন তৈরি করে না।</p>
      <div class="row">
        <button class="btn" onclick="updateDuckDns()">DuckDNS IP আপডেট ও যাচাই করুন</button>
      </div>
      <div id="duckMsg" class="sub" style="margin-top:10px"></div>
    </div>

    <div class="card">
      <h3>Docker PufferPanel কমান্ড (Codespaces / Linux VPS)</h3>
      <pre id="cmdDocker">docker run -d --name pufferpanel --restart unless-stopped -p 8080:8080 -p 25565:25565 -p 19132:19132/udp -e TZ={safe_tz} -v pufferpanel-config:/etc/pufferpanel -v pufferpanel-data:/var/lib/pufferpanel pufferpanel/pufferpanel:latest</pre>
      <button class="btn btn-sec" onclick="copyText('cmdDocker', this)">কমান্ড কপি করুন</button>
    </div>
  </div>

  <script>
    function fmtBytes(b) {{
      const n = Number(b);
      if (!Number.isFinite(n) || n <= 0) return '';
      const gb = n / (1024 * 1024 * 1024);
      return gb >= 1 ? gb.toFixed(2) + ' GB' : (n / (1024 * 1024)).toFixed(1) + ' MB';
    }}

    async function loadStatus() {{
      const res = await fetch('/api/status');
      const d = await res.json();
      document.getElementById('prog').innerText = d.progress + '%';
      let driveDesc = 'অনুমোদিত নয়';
      if (d.google_drive.verified && d.google_drive.user) {{
        const u = d.google_drive.user;
        const used = fmtBytes(u.quotaUsage);
        const limit = fmtBytes(u.quotaLimit);
        const quotaTxt = (used && limit) ? (' • ব্যবহৃত: ' + used + ' / ' + limit) : '';
        driveDesc = 'সংযুক্ত: ' + (u.emailAddress || 'Verified') + quotaTxt;
      }}
      const cards = [
        {{ title: 'Render Web Manager', ok: d.render_web.verified, desc: 'HTTP/HTTPS পোর্ট সচল (Low RAM)' }},
        {{ title: 'PufferPanel', ok: d.pufferpanel.verified, desc: d.pufferpanel.detail }},
        {{ title: 'DuckDNS (' + d.duckdns.domain + ')', ok: d.duckdns.verified, desc: d.duckdns.ip ? 'IP: ' + d.duckdns.ip : 'DNS যাচাই হয়নি' }},
        {{ title: 'Minecraft Java (' + d.minecraft_java.port + ')', ok: d.minecraft_java.verified, desc: d.minecraft_java.verified ? 'TCP পোর্ট সচল' : 'যাচাই হয়নি / বন্ধ' }},
        {{ title: 'Minecraft Bedrock (' + d.minecraft_bedrock.port + '/UDP)', ok: d.minecraft_bedrock.verified, desc: d.minecraft_bedrock.note }},
        {{ title: 'Google Drive Backup', ok: d.google_drive.verified, desc: driveDesc }}
      ];
      const grid = document.getElementById('statusGrid');
      grid.replaceChildren();
      cards.forEach(c => {{
        const card = document.createElement('div');
        card.className = 'card';
        const pill = document.createElement('span');
        pill.className = 'pill ' + (c.ok ? 'ok' : 'off');
        pill.textContent = c.ok ? 'সংযুক্ত ও যাচাইকৃত' : 'যাচাই করা হয়নি';
        const h4 = document.createElement('h4');
        h4.style.margin = '0 0 6px';
        h4.textContent = c.title;
        const desc = document.createElement('div');
        desc.className = 'sub';
        desc.textContent = c.desc;
        card.append(pill, h4, desc);
        grid.appendChild(card);
      }});
    }}

    async function loadDriveFiles() {{
      const msg = document.getElementById('driveMsg');
      const list = document.getElementById('driveFiles');
      msg.innerText = 'Google Drive থেকে তালিকা লোড হচ্ছে...';
      const res = await fetch('/api/drive/files');
      const d = await res.json();
      if (!d.ok) {{ msg.innerText = d.error || 'ব্যর্থ হয়েছে'; return; }}
      msg.innerText = 'মোট ব্যাকআপ ফাইল: ' + d.files.length;
      list.replaceChildren();
      d.files.forEach(f => {{
        const row = document.createElement('div');
        row.className = 'file-row';
        const info = document.createElement('div');
        const b = document.createElement('b');
        b.textContent = f.name || 'backup.tar.gz';
        const br = document.createElement('br');
        const sub = document.createElement('span');
        sub.className = 'sub';
        sub.textContent = f.modifiedTime || '';
        info.append(b, br, sub);
        const btn = document.createElement('button');
        btn.className = 'btn btn-sec';
        btn.textContent = 'Restore করুন';
        btn.addEventListener('click', () => restoreBackup(f.id, f.name, btn));
        row.append(info, btn);
        list.appendChild(row);
      }});
    }}

    async function createBackup() {{
      const msg = document.getElementById('driveMsg');
      msg.innerText = 'ব্যাকআপ তৈরি করে Google Drive-এ আপলোড হচ্ছে...';
      const res = await fetch('/api/drive/backup', {{ method: 'POST' }});
      const d = await res.json();
      msg.innerText = d.ok ? ('ব্যাকআপ সফল: ' + d.file.name) : (d.error || 'ব্যর্থ হয়েছে');
      if (d.ok) loadDriveFiles();
    }}

    async function restoreBackup(id, name, btn) {{
      if (btn && btn.dataset.armed !== '1') {{
        btn.dataset.armed = '1';
        btn.textContent = 'নিশ্চিত Restore?';
        btn.className = 'btn btn-danger';
        setTimeout(() => {{
          if (btn.dataset.armed === '1') {{
            btn.dataset.armed = '0';
            btn.textContent = 'Restore করুন';
            btn.className = 'btn btn-sec';
          }}
        }}, 4000);
        return;
      }}
      if (btn) {{ btn.dataset.armed = '0'; btn.textContent = 'Restore করুন'; btn.className = 'btn btn-sec'; }}
      const msg = document.getElementById('driveMsg');
      msg.innerText = name + ' রিস্টোর হচ্ছে...';
      const res = await fetch('/api/drive/restore', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify({{ file_id: id }})
      }});
      const d = await res.json();
      msg.innerText = d.ok ? d.message : (d.error || 'ব্যর্থ হয়েছে');
    }}

    async function disconnectDrive(btn) {{
      if (btn && btn.dataset.armed !== '1') {{
        btn.dataset.armed = '1';
        btn.textContent = 'নিশ্চিত ডিসকানেক্ট?';
        setTimeout(() => {{
          if (btn.dataset.armed === '1') {{
            btn.dataset.armed = '0';
            btn.textContent = 'Drive ডিসকানেক্ট';
          }}
        }}, 4000);
        return;
      }}
      if (btn) {{ btn.dataset.armed = '0'; btn.textContent = 'Drive ডিসকানেক্ট'; }}
      await fetch('/oauth/disconnect', {{ method: 'POST' }});
      document.getElementById('driveFiles').replaceChildren();
      loadStatus();
    }}

    async function updateDuckDns() {{
      const msg = document.getElementById('duckMsg');
      msg.innerText = 'আপডেট হচ্ছে...';
      const res = await fetch('/api/duckdns/update', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json' }}, body: '{{}}' }});
      const d = await res.json();
      msg.innerText = d.ok ? 'DuckDNS আপডেট সফল (OK)' : (d.error || ('ব্যর্থ: ' + d.response));
      loadStatus();
    }}

    function copyText(id, btn) {{
      navigator.clipboard.writeText(document.getElementById(id).innerText);
      const old = btn.innerText;
      btn.innerText = 'কপি হয়েছে!';
      setTimeout(() => btn.innerText = old, 1500);
    }}

    loadStatus();
  </script>
</body>
</html>"""
    return Response(html, mimetype="text/html; charset=utf-8")


if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    app.run(host=host, port=port)

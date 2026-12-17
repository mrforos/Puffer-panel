import json
import os
from flask import Flask, Response, jsonify

app = Flask(__name__)

HTML = """<!doctype html>
<html lang="bn">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>MCForos PufferPanel Manager</title>
  <style>
    body{margin:0;background:#030712;color:#f1f5f9;font-family:system-ui,sans-serif;padding:24px}
    .wrap{max-width:860px;margin:auto}
    .card{background:#0b0f19;border:1px solid #1e293b;border-radius:14px;padding:18px;margin-top:16px}
    .ok{color:#34d399;font-weight:700}
    .warn{color:#fde68a;background:rgba(245,158,11,.1);border:1px solid rgba(245,158,11,.35);border-radius:12px;padding:14px;margin-top:16px}
    pre{background:#020617;border:1px solid #1e293b;padding:12px;border-radius:8px;overflow:auto;color:#34d399}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>MCForos PufferPanel Manager</h1>
    <div class="card"><span class="ok">Render Web Server: Active (Port 5000)</span></div>
    <div class="warn">Render শুধুমাত্র ওয়েব ড্যাশবোর্ড হোস্ট করে। PufferPanel ও Minecraft সার্ভার চালাতে Termux, Codespaces বা Linux VPS ব্যবহার করুন।</div>
    <div class="card">
      <b>Termux অটো সেটআপ কমান্ড:</b>
      <pre>pkg install -y python curl &amp;&amp; curl -sSL https://raw.githubusercontent.com/mrforos/Puffer-panel/main/python.py -o python.py &amp;&amp; python3 python.py --auto</pre>
    </div>
    <div class="card">
      <b>Docker PufferPanel কমান্ড (Web 8080 + Java 25565 + Bedrock 19132):</b>
      <pre>docker run -d --name pufferpanel --restart unless-stopped -p 8080:8080 -p 25565:25565 -p 19132:19132/udp -v pufferpanel-config:/etc/pufferpanel -v pufferpanel-data:/var/lib/pufferpanel pufferpanel/pufferpanel:latest</pre>
    </div>
  </div>
</body>
</html>"""

@app.route("/", methods=["GET", "HEAD"])
def home():
    return Response(HTML, mimetype="text/html; charset=utf-8")

@app.route("/health", methods=["GET", "HEAD"])
def health():
    return jsonify({
        "status": "ok",
        "service": "mcforos-pufferpanel-manager",
        "duckdns_token_configured": bool(os.environ.get("DUCKDNS_TOKEN")),
    })

if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    app.run(host=host, port=port)

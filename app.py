"""
Tek dosya kişisel müzik sunucusu (Flask).
Kullanım:
  (Windows) set APP_USER=kerem && set APP_PASS=secret && python app.py
  (Linux/Mac) export APP_USER=kerem && export APP_PASS=secret && python app.py

Bağlanmak için: http://<bilgisayar_ip>:5000
"""
from flask import Flask, request, redirect, url_for, send_from_directory, session, abort, Response
import os, io, base64, html
from werkzeug.security import check_password_hash, generate_password_hash
import yt_dlp
from mutagen.id3 import ID3, APIC
from mutagen.mp3 import MP3
import pathlib
import socket

app = Flask(__name__)
app.secret_key = os.environ.get("APP_SECRET_KEY", os.urandom(24))

# Ayarlar
MUSIC_DIR = "music"
os.makedirs(MUSIC_DIR, exist_ok=True)

HIDDEN_FILE = os.path.join(MUSIC_DIR, ".hidden_songs.txt")
FAVORITE_FILE = os.path.join(MUSIC_DIR, ".favorite_songs.txt")
for f in (HIDDEN_FILE, FAVORITE_FILE):
    if not os.path.exists(f):
        open(f, "w", encoding="utf-8").close()

# Basit kullanıcı yönetimi: env değişkenleri ile ayarla
# APP_USER, APP_PASS (plain). Prod için parola hash sakla; burada kullanım kolaylığı için plain kabul ediliyor.
APP_USER = os.environ.get("APP_USER", "user")
APP_PASS = os.environ.get("APP_PASS", "pass")  # local kullanım için; çalıştırmadan önce değiştir

def read_list(path):
    with open(path, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]

def write_list(path, items):
    with open(path, "w", encoding="utf-8") as f:
        for it in items:
            f.write(it + "\n")

def get_cover_b64(path):
    try:
        tags = ID3(path)
        for v in tags.values():
            if isinstance(v, APIC):
                return base64.b64encode(v.data).decode("utf-8")
    except:
        pass
    return None

def download_song(query):
    """YouTube'dan indir; eğer benzer dosya varsa indirme."""
    existing = os.listdir(MUSIC_DIR)
    lq = query.lower()
    for f in existing:
        if lq in f.lower():
            return False, "Bu şarkıya benzeyen dosya zaten var."
    ydl_opts = {
        'format': 'bestaudio/best',
        'noplaylist': True,
        'outtmpl': os.path.join(MUSIC_DIR, '%(title)s.%(ext)s'),
        'quiet': True,
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192'
        }],
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([f"ytsearch:{query}"])
        return True, "Şarkı yüklendi."
    except Exception as e:
        return False, "Bulunamadı veya yüklenemedi."

# --- Authentication helpers ---
def logged_in():
    return session.get("logged_in", False) and session.get("user") == APP_USER

def require_login(func):
    def wrapper(*args, **kwargs):
        if not logged_in():
            return redirect(url_for("login", next=request.path))
        return func(*args, **kwargs)
    wrapper.__name__ = func.__name__
    return wrapper

@app.route("/login", methods=["GET", "POST"])
def login():
    msg = ""
    if request.method == "POST":
        u = request.form.get("username","")
        p = request.form.get("password","")
        if u == APP_USER and p == APP_PASS:
            session["logged_in"] = True
            session["user"] = u
            nxt = request.args.get("next") or url_for("index")
            return redirect(nxt)
        else:
            msg = "Kullanıcı adı veya parola yanlış."
    return f"""
    <html><head><meta charset="utf-8"><title>Giriş</title>
    <style>body{{font-family:Arial;background:#0b1220;color:#fff;display:flex;align-items:center;justify-content:center;height:100vh}}
    .box{{background:#0f1724;padding:24px;border-radius:8px;width:320px}}input{{width:100%;padding:10px;margin:8px 0;border-radius:6px;border:0}}button{{padding:10px;border-radius:6px;border:0;background:#4c88ff;color:#fff;width:100%}}</style>
    </head><body>
    <div class="box"><h3>Giriş</h3>
    <form method="POST">
      <input name="username" placeholder="Kullanıcı" required><input name="password" placeholder="Parola" type="password" required>
      <div style="color:#ffcc00;margin-bottom:8px">{html.escape(msg)}</div>
      <button type="submit">Giriş</button>
    </form>
    <div style="font-size:12px;margin-top:8px;color:#9aa4b2">Not: Bu sunucu sadece kişisel kullanım içindir.</div>
    </div>
    </body></html>
    """

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# --- Main interface ---
@app.route("/", methods=["GET", "POST"])
@require_login
def index():
    message = ""
    hidden = read_list(HIDDEN_FILE)
    favorites = read_list(FAVORITE_FILE)

    if request.method == "POST":
        # yükle
        if "search" in request.form:
            q = request.form["search"].strip()
            if q:
                ok, msg = download_song(q)
                message = msg
            return redirect(url_for("index"))
        # gizle
        if "hide" in request.form:
            s = request.form["hide"]
            if s not in hidden: hidden.append(s); write_list(HIDDEN_FILE, hidden)
            return redirect(url_for("index"))
        # geri getir
        if "unhide" in request.form:
            s = request.form["unhide"]
            if s in hidden: hidden.remove(s); write_list(HIDDEN_FILE, hidden)
            return redirect(url_for("index"))
        # sil
        if "delete" in request.form:
            s = request.form["delete"]
            p = os.path.join(MUSIC_DIR, s)
            try:
                if os.path.exists(p): os.remove(p)
            except: pass
            if s in hidden: hidden.remove(s)
            if s in favorites: favorites.remove(s)
            write_list(HIDDEN_FILE, hidden); write_list(FAVORITE_FILE, favorites)
            return redirect(url_for("index"))
        # favori
        if "favorite" in request.form:
            s = request.form["favorite"]
            if s in favorites: favorites.remove(s)
            else: favorites.append(s)
            write_list(FAVORITE_FILE, favorites)
            return redirect(url_for("index"))

    # dosyalar
    all_files = [f for f in os.listdir(MUSIC_DIR) if not f.startswith(".")]
    visible = [f for f in all_files if f not in hidden]

    # HTML çıktı
    list_html = ""
    for s in visible:
        safe = html.escape(s)
        cover = get_cover_b64(os.path.join(MUSIC_DIR, s))
        img = f'<img src="data:image/jpeg;base64,{cover}" style="width:72px;height:72px;border-radius:8px;margin-right:12px">' if cover else ''
        fav = "★" if s in favorites else "☆"
        list_html += f'''
        <li style="display:flex;gap:12px;align-items:center;padding:12px;border-radius:8px;background:rgba(255,255,255,0.02);margin-bottom:10px">
          {img}
          <div style="flex:1">
            <div style="font-weight:700">{safe} <form method="POST" style="display:inline"><button name="favorite" value="{safe}" style="background:none;border:0;color:#ffd700;font-size:1.1rem">{fav}</button></form></div>
            <audio controls style="width:100%;margin-top:8px">
              <source src="{url_for('stream', filename=safe)}" type="audio/mpeg">
              Tarayıcınız audio etiketini desteklemiyor.
            </audio>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px">
            <form method="POST"><button name="hide" value="{safe}" style="padding:6px;border-radius:6px;border:0;background:#4c88ff;color:#fff">Gizle</button></form>
            <form method="POST"><button name="delete" value="{safe}" style="padding:6px;border-radius:6px;border:0;background:#ff4c4c;color:#fff">Sil</button></form>
          </div>
        </li>
        '''

    hidden_html = ""
    for s in read_list(HIDDEN_FILE):
        safe = html.escape(s)
        hidden_html += f'''
        <li style="display:flex;justify-content:space-between;padding:8px;border-radius:6px;background:rgba(255,255,255,0.01);margin-bottom:6px">
          {safe}
          <div>
            <form method="POST" style="display:inline"><button name="unhide" value="{safe}">Geri Getir</button></form>
            <form method="POST" style="display:inline"><button name="delete" value="{safe}">Sil</button></form>
          </div>
        </li>
        '''

    return f"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kişisel Müzik Sunucum</title>
<style>
body{{margin:0;font-family:Arial;background:linear-gradient(180deg,#0b1220,#0f1724);color:#e6eef6}}
.header{{padding:18px;text-align:center}}
.container{{max-width:980px;margin:18px auto;padding:16px}}
.search{{display:flex;gap:8px;justify-content:center;margin-bottom:16px}}
input[type=text]{{flex:0 0 60%;padding:10px;border-radius:8px;border:0;background:#071225;color:#fff}}
button{{cursor:pointer;padding:8px 12px;border-radius:8px;border:0}}
.grid{{display:grid;grid-template-columns:1fr 320px;gap:16px}}
.panel{{background:rgba(255,255,255,0.03);padding:12px;border-radius:10px}}
.muted{{color:#9aa4b2;font-size:0.95rem}}
ul{{list-style:none;padding:0;margin:0}}
@media(max-width:880px){{.grid{{grid-template-columns:1fr}}}}
.logout{{position:fixed;top:12px;right:12px}}
</style></head><body>
<div class="logout"><form action="/logout" method="get"><button style="padding:8px;border-radius:8px;background:#ff6b6b;color:#fff;border:0">Çıkış</button></form></div>
<header class="header"><h1>🎵 Kişisel Müzük Sunucum</h1></header>
<div class="container">
  <form method="POST" class="search" style="width:100%"><input name="search" placeholder="Şarkı ara (sanatçı + şarkı)"><button type="submit" style="background:#4c88ff;color:#fff">Yükle</button></form>
  <div class="grid">
    <main class="panel">
      <div class="muted">Arşiv (★ = favori)</div>
      <ul style="margin-top:12px">
        {list_html if list_html else '<li class="muted">Arşivde şarkı yok.</li>'}
      </ul>
    </main>
    <aside class="panel">
      <h3>Gizlenenler</h3>
      <div class="muted">Buradan geri getirebilirsin.</div>
      <ul style="margin-top:12px">
        {hidden_html if hidden_html else '<li class="muted">Gizlenmiş şarkı yok.</li>'}
      </ul>
    </aside>
  </div>
</div>
</body></html>"""

# --- stream endpoint: dosyayı parça parça gönderir (indirmeye karşı sadece inline header) ---
@app.route("/stream/<path:filename>")
@require_login
def stream(filename):
    # güvenlik: sadece MUSIC_DIR içinden
    safe_name = os.path.basename(filename)
    path = os.path.join(MUSIC_DIR, safe_name)
    if not os.path.exists(path):
        return "Dosya yok", 404

    def generate():
        with open(path, "rb") as f:
            while True:
                chunk = f.read(64*1024)
                if not chunk:
                    break
                yield chunk

    headers = {
        "Content-Disposition": f'inline; filename="{safe_name}"',
        "X-Content-Type-Options": "nosniff",
    }
    # Mimetype mp3; tarayıcı audio etiketi ile çalacak
    return Response(generate(), headers=headers, mimetype="audio/mpeg")

# Güvenlik: doğrudan dosya indirme route'u yok (send_from_directory kullanmıyoruz).
# Sadece stream endpoint var. (Bu, indirmeyi tamamen engellemez; ama dosya erişimini oturum
# dışı kişilerden korur ve tarayıcıya inline olarak sunar.)

# Yardımcı: yerel IP bul (kullanıcıya söylemek için)
def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "127.0.0.1"

if __name__ == "__main__":
    host = "0.0.0.0"   # ağdaki başka cihazlardan bağlanabilmek için
    port = int(os.environ.get("PORT", 5000))
    print("Sunucu başlatılıyor...")
    print(f"Bilgisayar IP (LAN): {get_local_ip()}  — telefondan bağlan: http://<IP>:{port}")
    print("Kullanıcı:", APP_USER)
    app.run(host=host, port=port, debug=False)

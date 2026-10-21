"""RinganTube v1.1 - klien YouTube super ringan untuk Windows.

Memakai Microsoft Edge WebView2 (sudah terpasang di Windows 10/11)
lewat pywebview, jadi tidak membawa mesin browser sendiri.

Fitur: mini player, selalu di atas, batas kualitas video, sembunyikan
Shorts, buka link dari clipboard, dan mode hemat RAM.
"""

import ctypes
import json
import os
import sys
from functools import partial
from pathlib import Path
from urllib.parse import urlparse

import webview
from webview.menu import Menu, MenuAction, MenuSeparator

APP_NAME = "RinganTube"
HOME_URL = "https://www.youtube.com/"
ALLOWED_HOSTS = ("youtube.com", "youtu.be")

CONFIG_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
CONFIG_FILE = CONFIG_DIR / "config.json"
PROFILE_DIR = CONFIG_DIR / "profile"  # login & cookie tersimpan di sini

DEFAULTS = {
    "width": 1100,
    "height": 700,
    "x": None,
    "y": None,
    "low_ram": True,       # flag hemat RAM untuk WebView2 (berlaku saat start)
    "quality": "auto",     # auto / tiny / small / medium / large / hd720
    "hide_shorts": False,
    "on_top": False,
}

QUALITIES = [
    ("Otomatis", "auto"),
    ("144p", "tiny"),
    ("240p", "small"),
    ("360p", "medium"),
    ("480p", "large"),
    ("720p", "hd720"),
]

MINI_SIZE = (480, 290)

# Flag Chromium/WebView2 untuk menekan pemakaian memori.
LOW_RAM_ARGS = [
    "--disable-extensions",
    "--disable-background-networking",
    "--disable-sync",
    "--disable-component-update",
    "--disable-default-apps",
    "--disable-breakpad",
    "--no-first-run",
    "--disable-features=Translate,MediaRouter,OptimizationHints",
    "--renderer-process-limit=2",
    "--js-flags=--max-old-space-size=256",
    "--enable-low-end-device-mode",
]

# JS yang disuntikkan ke halaman YouTube (aman dijalankan berulang).
BOOTSTRAP_JS = r"""
(function () {
  try {
    if (location.hostname.indexOf('youtube.com') < 0) return;
    if (!window.__rt) {
      window.__rt = true;
      window.__rtApply = function () {
        var c = window.__rtCfg || {};
        var st = document.getElementById('rt-style');
        if (!st) {
          st = document.createElement('style');
          st.id = 'rt-style';
          document.documentElement.appendChild(st);
        }
        st.textContent = c.hide ? [
          'ytd-reel-shelf-renderer',
          'ytd-rich-shelf-renderer[is-shorts]',
          'ytd-rich-section-renderer:has(ytd-rich-shelf-renderer[is-shorts])',
          'ytd-guide-entry-renderer:has(a[title="Shorts"])',
          'ytd-mini-guide-entry-renderer[aria-label="Shorts"]'
        ].join(',') + '{display:none !important}' : '';
        if (c.q && c.q !== 'auto') {
          var p = document.getElementById('movie_player');
          if (p && p.setPlaybackQualityRange) {
            try { p.setPlaybackQualityRange(c.q, c.q); } catch (e) {}
            try { p.setPlaybackQuality && p.setPlaybackQuality(c.q); } catch (e) {}
          }
        }
      };
      document.addEventListener('yt-navigate-finish', function () {
        setTimeout(window.__rtApply, 1500);
      });
      document.addEventListener('keydown', function (e) {
        try {
          if (e.key === 'F11') { e.preventDefault(); pywebview.api.fullscreen(); }
          else if (e.ctrlKey && (e.key === 'm' || e.key === 'M')) {
            e.preventDefault(); pywebview.api.mini();
          }
        } catch (err) {}
      }, true);
    }
  } catch (e) {}
})();
"""


def load_config() -> dict:
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        return {**DEFAULTS, **data}
    except (OSError, ValueError):
        return dict(DEFAULTS)


def write_config(cfg: dict) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(cfg), encoding="utf-8")
    except OSError:
        pass  # gagal menyimpan pengaturan tidak boleh membuat app crash


def is_youtube_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    return any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS)


def start_url() -> str:
    """Jika dijalankan dengan argumen link YouTube, buka link itu."""
    if len(sys.argv) > 1 and is_youtube_url(sys.argv[1]):
        return sys.argv[1]
    return HOME_URL


def read_clipboard() -> str:
    """Baca teks clipboard Windows tanpa library tambahan."""
    if os.name != "nt":
        return ""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.GetClipboardData.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    cf_unicodetext = 13
    if not user32.OpenClipboard(None):
        return ""
    try:
        handle = user32.GetClipboardData(cf_unicodetext)
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def main() -> None:
    cfg = load_config()

    if cfg["low_ram"]:
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = " ".join(LOW_RAM_ARGS)

    window = webview.create_window(
        APP_NAME,
        start_url(),
        width=cfg["width"],
        height=cfg["height"],
        x=cfg["x"],
        y=cfg["y"],
        min_size=(320, 220),
        on_top=cfg["on_top"],
        text_select=True,
    )

    mini_state = {"on": False, "prev": None}

    def notify(text: str) -> None:
        window.evaluate_js("alert(%s)" % json.dumps(text))

    def apply_settings() -> None:
        payload = json.dumps({"hide": cfg["hide_shorts"], "q": cfg["quality"]})
        window.evaluate_js(
            BOOTSTRAP_JS + "window.__rtCfg=%s;window.__rtApply&&window.__rtApply();" % payload
        )

    # ---- Navigasi ----
    def go_home():
        window.load_url(HOME_URL)

    def go_back():
        window.evaluate_js("history.back()")

    def go_forward():
        window.evaluate_js("history.forward()")

    def reload_page():
        window.evaluate_js("location.reload()")

    def fullscreen():
        window.toggle_fullscreen()

    def open_clipboard_link():
        text = read_clipboard().strip()
        if is_youtube_url(text):
            window.load_url(text)
        else:
            notify("Clipboard tidak berisi link YouTube.")

    # ---- Tampilan ----
    def mini():
        if not mini_state["on"]:
            mini_state["prev"] = (int(window.width), int(window.height))
            window.resize(*MINI_SIZE)
            window.on_top = True
            mini_state["on"] = True
        else:
            w, h = mini_state["prev"] or (cfg["width"], cfg["height"])
            window.resize(w, h)
            window.on_top = cfg["on_top"]
            mini_state["on"] = False

    def toggle_on_top():
        cfg["on_top"] = not cfg["on_top"]
        window.on_top = cfg["on_top"]
        write_config(cfg)

    def toggle_shorts():
        cfg["hide_shorts"] = not cfg["hide_shorts"]
        write_config(cfg)
        apply_settings()

    def set_quality(value: str):
        cfg["quality"] = value
        write_config(cfg)
        apply_settings()
        if value != "auto":
            notify("Batas kualitas diterapkan ke video berikutnya. Jika video sedang "
                   "diputar dan belum berubah, muat ulang halaman.")

    def toggle_low_ram():
        cfg["low_ram"] = not cfg["low_ram"]
        write_config(cfg)
        status = "DINYALAKAN" if cfg["low_ram"] else "DIMATIKAN"
        notify("Mode hemat RAM %s. Tutup lalu buka lagi aplikasi agar berlaku." % status)

    window.expose(fullscreen, mini)

    menu = [
        Menu(
            "Navigasi",
            [
                MenuAction("Beranda", go_home),
                MenuAction("Kembali", go_back),
                MenuAction("Maju", go_forward),
                MenuAction("Muat ulang", reload_page),
                MenuSeparator(),
                MenuAction("Buka link dari clipboard", open_clipboard_link),
            ],
        ),
        Menu(
            "Tampilan",
            [
                MenuAction("Layar penuh (F11)", fullscreen),
                MenuAction("Mini player (Ctrl+M)", mini),
                MenuAction("Selalu di atas (nyala/mati)", toggle_on_top),
                MenuSeparator(),
                MenuAction("Sembunyikan Shorts (nyala/mati)", toggle_shorts),
                Menu(
                    "Batas kualitas video",
                    [MenuAction(label, partial(set_quality, value)) for label, value in QUALITIES],
                ),
            ],
        ),
        Menu(
            "Performa",
            [MenuAction("Mode hemat RAM (nyala/mati, perlu restart)", toggle_low_ram)],
        ),
    ]

    def on_closing():
        if mini_state["on"] and mini_state["prev"]:
            cfg["width"], cfg["height"] = mini_state["prev"]
        else:
            cfg["width"], cfg["height"] = int(window.width), int(window.height)
        cfg["x"] = getattr(window, "x", None)
        cfg["y"] = getattr(window, "y", None)
        write_config(cfg)

    window.events.loaded += apply_settings
    window.events.closing += on_closing

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    webview.start(menu=menu, private_mode=False, storage_path=str(PROFILE_DIR))


if __name__ == "__main__":
    main()

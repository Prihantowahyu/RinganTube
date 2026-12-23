"""RinganTube - Klien YouTube Super Ringan, Cepat, dan Bersih untuk Windows.

Memakai Microsoft Edge WebView2 (bawaan Windows 10/11) lewat pywebview.
Tidak menyertakan mesin browser terpisah, hemat RAM dan efisien CPU.

Fitur Unggulan v2.0:
- 🚀 Performa Cepat: Akselerasi GPU penuh, zero-copy, memory management stabil.
- 🛡️ Anti-Adblock Bypass: Smooth fast-forwarding & pembersih popup dialog otomatis.
- 🎧 Mode Hanya Audio (Audio-Only Mode): Matikan render video untuk hemat RAM & baterai.
- 📌 Snap to Corner Mini Player (Ctrl+M): Menempel rapi di pojok kanan bawah desktop.
- ⏰ Sleep Timer (Timer Tidur): Matikan pemutaran otomatis (15m, 30m, 45m, 1j, 2j).
- 🚀 Start on Windows Boot: Opsi berjalan otomatis saat PC dinyalakan.
- 📌 System Tray Permanen: Kontrol putar, bisu, clipboard, dan minimize ke taskbar tray.
- 📋 Centang Native Windows (✓): Sinkronisasi real-time status menu.
"""

import ctypes
import json
import os
import shutil
import sys
import threading
import time
import urllib.request
import webbrowser
import winreg
from functools import partial
from pathlib import Path
from urllib.parse import urlparse

import webview
from webview.menu import Menu, MenuAction, MenuSeparator

APP_NAME = "RinganTube"
APP_VERSION = "2.4.0"
REPO = "Prihantowahyu/RinganTube"
HOME_URL = "https://www.youtube.com/"
MOBILE_URL = "https://m.youtube.com/"
ALLOWED_HOSTS = ("youtube.com", "youtu.be")

CONFIG_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
CONFIG_FILE = CONFIG_DIR / "config.json"
PROFILE_DIR = CONFIG_DIR / "profile"

REG_RUN_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"

DEFAULTS = {
    "width": 1100,
    "height": 700,
    "x": None,
    "y": None,
    "low_ram": True,           # Mode hemat RAM seimbang
    "fast_mode": True,         # Mode cepat: bersihkan bloat & bypass iklan
    "audio_only": False,       # Mode hanya audio (matikan video canvas/rendering)
    "quality": "auto",         # auto / tiny / small / medium / large / hd720
    "hide_shorts": False,
    "force_h264": False,       # Tolak VP9/AV1 agar YouTube mengirim H.264
    "potato": False,           # Mode PC Kentang: kurangi efek visual
    "resume": False,           # Lanjutkan video terakhir saat dibuka
    "last_url": "",
    "on_top": False,
    "minimize_to_tray": True,  # Sembunyikan ke tray saat diminimize
    "close_to_tray": False,    # Sembunyikan ke tray saat tombol X ditekan
    "autostart": False,        # Jalankan otomatis saat Windows dinyalakan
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

# Flag Chromium/WebView2 seimbang: GPU aktif, zero-copy, tanpa pembatas koneksi.
LOW_RAM_ARGS = [
    "--disable-extensions",
    "--disable-sync",
    "--disable-component-update",
    "--disable-default-apps",
    "--disable-breakpad",
    "--no-first-run",
    "--disable-features=Translate,MediaRouter",
    "--enable-gpu-rasterization",
    "--enable-zero-copy",
    "--renderer-process-limit=4",
    "--js-flags=--max-old-space-size=512",
]

BOOTSTRAP_JS = r"""
(function () {
  try {
    if (location.hostname.indexOf('youtube.com') < 0) return;
    if (window.__rtInitialized) return;
    window.__rtInitialized = true;

    // 1. Terapkan CSS Dinamis
    window.__rtApply = function () {
      try {
        var c = window.__rtCfg || {};
        var st = document.getElementById('rt-style');
        if (!st) {
          st = document.createElement('style');
          st.id = 'rt-style';
          (document.head || document.documentElement).appendChild(st);
        }
        var rules = [];

        // Proteksi popup Adblock YouTube
        rules.push(
          'ytd-enforcement-message-view-model{display:none !important}',
          'tp-yt-paper-dialog:has(ytd-enforcement-message-view-model){display:none !important}',
          'tp-yt-iron-overlay-backdrop{display:none !important}'
        );

        if (c.hide) {
          rules.push(
            'ytd-reel-shelf-renderer{display:none !important}',
            'ytd-rich-shelf-renderer[is-shorts]{display:none !important}',
            'ytd-rich-section-renderer:has(ytd-rich-shelf-renderer[is-shorts]){display:none !important}',
            'ytd-guide-entry-renderer:has(a[title="Shorts"]){display:none !important}',
            'ytd-mini-guide-entry-renderer[aria-label="Shorts"]{display:none !important}'
          );
        }

        if (c.fast) {
          rules.push(
            '#masthead-ad{display:none !important}',
            'ytd-ad-slot-renderer{display:none !important}',
            'ytd-in-feed-ad-layout-renderer{display:none !important}',
            'ytd-banner-promo-renderer{display:none !important}',
            'ytd-statement-banner-renderer{display:none !important}',
            '.ytd-merch-shelf-renderer{display:none !important}',
            '#player-ads{display:none !important}',
            '.ytp-ad-module{display:none !important}',
            '.ytp-ad-overlay-container{display:none !important}'
          );
        }

        if (c.potato) {
          rules.push(
            '*{animation:none !important; transition:none !important; backdrop-filter:none !important; box-shadow:none !important}',
            '#cinematics, #cinematics-container{display:none !important}',
            'ytd-comments#comments{display:none !important}',
            'ytd-video-preview, #video-preview, ytd-moving-thumbnail-renderer{display:none !important}'
          );
        }

        // Mode Hanya Audio (Sembunyikan visual video player untuk menghemat daya & RAM secara masif)
        if (c.audio_only) {
          rules.push(
            'video{visibility:hidden !important; opacity:0 !important}',
            '.html5-video-player{background-color:#0f0f0f !important}'
          );
        }

        st.textContent = rules.join('\n');

        // Atur kualitas video
        if (c.q && c.q !== 'auto') {
          var p = document.getElementById('movie_player');
          if (p) {
            try { if (p.setPlaybackQualityRange) p.setPlaybackQualityRange(c.q, c.q); } catch (e) {}
            try { if (p.setPlaybackQuality) p.setPlaybackQuality(c.q); } catch (e) {}
          }
        }
      } catch (err) {}
    };

    // 2. Mesin Bypass Iklan & Anti-Adblock Cerdas
    function bypassAdblockWall() {
      var c = window.__rtCfg || {};
      if (!c.fast) return;

      try {
        // A. Hapus dialog "Ad blockers are not allowed"
        var popup = document.querySelector('ytd-enforcement-message-view-model');
        if (popup) {
          var dialog = popup.closest('tp-yt-paper-dialog') || popup;
          try { dialog.remove(); } catch (e) {}
          var backdrops = document.querySelectorAll('tp-yt-iron-overlay-backdrop');
          backdrops.forEach(function (b) { try { b.remove(); } catch (e) {} });

          try { document.body.style.setProperty('overflow-y', 'auto', 'important'); } catch (e) {}

          var vid = document.querySelector('video');
          if (vid && vid.paused) {
            vid.play().catch(function () {});
          }
        }

        // B. Skip iklan tombol
        var skipBtn = document.querySelector('.ytp-ad-skip-button, .ytp-ad-skip-button-modern, .ytp-skip-ad-button');
        if (skipBtn) {
          try { skipBtn.click(); } catch (e) {}
        }

        // C. Fast-Forward video iklan
        var adElement = document.querySelector('.ad-showing, .ad-interrupting');
        var video = document.querySelector('video');
        if (adElement && video) {
          // Simpan pilihan pengguna sekali saja, sebelum diubah
          if (!window.__rtSaved) {
            window.__rtSaved = { muted: video.muted, rate: video.playbackRate };
          }
          video.muted = true;
          if (video.playbackRate < 16) {
            video.playbackRate = 16;
          }
          if (!isNaN(video.duration) && video.duration > 0) {
            if (video.duration - video.currentTime > 0.5) {
              video.currentTime = video.duration - 0.1;
            }
          }
        } else if (video && window.__rtSaved) {
          video.muted = window.__rtSaved.muted;
          video.playbackRate = window.__rtSaved.rate;
          window.__rtSaved = null;
        }
      } catch (e) {}
    }

    setInterval(bypassAdblockWall, 250);

    document.addEventListener('yt-navigate-finish', function () {
      setTimeout(window.__rtApply, 600);
    });

    document.addEventListener('keydown', function (e) {
      try {
        var t = e.target, v = document.querySelector('video');
        var typing = t && (t.isContentEditable || /INPUT|TEXTAREA/.test(t.tagName));
        if (v && !typing && !e.ctrlKey && !e.altKey && '[]\\'.indexOf(e.key) >= 0) {
          e.preventDefault();
          v.playbackRate = e.key === '\\' ? 1 :
            Math.min(3, Math.max(0.25, v.playbackRate + (e.key === ']' ? 0.25 : -0.25)));
        } else if (e.key === 'F11') {
          e.preventDefault();
          pywebview.api.fullscreen();
        } else if (e.ctrlKey && (e.key === 'm' || e.key === 'M')) {
          e.preventDefault();
          pywebview.api.mini();
        }
      } catch (err) {}
    }, true);

  } catch (e) {}
})();
"""

# Harus berjalan sebelum skrip YouTube, saat dokumen baru dibuat
H264_JS = r"""
(function () {
  if (!/(^|\.)youtube\.com$/.test(location.hostname)) return;
  var blocked = /vp8|vp9|vp09|av01/i;
  if (window.MediaSource) {
    var supported = MediaSource.isTypeSupported.bind(MediaSource);
    MediaSource.isTypeSupported = function (t) {
      return blocked.test(t) ? false : supported(t);
    };
  }
  var canPlay = HTMLMediaElement.prototype.canPlayType;
  HTMLMediaElement.prototype.canPlayType = function (t) {
    return blocked.test(t) ? '' : canPlay.call(this, t);
  };
})();
"""

GLOBAL_TRAY_ICON = None
GLOBAL_TRAY_CONTAINER = None
SLEEP_TIMER_THREAD = None
SLEEP_TIMER_CANCEL = threading.Event()


def is_autostart_enabled() -> bool:
    """Periksa apakah RinganTube terdaftar di startup registry Windows."""
    if os.name != "nt":
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except (FileNotFoundError, OSError):
        return False


def set_autostart(enable: bool) -> None:
    """Tambahkan atau hapus RinganTube dari startup registry Windows."""
    if os.name != "nt":
        return
    exe_path = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(sys.argv[0])
    cmd = f'"{exe_path}"'
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enable:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
    except OSError:
        pass


def load_config() -> dict:
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        cfg = {**DEFAULTS, **data}
    except (OSError, ValueError):
        cfg = dict(DEFAULTS)

    cfg["autostart"] = is_autostart_enabled()

    x = cfg.get("x")
    y = cfg.get("y")
    if x is not None and y is not None:
        if x <= -10000 or y <= -10000:
            cfg["x"] = None
            cfg["y"] = None
        else:
            try:
                screens = getattr(webview, "screens", None)
                if screens:
                    w = cfg.get("width", DEFAULTS["width"])
                    h = cfg.get("height", DEFAULTS["height"])
                    visible = any(
                        not (x + w <= s.x or x >= s.x + s.width or y + h <= s.y or y >= s.y + s.height)
                        for s in screens
                    )
                    if not visible:
                        cfg["x"] = None
                        cfg["y"] = None
            except Exception:
                pass

    if not isinstance(cfg.get("width"), int) or cfg["width"] < 400:
        cfg["width"] = DEFAULTS["width"]
    if not isinstance(cfg.get("height"), int) or cfg["height"] < 300:
        cfg["height"] = DEFAULTS["height"]

    return cfg


def write_config(cfg: dict) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except OSError:
        pass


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
    if len(sys.argv) > 1 and is_youtube_url(sys.argv[1]):
        return sys.argv[1]
    return HOME_URL


def read_clipboard() -> str:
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


def acquire_single_instance() -> bool:
    """False jika RinganTube sudah berjalan; jendela lama dimunculkan."""
    if os.name != "nt":
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    # Handle sengaja tidak ditutup: mutex hidup selama proses berjalan
    kernel32.CreateMutexW(None, False, "RinganTube_single_instance")
    if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
        return True
    if len(sys.argv) > 1 and is_youtube_url(sys.argv[1]):
        try:
            (CONFIG_DIR / "open.txt").write_text(sys.argv[1], encoding="utf-8")
        except OSError:
            pass
    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, APP_NAME)
    if hwnd:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.ShowWindow(hwnd, 5)  # SW_SHOW
        user32.SetForegroundWindow(hwnd)
    return False


def newer_release() -> str:
    """Tag rilis terbaru jika lebih baru dari APP_VERSION, selain itu ''."""
    try:
        req = urllib.request.Request(
            "https://api.github.com/repos/%s/releases/latest" % REPO,
            headers={"User-Agent": APP_NAME},
        )
        with urllib.request.urlopen(req, timeout=8) as res:
            tag = json.load(res)["tag_name"]
        parse = lambda v: tuple(int(p) for p in v.lstrip("vV").split("."))
        return tag if parse(tag) > parse(APP_VERSION) else ""
    except Exception:
        return ""


def main() -> None:
    if not acquire_single_instance():
        return
    cfg = load_config()

    if cfg.get("low_ram", True):
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = " ".join(LOW_RAM_ARGS)

    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
    except Exception:
        pass

    window = webview.create_window(
        APP_NAME,
        (cfg["last_url"] if cfg["resume"] and len(sys.argv) < 2
         and is_youtube_url(cfg["last_url"]) else start_url()),
        width=cfg["width"],
        height=cfg["height"],
        x=cfg["x"],
        y=cfg["y"],
        min_size=(320, 220),
        on_top=cfg["on_top"],
        text_select=True,
    )

    mini_state = {"on": False, "prev": None, "prev_pos": None}
    form_ref = [None]
    tray_ref = [None]
    is_exiting = [False]
    active_timer_min = [None]

    menu_item_map = {}
    tray_item_map = {}

    def notify(text: str) -> None:
        try:
            window.evaluate_js("alert(%s)" % json.dumps(text))
        except Exception:
            pass

    def apply_settings() -> None:
        payload = json.dumps({
            "hide": cfg.get("hide_shorts", False),
            "fast": cfg.get("fast_mode", True),
            "audio_only": cfg.get("audio_only", False),
            "potato": cfg.get("potato", False),
            "q": cfg.get("quality", "auto"),
        })
        try:
            window.evaluate_js(
                BOOTSTRAP_JS + ";window.__rtCfg=%s;window.__rtApply&&window.__rtApply();" % payload
            )
        except Exception:
            pass

    def update_menu_checks() -> None:
        form = form_ref[0]
        if not form:
            return

        def _sync():
            try:
                # 1. Update centang Menu Bar
                for title, item in list(menu_item_map.items()):
                    if "Selalu di atas" in title:
                        item.Checked = bool(cfg.get("on_top", False))
                    elif "saat Minimize" in title:
                        item.Checked = bool(cfg.get("minimize_to_tray", True))
                    elif "saat Ditutup" in title:
                        item.Checked = bool(cfg.get("close_to_tray", False))
                    elif "Startup Windows" in title:
                        item.Checked = bool(cfg.get("autostart", False))
                    elif "Sembunyikan Shorts" in title:
                        item.Checked = bool(cfg.get("hide_shorts", False))
                    elif "Mode Cepat" in title:
                        item.Checked = bool(cfg.get("fast_mode", True))
                    elif title.startswith("Mode Hanya Audio"):
                        item.Checked = bool(cfg.get("audio_only", False))
                    elif "H.264" in title:
                        item.Checked = bool(cfg.get("force_h264", False))
                    elif "video terakhir" in title:
                        item.Checked = bool(cfg.get("resume", False))
                    elif "PC Kentang" in title:
                        item.Checked = bool(cfg.get("potato", False))
                    elif "hemat RAM" in title:
                        item.Checked = bool(cfg.get("low_ram", True))

                    for q_label, q_val in QUALITIES:
                        if title == q_label:
                            item.Checked = (cfg.get("quality", "auto") == q_val)

                    # Timer options
                    if title == "Matikan Timer":
                        item.Checked = (active_timer_min[0] is None)
                    elif title.endswith(" Menit") or title.endswith(" Jam"):
                        try:
                            val = int(title.split()[0]) if "Menit" in title else int(title.split()[0]) * 60
                            item.Checked = (active_timer_min[0] == val)
                        except Exception:
                            pass

                # 2. Update centang Menu Tray
                for title, item in list(tray_item_map.items()):
                    if "saat Minimize" in title:
                        item.Checked = bool(cfg.get("minimize_to_tray", True))
                    elif "saat Ditutup" in title:
                        item.Checked = bool(cfg.get("close_to_tray", False))
                    elif "Mode Cepat" in title:
                        item.Checked = bool(cfg.get("fast_mode", True))
                    elif "Hanya Audio" in title:
                        item.Checked = bool(cfg.get("audio_only", False))
            except Exception:
                pass

        try:
            import System.Windows.Forms as WinForms
            if form.IsHandleCreated:
                if form.InvokeRequired:
                    form.Invoke(WinForms.MethodInvoker(_sync))
                else:
                    _sync()
        except Exception:
            pass

    def restore_window(*args) -> None:
        form = form_ref[0]
        if not form:
            return
        try:
            import System.Windows.Forms as WinForms

            def _do():
                form.Show()
                form.WindowState = WinForms.FormWindowState.Normal
                form.ShowInTaskbar = True
                form.Activate()
                form.BringToFront()

            if form.IsHandleCreated:
                if form.InvokeRequired:
                    form.Invoke(WinForms.MethodInvoker(_do))
                else:
                    _do()
        except Exception:
            pass

    # ---- Navigasi ----
    def go_home():
        window.load_url(HOME_URL)

    def go_mobile():
        window.load_url(MOBILE_URL)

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
            restore_window()
        else:
            notify("Clipboard tidak berisi link YouTube yang valid.")

    # ---- Tampilan & Kontrol ----
    def mini():
        """Beralih ke Mini Player dengan Snap to Corner (Pojok Kanan Bawah)."""
        form = form_ref[0]
        if not mini_state["on"]:
            mini_state["prev"] = (int(window.width), int(window.height))
            mini_state["prev_pos"] = (getattr(window, "x", None), getattr(window, "y", None))

            # Hitung posisi pojok kanan bawah desktop (di atas taskbar)
            target_x, target_y = None, None
            try:
                import System.Windows.Forms as WinForms
                wa = WinForms.Screen.PrimaryScreen.WorkingArea
                target_x = wa.Left + wa.Width - MINI_SIZE[0] - 20
                target_y = wa.Top + wa.Height - MINI_SIZE[1] - 20
            except Exception:
                pass

            window.resize(*MINI_SIZE)
            if target_x is not None and target_y is not None:
                try:
                    window.move(target_x, target_y)
                except Exception:
                    pass

            window.on_top = True
            mini_state["on"] = True
        else:
            w, h = mini_state["prev"] or (cfg["width"], cfg["height"])
            window.resize(w, h)
            if mini_state["prev_pos"] and all(p is not None for p in mini_state["prev_pos"]):
                try:
                    window.move(mini_state["prev_pos"][0], mini_state["prev_pos"][1])
                except Exception:
                    pass
            window.on_top = cfg["on_top"]
            mini_state["on"] = False

    def toggle_on_top():
        cfg["on_top"] = not cfg["on_top"]
        window.on_top = cfg["on_top"]
        form = form_ref[0]
        if form:
            try:
                import System.Windows.Forms as WinForms
                def _top():
                    form.TopMost = cfg["on_top"]
                if form.IsHandleCreated:
                    if form.InvokeRequired:
                        form.Invoke(WinForms.MethodInvoker(_top))
                    else:
                        _top()
            except Exception:
                pass
        write_config(cfg)
        update_menu_checks()

    def toggle_minimize_to_tray():
        cfg["minimize_to_tray"] = not cfg.get("minimize_to_tray", True)
        write_config(cfg)
        update_menu_checks()

    def toggle_close_to_tray():
        cfg["close_to_tray"] = not cfg.get("close_to_tray", False)
        write_config(cfg)
        update_menu_checks()

    def toggle_autostart():
        cfg["autostart"] = not cfg.get("autostart", False)
        set_autostart(cfg["autostart"])
        write_config(cfg)
        update_menu_checks()
        status = "DIAKTIFKAN" if cfg["autostart"] else "DINONAKTIFKAN"
        notify("Jalankan otomatis saat startup Windows %s." % status)

    def toggle_shorts():
        cfg["hide_shorts"] = not cfg["hide_shorts"]
        write_config(cfg)
        apply_settings()
        update_menu_checks()

    def set_quality(value: str):
        cfg["quality"] = value
        write_config(cfg)
        apply_settings()
        update_menu_checks()
        if value != "auto":
            notify(
                "Batas kualitas diterapkan ke video berikutnya. Jika video sedang "
                "diputar dan belum berubah, silakan muat ulang halaman."
            )

    def toggle_fast_mode():
        cfg["fast_mode"] = not cfg.get("fast_mode", True)
        write_config(cfg)
        apply_settings()
        update_menu_checks()
        status = "DINYALAKAN" if cfg["fast_mode"] else "DIMATIKAN"
        notify("Mode Cepat & Pemblokir Iklan %s." % status)

    def toggle_audio_only():
        cfg["audio_only"] = not cfg.get("audio_only", False)
        write_config(cfg)
        apply_settings()
        update_menu_checks()
        status = "DINYALAKAN" if cfg["audio_only"] else "DIMATIKAN"
        notify("Mode Hanya Audio (Hemat RAM & Baterai) %s." % status)

    def toggle_low_ram():
        cfg["low_ram"] = not cfg.get("low_ram", True)
        write_config(cfg)
        update_menu_checks()
        status = "DINYALAKAN" if cfg["low_ram"] else "DIMATIKAN"
        notify("Mode hemat RAM %s. Berlaku saat aplikasi dimulai ulang." % status)

    def toggle_potato():
        cfg["potato"] = not cfg.get("potato", False)
        write_config(cfg)
        apply_settings()
        update_menu_checks()

    def toggle_h264():
        cfg["force_h264"] = not cfg.get("force_h264", False)
        write_config(cfg)
        update_menu_checks()
        notify("Pengaturan H.264 berlaku setelah aplikasi dimulai ulang (Keluar lewat ikon tray).")

    h264_done = [False]

    def install_h264():
        """Daftarkan H264_JS sekali, lalu muat ulang agar halaman pertama ikut kena."""
        if h264_done[0] or not cfg.get("force_h264", False):
            return
        try:
            import System.Windows.Forms as WinForms
            form = window.native

            def _add():
                form.webview.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(H264_JS)
                form.webview.CoreWebView2.Reload()

            h264_done[0] = True
            if form.InvokeRequired:
                form.Invoke(WinForms.MethodInvoker(_add))
            else:
                _add()
        except Exception as exc:
            h264_done[0] = False
            print("Gagal memasang paksa H.264:", exc)

    def set_sleep_timer(minutes: int | None):
        """Atur timer tidur untuk menghentikan pemutaran otomatis."""
        global SLEEP_TIMER_THREAD, SLEEP_TIMER_CANCEL
        SLEEP_TIMER_CANCEL.set()

        if minutes is None:
            active_timer_min[0] = None
            update_menu_checks()
            notify("Timer tidur dinonaktifkan.")
            return

        active_timer_min[0] = minutes
        update_menu_checks()
        SLEEP_TIMER_CANCEL = threading.Event()

        def _worker():
            total_sec = minutes * 60
            if SLEEP_TIMER_CANCEL.wait(total_sec):
                return
            # Saat timer selesai, jeda video
            try:
                window.evaluate_js(
                    "var v = document.querySelector('video'); if (v) { v.pause(); }"
                )
                tray = tray_ref[0]
                if tray:
                    import System.Windows.Forms as WinForms
                    tray.ShowBalloonTip(
                        3000,
                        APP_NAME,
                        f"Timer tidur {minutes} menit selesai. Pemutaran video telah dijeda.",
                        WinForms.ToolTipIcon.Info,
                    )
            except Exception:
                pass
            active_timer_min[0] = None
            update_menu_checks()

        SLEEP_TIMER_THREAD = threading.Thread(target=_worker, daemon=True)
        SLEEP_TIMER_THREAD.start()
        notify(f"Timer tidur diaktifkan ({minutes} menit). Pemutaran akan dijeda otomatis.")

    def toggle_play(*args):
        try:
            window.evaluate_js(
                "var v = document.querySelector('video'); if (v) { v.paused ? v.play() : v.pause(); }"
            )
        except Exception:
            pass

    def toggle_mute(*args):
        try:
            window.evaluate_js(
                "var v = document.querySelector('video'); if (v) { v.muted = !v.muted; }"
            )
        except Exception:
            pass

    # ── Direktori Unduhan ──────────────────────────────────────────────────────
    DOWNLOAD_DIR_VIDEO = Path.home() / "Videos" / "RinganTube"
    DOWNLOAD_DIR_AUDIO = Path.home() / "Music" / "RinganTube"

    def _run_download(url: str, ydl_opts: dict, label: str, out_dir: Path):
        """Worker thread: jalankan yt-dlp di latar belakang dan kirim notif balloon."""
        tray = tray_ref[0]
        log_file = CONFIG_DIR / "download.log"

        def _log(msg):
            try:
                CONFIG_DIR.mkdir(parents=True, exist_ok=True)
                with log_file.open("a", encoding="utf-8") as f:
                    f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(msg) + "\n")
            except OSError:
                pass

        def _toast(msg):
            """Status di dalam jendela, tidak bergantung pada notifikasi Windows."""
            try:
                window.evaluate_js(
                    "(function(m){var d=document.getElementById('rt-toast');"
                    "if(!d){d=document.createElement('div');d.id='rt-toast';"
                    "d.style.cssText='position:fixed;left:16px;bottom:16px;z-index:999999;"
                    "max-width:80%%;padding:10px 14px;background:#222;color:#fff;"
                    "font:14px sans-serif;border-radius:8px;white-space:pre-wrap';"
                    "document.body.appendChild(d);}d.textContent=m;"
                    "clearTimeout(window.__rtToast);"
                    "window.__rtToast=setTimeout(function(){d.remove()},15000);})(%s)"
                    % json.dumps(msg)
                )
            except Exception as exc:
                _log("toast gagal: %s" % exc)

        class _Logger:
            def debug(self, msg):
                pass

            def info(self, msg):
                pass

            def warning(self, msg):
                _log("PERINGATAN " + msg)

            def error(self, msg):
                _log("ERROR " + msg)

        last = [0.0]

        def _progress(d):
            if d.get("status") == "downloading" and time.time() - last[0] > 2:
                last[0] = time.time()
                mb = (d.get("downloaded_bytes") or 0) / 1048576
                _toast("Mengunduh %s: %.1f MB" % (label, mb))

        def _balloon(title: str, msg: str, is_error: bool = False):
            _log(title + " " + msg)
            _toast(title + "\n" + msg)
            if tray:
                try:
                    import System.Windows.Forms as WinForms
                    icon = WinForms.ToolTipIcon.Error if is_error else WinForms.ToolTipIcon.Info
                    tray.ShowBalloonTip(4000, title, msg, icon)
                except Exception:
                    pass

        try:
            _log("Mulai: " + url)
            _toast("Menyiapkan unduhan %s..." % label)
            out_dir.mkdir(parents=True, exist_ok=True)
            import yt_dlp  # noqa: PLC0415
            ydl_opts = dict(ydl_opts, logger=_Logger(), no_warnings=False, progress_hooks=[_progress])
            _balloon(APP_NAME, f"Mengunduh {label}...\nHarap tunggu, proses berjalan di latar belakang.")
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            _balloon("✅ Unduhan Selesai!", f"{label} berhasil diunduh.\nFile tersimpan di: {out_dir}")
        except ImportError:
            _balloon("❌ yt-dlp tidak ditemukan", "Pastikan yt-dlp sudah terinstal:\npip install yt-dlp", is_error=True)
        except Exception as exc:  # noqa: BLE001
            _balloon("❌ Unduhan Gagal", str(exc)[:200] + "\nLog: %s" % log_file, is_error=True)

    def download_video(*args):
        """Unduh video YouTube. Kualitas tinggi hanya jika ffmpeg tersedia."""
        try:
            url = window.evaluate_js("location.href") or ""
        except Exception:
            url = ""
        url = str(url).strip()
        if not is_youtube_url(url):
            notify("Buka halaman video YouTube terlebih dahulu, lalu pilih Unduh Video.")
            return
        opts = {
            # Menggabungkan video+audio terpisah butuh ffmpeg
            "format": (
                "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"
                if shutil.which("ffmpeg")
                else "best[ext=mp4]/best"
            ),
            "outtmpl": str(DOWNLOAD_DIR_VIDEO / "%(title)s.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
        }
        t = threading.Thread(
            target=_run_download,
            args=(url, opts, "Video (MP4)", DOWNLOAD_DIR_VIDEO),
            daemon=True,
        )
        t.start()

    def download_audio(*args):
        """Unduh audio-only YouTube (M4A terbaik tanpa ffmpeg)."""
        try:
            url = window.evaluate_js("location.href") or ""
        except Exception:
            url = ""
        url = str(url).strip()
        if not is_youtube_url(url):
            notify("Buka halaman video YouTube terlebih dahulu, lalu pilih Unduh Audio.")
            return
        opts = {
            "format": "bestaudio[ext=m4a]/bestaudio/best",
            "outtmpl": str(DOWNLOAD_DIR_AUDIO / "%(title)s.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
        }
        t = threading.Thread(
            target=_run_download,
            args=(url, opts, "Audio (M4A)", DOWNLOAD_DIR_AUDIO),
            daemon=True,
        )
        t.start()

    def open_savefrom(*args):
        """Salin link video lalu buka SaveFrom.net di browser bawaan."""
        try:
            url = str(window.evaluate_js("location.href") or "").strip()
        except Exception:
            url = ""
        path = urlparse(url).path
        if not is_youtube_url(url) or not (path == "/watch" or path.startswith("/shorts/")):
            notify("Buka halaman video YouTube terlebih dahulu.")
            return

        copied = False
        try:
            import System.Windows.Forms as WinForms

            def _copy():
                WinForms.Clipboard.SetText(url)

            form = form_ref[0]
            if form and form.InvokeRequired:
                form.Invoke(WinForms.MethodInvoker(_copy))
            else:
                _copy()
            copied = True
        except Exception:
            pass

        webbrowser.open("https://savefrom.net/")
        if not copied:
            notify("Link gagal disalin. Salin manual: " + url)
        elif tray_ref[0]:
            try:
                import System.Windows.Forms as WinForms
                tray_ref[0].ShowBalloonTip(
                    4000, APP_NAME,
                    "Link video sudah disalin. Tekan Ctrl+V di SaveFrom.net.",
                    WinForms.ToolTipIcon.Info,
                )
            except Exception:
                pass

    def toggle_resume():
        cfg["resume"] = not cfg.get("resume", False)
        write_config(cfg)
        update_menu_checks()

    def open_downloads(folder):
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)

    def show_update():
        tag = newer_release()
        if tag:
            webbrowser.open("https://github.com/%s/releases/latest" % REPO)
        else:
            notify("Tidak ada versi baru, atau pengecekan gagal. Versi Anda: " + APP_VERSION)

    def watcher():
        """Catat video terakhir, terima link dari instance kedua, cek update sekali."""
        tag = newer_release()
        if tag and tray_ref[0]:
            try:
                import System.Windows.Forms as WinForms
                tray_ref[0].ShowBalloonTip(
                    5000, APP_NAME, "Versi %s tersedia. Lihat menu Navigasi." % tag,
                    WinForms.ToolTipIcon.Info)
            except Exception:
                pass
        inbox = CONFIG_DIR / "open.txt"
        while not is_exiting[0]:
            time.sleep(3)
            try:
                if inbox.exists():
                    url = inbox.read_text(encoding="utf-8").strip()
                    inbox.unlink()
                    if is_youtube_url(url):
                        window.load_url(url)
                        restore_window()
                if not cfg.get("resume"):
                    continue
                url, pos = window.evaluate_js(
                    "[location.href, (document.querySelector('video')||{}).currentTime||0]")
                if urlparse(url).path == "/watch" and is_youtube_url(url):
                    parts = urlparse(url)
                    query = [p for p in parts.query.split("&") if not p.startswith("t=")]
                    query.append("t=%ds" % int(pos))
                    cfg["last_url"] = parts._replace(query="&".join(query)).geturl()
                    write_config(cfg)
            except Exception:
                pass

    def start_watcher():
        window.events.shown -= start_watcher
        threading.Thread(target=watcher, daemon=True).start()

    def exit_application(*args):
        global GLOBAL_TRAY_ICON, GLOBAL_TRAY_CONTAINER
        is_exiting[0] = True
        if GLOBAL_TRAY_ICON:
            try:
                GLOBAL_TRAY_ICON.Visible = False
                GLOBAL_TRAY_ICON.Dispose()
            except Exception:
                pass
            GLOBAL_TRAY_ICON = None
        if GLOBAL_TRAY_CONTAINER:
            try:
                GLOBAL_TRAY_CONTAINER.Dispose()
            except Exception:
                pass
            GLOBAL_TRAY_CONTAINER = None
        window.destroy()

    def show_about(*args):
        form = form_ref[0]
        if not form:
            return
        import System.Windows.Forms as WinForms
        import System.Drawing as Drawing

        def _show():
            gelap = Drawing.Color.FromArgb(10, 22, 56)
            dlg = WinForms.Form()
            dlg.Text = "Tentang Pembuat"
            dlg.ClientSize = Drawing.Size(380, 300)
            dlg.FormBorderStyle = WinForms.FormBorderStyle.FixedDialog
            dlg.StartPosition = WinForms.FormStartPosition.CenterParent
            dlg.MaximizeBox = False
            dlg.MinimizeBox = False
            dlg.BackColor = gelap

            def label(teks, y, ukuran, warna, tinggi=28, tebal=False):
                lb = WinForms.Label()
                lb.Text = teks
                lb.SetBounds(10, y, 360, tinggi)
                lb.TextAlign = Drawing.ContentAlignment.MiddleCenter
                gaya = Drawing.FontStyle.Bold if tebal else Drawing.FontStyle.Regular
                lb.Font = Drawing.Font("Segoe UI", ukuran, gaya)
                lb.ForeColor = Drawing.Color.FromArgb(*warna)
                dlg.Controls.Add(lb)

            def tombol(teks, y, url):
                b = WinForms.Button()
                b.Text = teks
                b.SetBounds(60, y, 260, 34)
                b.FlatStyle = WinForms.FlatStyle.Flat
                b.ForeColor = Drawing.Color.White
                b.BackColor = Drawing.Color.FromArgb(20, 60, 130)
                b.Click += lambda s, e: webbrowser.open(url)
                dlg.Controls.Add(b)

            label(APP_NAME, 14, 22, (53, 224, 255), 44, True)
            label("Versi " + APP_VERSION, 58, 9, (159, 220, 255), 20)
            label("Dibuat oleh", 90, 9, (200, 200, 200), 20)
            label("Wahyu Prihanto", 110, 15, (255, 255, 255), 32, True)
            label("Belajar • Berbagi • Berkarya", 144, 10, (255, 209, 102))
            tombol("🌐  prihantowhy.blogspot.com", 186, "https://prihantowhy.blogspot.com")
            tombol("▶  YouTube: prihantowhy", 228, "https://www.youtube.com/@prihantowhy")
            dlg.ShowDialog(form)
            dlg.Dispose()

        if form.InvokeRequired:
            form.BeginInvoke(WinForms.MethodInvoker(_show))
        else:
            _show()

    window.expose(fullscreen, mini)

    menu = [
        Menu(
            "Navigasi",
            [
                MenuAction("Beranda YouTube", go_home),
                MenuAction("Versi Mobile Ringan (m.youtube.com)", go_mobile),
                MenuSeparator(),
                MenuAction("Kembali", go_back),
                MenuAction("Maju", go_forward),
                MenuAction("Muat ulang", reload_page),
                MenuSeparator(),
                MenuAction("Buka link dari clipboard", open_clipboard_link),
                MenuSeparator(),
                MenuAction("Lanjutkan video terakhir saat dibuka", toggle_resume),
                MenuAction("Cek pembaruan", show_update),
            ],
        ),
        Menu(
            "Tampilan",
            [
                MenuAction("Layar penuh (F11)", fullscreen),
                MenuAction("Mini player sudut desktop (Ctrl+M)", mini),
                MenuAction("Selalu di atas", toggle_on_top),
                MenuSeparator(),
                MenuAction("Sembunyikan ke Tray saat Minimize", toggle_minimize_to_tray),
                MenuAction("Sembunyikan ke Tray saat Ditutup (tombol X)", toggle_close_to_tray),
                MenuAction("Jalankan otomatis saat Startup Windows", toggle_autostart),
                MenuSeparator(),
                MenuAction("Sembunyikan Shorts", toggle_shorts),
                Menu(
                    "Batas kualitas video",
                    [MenuAction(label, partial(set_quality, value)) for label, value in QUALITIES],
                ),
            ],
        ),
        Menu(
            "Performa",
            [
                MenuAction("Mode Cepat & Blokir Iklan", toggle_fast_mode),
                MenuAction("Mode Hanya Audio (Hemat RAM & Baterai)", toggle_audio_only),
                MenuAction("Mode hemat RAM WebView2 (perlu restart)", toggle_low_ram),
                MenuAction("Paksa H.264 (perlu restart)", toggle_h264),
                MenuAction("Mode PC Kentang", toggle_potato),
                MenuSeparator(),
                Menu(
                    "Timer Tidur Otomatis",
                    [
                        MenuAction("Matikan Timer", partial(set_sleep_timer, None)),
                        MenuSeparator(),
                        MenuAction("15 Menit", partial(set_sleep_timer, 15)),
                        MenuAction("30 Menit", partial(set_sleep_timer, 30)),
                        MenuAction("45 Menit", partial(set_sleep_timer, 45)),
                        MenuAction("1 Jam", partial(set_sleep_timer, 60)),
                        MenuAction("2 Jam", partial(set_sleep_timer, 120)),
                    ],
                ),
            ],
        ),
        Menu(
            "Unduh",
            [
                MenuAction("Unduh Video (MP4)", download_video),
                MenuAction("Unduh Hanya Audio (M4A)", download_audio),
                MenuSeparator(),
                MenuAction("Unduh lewat SaveFrom.net (browser)", open_savefrom),
                MenuSeparator(),
                MenuAction("Buka folder video", partial(open_downloads, DOWNLOAD_DIR_VIDEO)),
                MenuAction("Buka folder audio", partial(open_downloads, DOWNLOAD_DIR_AUDIO)),
            ],
        ),
        Menu(
            "Tentang",
            [
                MenuAction("Tentang Pembuat", show_about),
            ],
        ),
    ]

    def setup_tray_and_menu():
        """Mengatur MenuStrip native WinForms dengan centang (✓) dan System Tray permanen."""
        if os.name != "nt":
            return
        try:
            import clr
            clr.AddReference("System")
            clr.AddReference("System.Windows.Forms")
            clr.AddReference("System.Drawing")
            import System.ComponentModel as ComponentModel
            import System.Windows.Forms as WinForms
            import System.Drawing as Drawing
        except Exception:
            return

        form = getattr(window, "native", None)
        if not form:
            return
        form_ref[0] = form

        def _init_on_ui_thread():
            global GLOBAL_TRAY_ICON, GLOBAL_TRAY_CONTAINER

            # 1. Index semua menu item di MenuStrip agar bisa diberi centang native (✓)
            ms = None
            for c in form.Controls:
                if isinstance(c, WinForms.MenuStrip):
                    ms = c
                    break

            if ms:
                def _index_items(item):
                    menu_item_map[item.Text] = item
                    try:
                        item.DropDownOpening += lambda s, e: update_menu_checks()
                    except Exception:
                        pass
                    for sub in item.DropDownItems:
                        if isinstance(sub, WinForms.ToolStripMenuItem):
                            _index_items(sub)

                for top in ms.Items:
                    if isinstance(top, WinForms.ToolStripMenuItem):
                        _index_items(top)

            # 2. Buat icon System Tray pada UI thread dan amankan di Container
            GLOBAL_TRAY_CONTAINER = ComponentModel.Container()
            notify_icon = WinForms.NotifyIcon(GLOBAL_TRAY_CONTAINER)
            notify_icon.Text = APP_NAME
            try:
                notify_icon.Icon = Drawing.Icon.ExtractAssociatedIcon(sys.executable)
            except Exception:
                notify_icon.Icon = Drawing.SystemIcons.Application

            notify_icon.Visible = True
            GLOBAL_TRAY_ICON = notify_icon
            tray_ref[0] = notify_icon

            # Klik kiri tray langsung restore jendela
            def on_tray_mouse_click(sender, args):
                if args.Button == WinForms.MouseButtons.Left:
                    restore_window()

            notify_icon.MouseClick += on_tray_mouse_click
            notify_icon.DoubleClick += restore_window

            # Buat Context Menu untuk Tray
            tray_menu = WinForms.ContextMenuStrip()

            t_show = tray_menu.Items.Add("Tampilkan RinganTube")
            t_show.Click += restore_window

            tray_menu.Items.Add("-")

            t_play = tray_menu.Items.Add("Putar / Jeda Video")
            t_play.Click += toggle_play

            t_mute = tray_menu.Items.Add("Bisu / Suara")
            t_mute.Click += toggle_mute

            t_clip = tray_menu.Items.Add("Buka Link Clipboard")
            t_clip.Click += open_clipboard_link

            tray_menu.Items.Add("-")

            t_audio = tray_menu.Items.Add("Mode Hanya Audio")
            t_audio.Click += lambda s, e: toggle_audio_only()
            tray_item_map["Hanya Audio"] = t_audio

            t_min = tray_menu.Items.Add("Sembunyikan ke Tray saat Minimize")
            t_min.Click += lambda s, e: toggle_minimize_to_tray()
            tray_item_map["saat Minimize"] = t_min

            t_close = tray_menu.Items.Add("Sembunyikan ke Tray saat Ditutup (X)")
            t_close.Click += lambda s, e: toggle_close_to_tray()
            tray_item_map["saat Ditutup"] = t_close

            t_fast = tray_menu.Items.Add("Mode Cepat & Blokir Iklan")
            t_fast.Click += lambda s, e: toggle_fast_mode()
            tray_item_map["Mode Cepat"] = t_fast

            tray_menu.Items.Add("-")

            t_dl_vid = tray_menu.Items.Add("⬇ Unduh Video (MP4)")
            t_dl_vid.Click += lambda s, e: download_video()

            t_dl_aud = tray_menu.Items.Add("🎵 Unduh Hanya Audio (M4A)")
            t_dl_aud.Click += lambda s, e: download_audio()

            t_savefrom = tray_menu.Items.Add("Unduh lewat SaveFrom.net")
            t_savefrom.Click += open_savefrom

            tray_menu.Items.Add("-")

            t_exit = tray_menu.Items.Add("Keluar")
            t_exit.Click += exit_application

            try:
                tray_menu.Opening += lambda s, e: update_menu_checks()
            except Exception:
                pass

            notify_icon.ContextMenuStrip = tray_menu

            # Sinkronkan centang saat startup
            update_menu_checks()

            # Handle Minimize ke Tray
            def on_form_resize(sender, args):
                try:
                    if form.WindowState == WinForms.FormWindowState.Minimized:
                        if cfg.get("minimize_to_tray", True):
                            form.Hide()
                            form.ShowInTaskbar = False
                            if not getattr(on_form_resize, "_notified", False):
                                notify_icon.ShowBalloonTip(
                                    2500,
                                    APP_NAME,
                                    "RinganTube berjalan di latar belakang (tray). Klik ikon tray untuk membuka kembali.",
                                    WinForms.ToolTipIcon.Info,
                                )
                                on_form_resize._notified = True
                except Exception:
                    pass

            form.Resize += on_form_resize

        try:
            if form.IsHandleCreated:
                if form.InvokeRequired:
                    form.Invoke(WinForms.MethodInvoker(_init_on_ui_thread))
                else:
                    _init_on_ui_thread()
        except Exception:
            pass

    def on_closing():
        if cfg.get("close_to_tray", False) and not is_exiting[0]:
            try:
                form = form_ref[0]
                if form:
                    import System.Windows.Forms as WinForms
                    def _hide():
                        form.Hide()
                        form.ShowInTaskbar = False
                    if form.IsHandleCreated:
                        if form.InvokeRequired:
                            form.Invoke(WinForms.MethodInvoker(_hide))
                        else:
                            _hide()
            except Exception:
                pass
            return False

        cur_x = getattr(window, "x", None)
        cur_y = getattr(window, "y", None)
        cur_w = getattr(window, "width", None)
        cur_h = getattr(window, "height", None)

        is_minimized = (
            cur_x is not None and cur_y is not None and (cur_x <= -10000 or cur_y <= -10000)
        )
        if not is_minimized:
            if cur_x is not None and cur_y is not None:
                cfg["x"] = int(cur_x)
                cfg["y"] = int(cur_y)

            if mini_state["on"] and mini_state["prev"]:
                cfg["width"], cfg["height"] = mini_state["prev"]
            elif cur_w is not None and cur_h is not None and cur_w >= 400 and cur_h >= 300:
                cfg["width"] = int(cur_w)
                cfg["height"] = int(cur_h)

        write_config(cfg)

        global GLOBAL_TRAY_ICON, GLOBAL_TRAY_CONTAINER
        if GLOBAL_TRAY_ICON:
            try:
                GLOBAL_TRAY_ICON.Visible = False
                GLOBAL_TRAY_ICON.Dispose()
            except Exception:
                pass
            GLOBAL_TRAY_ICON = None
        if GLOBAL_TRAY_CONTAINER:
            try:
                GLOBAL_TRAY_CONTAINER.Dispose()
            except Exception:
                pass
            GLOBAL_TRAY_CONTAINER = None

    window.events.shown += setup_tray_and_menu
    window.events.loaded += apply_settings
    window.events.loaded += install_h264
    window.events.closing += on_closing
    window.events.shown += start_watcher

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    webview.start(menu=menu, private_mode=False, storage_path=str(PROFILE_DIR))


if __name__ == "__main__":
    main()

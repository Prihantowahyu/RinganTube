"""RinganTube v1.3 - Klien YouTube Ringan, Cepat, dan Bersih untuk Windows.

Memakai Microsoft Edge WebView2 (bawaan Windows 10/11) lewat pywebview.
Tidak menyertakan mesin browser terpisah, hemat RAM dan efisien CPU.

Pembaruan v1.3:
- Anti-Adblock Bypass mutakhir (hapus popup dialog enforcement & overlay otomatis).
- Fast & Smooth Ad Fast-Forwarding (menghindari deteksi server-side YouTube).
- Akselerasi hardware GPU & network concurrency penuh (bebas lemot).
- Fitur System Tray native Windows (permanen & stabil).
- Pemulihan jendela saat minimize & pelindung koordinat layar mati.
- Menu centang native Windows (✓) tersinkronisasi real-time.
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
MOBILE_URL = "https://m.youtube.com/"
ALLOWED_HOSTS = ("youtube.com", "youtu.be")

CONFIG_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
CONFIG_FILE = CONFIG_DIR / "config.json"
PROFILE_DIR = CONFIG_DIR / "profile"  # Cookie dan login tersimpan permanen di sini

DEFAULTS = {
    "width": 1100,
    "height": 700,
    "x": None,
    "y": None,
    "low_ram": True,           # Mode hemat RAM seimbang (aman dari GC freeze)
    "fast_mode": True,         # Mode cepat: bersihkan banner bloat & bypass iklan
    "quality": "auto",         # auto / tiny / small / medium / large / hd720
    "hide_shorts": False,
    "on_top": False,
    "minimize_to_tray": True,  # Sembunyikan ke tray saat diminimize
    "close_to_tray": False,    # Sembunyikan ke tray saat tombol X ditekan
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

# Flag Chromium/WebView2 yang seimbang: Hemat RAM tanpa mengorbankan kecepatan & buffering.
# Menghapus flag usang pembatas koneksi & GC thrashing.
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

# Skrip JavaScript yang disuntikkan ke YouTube (aman dijalankan berulang kali).
BOOTSTRAP_JS = r"""
(function () {
  try {
    if (location.hostname.indexOf('youtube.com') < 0) return;
    if (window.__rtInitialized) return;
    window.__rtInitialized = true;

    // 1. Terapkan CSS untuk menyembunyikan Shorts & Banner Iklan / Bloatware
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

        // CSS penyembunyi popup YouTube Adblock Detection agar tidak menutupi video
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

        st.textContent = rules.join('\n');

        // Terapkan kualitas video jika ditentukan
        if (c.q && c.q !== 'auto') {
          var p = document.getElementById('movie_player');
          if (p) {
            try { if (p.setPlaybackQualityRange) p.setPlaybackQualityRange(c.q, c.q); } catch (e) {}
            try { if (p.setPlaybackQuality) p.setPlaybackQuality(c.q); } catch (e) {}
          }
        }
      } catch (err) {}
    };

    // 2. Mesin Bypass Iklan & Anti-Adblock YouTube Aman
    function bypassAdblockWall() {
      var c = window.__rtCfg || {};
      if (!c.fast) return;

      try {
        // A. Bersihkan dialog "Ad blockers are not allowed on YouTube" jika muncul
        var popup = document.querySelector('ytd-enforcement-message-view-model');
        if (popup) {
          var dialog = popup.closest('tp-yt-paper-dialog') || popup;
          try { dialog.remove(); } catch (e) {}
          var backdrops = document.querySelectorAll('tp-yt-iron-overlay-backdrop');
          backdrops.forEach(function (b) { try { b.remove(); } catch (e) {} });

          // Kembalikan kemampuan scroll halaman
          try { document.body.style.setProperty('overflow-y', 'auto', 'important'); } catch (e) {}

          // Lanjutkan pemutaran video
          var vid = document.querySelector('video');
          if (vid && vid.paused) {
            vid.play().catch(function () {});
          }
        }

        // B. Klik tombol skip iklan secara alami jika tersedia
        var skipBtn = document.querySelector('.ytp-ad-skip-button, .ytp-ad-skip-button-modern, .ytp-skip-ad-button');
        if (skipBtn) {
          try { skipBtn.click(); } catch (e) {}
        }

        // C. Fast-Forward iklan video tanpa memicu anti-tamper server-side
        var adElement = document.querySelector('.ad-showing, .ad-interrupting');
        var video = document.querySelector('video');
        if (adElement && video) {
          // Bisu audio iklan agar tidak mengganggu
          if (!video.muted) {
            video.muted = true;
          }
          // Percepat pemutaran iklan hingga 16x (kecepatan maksimal HTML5 aman)
          if (video.playbackRate < 16) {
            video.playbackRate = 16;
          }
          // Jika durasi valid, lompatkan ke akhir secara bertahap tanpa black screen
          if (!isNaN(video.duration) && video.duration > 0) {
            if (video.duration - video.currentTime > 0.5) {
              video.currentTime = video.duration - 0.1;
            }
          }
        } else if (video && video.playbackRate > 2) {
          // Kembalikan kecepatan normal saat video utama mulai berputar
          video.playbackRate = 1;
        }
      } catch (e) {}
    }

    // Interval reguler 250ms untuk responsivitas instan
    setInterval(bypassAdblockWall, 250);

    // Event listener navigasi halaman YouTube
    document.addEventListener('yt-navigate-finish', function () {
      setTimeout(window.__rtApply, 600);
    });

    // Keyboard shortcuts: F11 untuk layar penuh, Ctrl+M untuk mini player
    document.addEventListener('keydown', function (e) {
      try {
        if (e.key === 'F11') {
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

GLOBAL_TRAY_ICON = None
GLOBAL_TRAY_CONTAINER = None


def load_config() -> dict:
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        cfg = {**DEFAULTS, **data}
    except (OSError, ValueError):
        cfg = dict(DEFAULTS)

    # Validasi koordinat: Windows mengatur x/y ke -32000 saat diminimize.
    # Jika ditutup saat minimize, koordinat -32000 ini harus direset ke None agar jendela tidak hilang.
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
    """Jika dijalankan dengan argumen URL YouTube, buka langsung URL tersebut."""
    if len(sys.argv) > 1 and is_youtube_url(sys.argv[1]):
        return sys.argv[1]
    return HOME_URL


def read_clipboard() -> str:
    """Baca teks clipboard Windows langsung melalui API Win32 tanpa library tambahan."""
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

    if cfg.get("low_ram", True):
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = " ".join(LOW_RAM_ARGS)

    # Izinkan unduhan file di WebView2
    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
    except Exception:
        pass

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
    form_ref = [None]
    tray_ref = [None]
    is_exiting = [False]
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
            "q": cfg.get("quality", "auto"),
        })
        try:
            window.evaluate_js(
                BOOTSTRAP_JS + ";window.__rtCfg=%s;window.__rtApply&&window.__rtApply();" % payload
            )
        except Exception:
            pass

    def update_menu_checks() -> None:
        """Sinkronisasi centang native (✓) pada menu bar jendela dan menu tray."""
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
                    elif "Sembunyikan Shorts" in title:
                        item.Checked = bool(cfg.get("hide_shorts", False))
                    elif "Mode Cepat" in title:
                        item.Checked = bool(cfg.get("fast_mode", True))
                    elif "hemat RAM" in title:
                        item.Checked = bool(cfg.get("low_ram", True))

                    for q_label, q_val in QUALITIES:
                        if title == q_label:
                            item.Checked = (cfg.get("quality", "auto") == q_val)

                # 2. Update centang Menu Tray
                for title, item in list(tray_item_map.items()):
                    if "saat Minimize" in title:
                        item.Checked = bool(cfg.get("minimize_to_tray", True))
                    elif "saat Ditutup" in title:
                        item.Checked = bool(cfg.get("close_to_tray", False))
                    elif "Mode Cepat" in title:
                        item.Checked = bool(cfg.get("fast_mode", True))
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
        """Memunculkan kembali jendela dari latar belakang/tray ke depan desktop."""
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

    def toggle_low_ram():
        cfg["low_ram"] = not cfg.get("low_ram", True)
        write_config(cfg)
        update_menu_checks()
        status = "DINYALAKAN" if cfg["low_ram"] else "DIMATIKAN"
        notify("Mode hemat RAM %s. Berlaku saat aplikasi dimulai ulang." % status)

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
            ],
        ),
        Menu(
            "Tampilan",
            [
                MenuAction("Layar penuh (F11)", fullscreen),
                MenuAction("Mini player (Ctrl+M)", mini),
                MenuAction("Selalu di atas", toggle_on_top),
                MenuSeparator(),
                MenuAction("Sembunyikan ke Tray saat Minimize", toggle_minimize_to_tray),
                MenuAction("Sembunyikan ke Tray saat Ditutup (tombol X)", toggle_close_to_tray),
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
                MenuAction("Mode hemat RAM WebView2 (perlu restart)", toggle_low_ram),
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
        # Jika opsi close_to_tray aktif dan bukan dari menu Keluar, sembunyikan ke tray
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
            return False  # Batalkan penutupan jendela pywebview!

        # Menyimpan koordinat & ukuran jendela jika tidak dalam kondisi minimize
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
    window.events.closing += on_closing

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    webview.start(menu=menu, private_mode=False, storage_path=str(PROFILE_DIR))


if __name__ == "__main__":
    main()

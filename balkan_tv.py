#!/usr/bin/env python3
"""Балкан ТВ – онлайн телевизии с еквалайзер (Linux Mint, GStreamer).

    sudo apt install python3-gi python3-gst-1.0 gir1.2-gtk-3.0 gstreamer1.0-gtk3 \\
        gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-libav
    python3 balkan_tv.py             стартиране
    python3 balkan_tv.py --install   добавяне в менюто на Mint

Клавиши: Tab – панел, F или F11 – цял екран, Esc – изход от цял екран,
         интервал – пусни/стоп, F1–F9 – първите девет канала.
"""
import json
import math
import sys
import time
import webbrowser
from pathlib import Path

import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gst", "1.0")
from gi.repository import Gtk, Gdk, GLib, Gst  # noqa: E402

Gst.init(None)
FREQS = (29, 59, 119, 237, 474, 947, 1889, 3770, 7523, 15011)
STALL = 12  # секунди без движение, след които се свързваме отново

NET = "https://bss1.neterra.tv/"
ISP = "https://shift03.isp.bg/"
ERT = "https://ert-ucdn.broadpeak-aas.com/bpk-tv/"
CHANNELS = {
    "България": {
        "БНТ 1": [ISP + "BNT1_HD/index.m3u8"],
        "БНТ 2": [ISP + "BNT2_HD/index.m3u8"],
        "БНТ 3": [ISP + "BNT3_HD/index.m3u8"],
        "City TV": ["https://tv.city.bg/play/tshls/citytv/index.m3u8"],
        "Magic TV": [NET + "magictv/magictv.m3u8"],
        "Agro TV": ["https://restr2.bgtv.bg/agro/hls/agro.m3u8"],
        "БНТ 4": [ISP + "BNT4_HD/index.m3u8"],
        "The Voice": [NET + "thevoice/thevoice.m3u8"],
        "Travel TV": ["https://streamer103.neterra.tv/travel/live.m3u8"],
    },
    "Гърция": {
        "ERTFLIX – ERT1/2/3 (в браузъра)": ["https://www.ertflix.gr/#/channels"],
        "ERT Cosmos": [ERT + "ERTCosmos/default/index.m3u8"],
        "ERT News": [ERT + "ERTNews/default/index.m3u8"],
        "Βουλή (Парламент)": [ERT + "VOULITV/default/index.m3u8"],
        "Vergina TV": ["https://verginanews.gr:8443/hls_live/stream1.m3u8"],
        "Naftemporiki TV": ["https://telmaco.ascdn.broadpeak.io/nafteboriki/default/index.m3u8"],
        "Mega News": ["https://c98db5952cb54b358365984178fb898a.msvdn.net/live/S99841657/NU0xOarAMJ5X/playlist.m3u8"],
    },
    "Северна Македония": {
        "Sitel": ["https://teve.mk/tvstanici/s1/playlist.m3u8",
                  "http://51.178.133.43:8081/tvstanici/s1/playlist.m3u8"],
        "Kanal 8": ["https://tv.kanal8.mk/live/kanal8.m3u8"],
        "Naša TV": ["https://stream.nasatv.com.mk/hls/nasatv_live.m3u8"],
        "Vistel": ["https://live.vtv.mk/live/vtv/chunks.m3u8"],
        "TV Orbis": ["http://tvorbis.hugo.mk:1935/live/orbis/index.m3u8"],
        "Cool TV": ["https://stream.nasatv.com.mk/cooltv/hls/cooltv_live.m3u8"],
        "Sky Folk TV": ["https://skyfolk.mk/live.m3u8",
                        "https://eu.live.skyfolk.mk/live.m3u8"],
    },
}

CONFIG = Path.home() / ".config" / "balkan_tv"

CSS = b"""
window, dialog, .panel { background: #1b0b2e; color: #e8e2f4; }
.title { color: #7fb2ff; font-weight: bold; font-size: 15px; }
button, combobox button, entry, textview text {
  background: #2c1a47; color: #e8e2f4; border: 1px solid #4a3570;
  border-radius: 6px; box-shadow: none; text-shadow: none; }
button:hover { background: #3a2560; }
button:focus { border-color: #7fb2ff; }
button.big { padding: 10px; }
button.handle { border-radius: 0; border-width: 0; padding: 0 1px; min-width: 12px;
  color: #7fb2ff; background: #1b0b2e; }
scale trough { background: #3d2a5e; border: none; min-width: 4px; min-height: 4px; }
scale highlight { background: #3b82f6; }
scale slider { background: white; min-width: 14px; min-height: 14px; border-radius: 7px; }
.band { font-size: 10px; }
.eqtext { color: #ff7a1a; font-weight: bold; }
.status { color: #f5c518; font-weight: bold; }
"""


def load(name, default):
    try:
        return json.loads((CONFIG / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save(name, data):
    CONFIG.mkdir(parents=True, exist_ok=True)
    (CONFIG / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def button(text, handler, css=None, tip=None):
    b = Gtk.Button(label=text)
    b.connect("clicked", lambda _b: handler())
    if css:
        b.get_style_context().add_class(css)
    if tip:
        b.set_tooltip_text(tip)
    return b


def title(text):
    label = Gtk.Label(label=text)
    label.get_style_context().add_class("title")
    return label


def slider(low, high, value, handler, vertical=False):
    kind = Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL
    s = Gtk.Scale.new_with_range(kind, low, high, 1)
    s.set_value(value)
    s.set_draw_value(False)
    s.set_inverted(vertical)
    s.connect("value-changed", lambda w: handler(w.get_value()))
    return s


class Led(Gtk.DrawingArea):
    """Светодиод: ярък със сияние (ON) или приглушен (OFF)."""

    def __init__(self, on_color, off_color):
        super().__init__(valign=Gtk.Align.CENTER)
        self.colors = {True: on_color, False: off_color}
        self.on = False
        self.set_size_request(24, 24)
        self.connect("draw", self.paint)

    def set_on(self, on):
        self.on = on
        self.queue_draw()

    def paint(self, _widget, cr):
        r, g, b = (int(self.colors[self.on][i:i + 2], 16) / 255 for i in (1, 3, 5))
        if self.on:
            glow = cairo.RadialGradient(12, 12, 5, 12, 12, 12)
            glow.add_color_stop_rgba(0, r, g, b, 0.7)
            glow.add_color_stop_rgba(1, r, g, b, 0)
            cr.set_source(glow)
            cr.arc(12, 12, 12, 0, 2 * math.pi)
            cr.fill()
        cr.set_source_rgb(r, g, b)
        cr.arc(12, 12, 7, 0, 2 * math.pi)
        cr.fill()


class Player(Gtk.Window):
    def __init__(self):
        super().__init__(title="Балкан ТВ")
        self.set_default_size(1100, 660)
        self.player = Gst.ElementFactory.make("playbin", None)
        sink = Gst.ElementFactory.make("gtksink", None)
        if not (self.player and sink and Gst.ElementFactory.find("equalizer-10bands")):
            sys.exit("Липсват GStreamer пакети – вижте командата apt в началото на файла.")
        audio = Gst.parse_bin_from_description(
            "audioconvert ! volume name=pre ! equalizer-10bands name=eq ! audioconvert", True)
        self.pre, self.eq = audio.get_by_name("pre"), audio.get_by_name("eq")
        self.player.set_property("audio-filter", audio)
        self.player.set_property("video-sink", sink)
        self.player.set_property("buffer-duration", 3 * Gst.SECOND)
        self.player.connect("source-setup", self.on_source)
        bus = self.player.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self.on_message)

        self.channels = load("channels.json", CHANNELS)
        self.settings = load("settings.json", {})
        self.name, self.urls, self.index = None, [], 0
        self.is_full = self.filling = self.wanted = self.live = False
        self.retry_id, self.failures, self.position, self.progress = 0, 0, -1, 0.0
        self.eq_on = self.settings.get("eq_on", True)

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        root = Gtk.Box()
        self.add(root)
        self.video = Gtk.EventBox()
        self.video.add(sink.props.widget)
        self.video.set_size_request(480, 270)
        self.video.connect("button-press-event", self.on_click)
        root.pack_start(self.video, True, True, 0)

        self.handle = button("❯", self.toggle_panel, "handle", "Скрий/покажи панела (Tab)")
        root.pack_start(self.handle, False, False, 0)

        self.panel = Gtk.ScrolledWindow()
        self.panel.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.panel.set_size_request(350, -1)
        root.pack_start(self.panel, False, False, 0)
        self.build_panel()

        self.connect("key-press-event", self.on_key)
        self.connect("destroy", self.quit)
        GLib.timeout_add(1000, self.check_state)

    def build_panel(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        box.get_style_context().add_class("panel")
        self.panel.add(box)

        def row(*widgets):
            r = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
            for w in widgets:
                r.pack_start(w, False, False, 0)
            box.pack_start(r, False, False, 0)

        def add(widget):
            box.pack_start(widget, False, False, 0)

        add(title("Канал:"))
        self.country = Gtk.ComboBoxText()
        for country in self.channels:
            self.country.append(country, country)
        self.country.connect("changed", lambda _c: self.fill_stations())
        add(self.country)
        self.station = Gtk.ComboBoxText()
        self.station.set_size_request(200, -1)
        self.station.connect("changed", self.on_station)
        row(self.station,
            button("+", lambda: self.edit_channel(True), tip="Добави канал"),
            button("✎", lambda: self.edit_channel(False), tip="Редактирай"),
            button("−", self.remove_channel, tip="Премахни"))
        play = button("▶  Пусни", self.play, "big")
        stop = button("■  Стоп", self.stop, "big")
        play.set_size_request(130, -1)
        stop.set_size_request(130, -1)
        row(play, stop)

        add(title("Сила на звука"))
        self.volume = slider(0, 100, self.settings.get("volume", 80), self.set_volume)
        add(self.volume)
        self.set_volume(self.volume.get_value())
        add(title("Предусилване"))
        self.preamp = slider(-20, 20, self.settings.get("preamp", 0), lambda _v: self.apply_eq())
        self.preamp.add_mark(0, Gtk.PositionType.BOTTOM, "0")
        add(self.preamp)
        self.eq_button = button("", self.toggle_eq)
        row(self.eq_button, button("Нулирай", self.reset_eq), button("Запази", self.save_settings))

        add(title("Еквалайзер"))
        bands = Gtk.Box(homogeneous=True)
        saved = self.settings.get("bands", [])
        self.bands = []
        for i, freq in enumerate(FREQS):
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            top = Gtk.Label(label=f"{freq / 1000:.0f}k" if freq >= 1000 else str(freq))
            value = Gtk.Label()
            for label in (top, value):
                label.get_style_context().add_class("band")

            def changed(v, lbl=value):
                lbl.set_text(f"{v:+.0f}")
                self.apply_eq()

            s = slider(-20, 12, saved[i] if i < len(saved) else 0, changed, vertical=True)
            s.set_size_request(-1, 100)
            value.set_text(f"{s.get_value():+.0f}")
            self.bands.append(s)
            for w in (top, s, value):
                column.pack_start(w, False, False, 0)
            bands.pack_start(column, True, True, 0)
        add(bands)

        self.eq_led = Led("#ff0a0a", "#4a1218")
        self.state_led = Led("#7cff00", "#173d22")
        self.status = Gtk.Label(label="Изберете канал", max_width_chars=28, ellipsize=3)
        eq_text = Gtk.Label(label="EQ")
        eq_text.get_style_context().add_class("eqtext")
        self.status.get_style_context().add_class("status")
        row(eq_text, self.eq_led, self.state_led, self.status)
        self.apply_eq()

        last = self.settings.get("country")
        self.country.set_active_id(last if last in self.channels else next(iter(self.channels)))

    # --- канали ---
    def fill_stations(self, select=None):
        self.filling = True
        self.station.remove_all()
        for n, name in enumerate(self.channels[self.country.get_active_id()], 1):
            self.station.append(name, (f"F{n}: " if n <= 9 else "") + name)
        if select:
            self.station.set_active_id(select)
        self.filling = False

    def on_station(self, _combo):
        name = self.station.get_active_id()
        if self.filling or not name:
            return
        self.name = name
        self.urls = self.channels[self.country.get_active_id()][name]
        self.index = 0
        self.play()

    def edit_channel(self, new):
        country = self.country.get_active_id()
        old = None if new else self.station.get_active_id()
        if not new and not old:
            self.status.set_text("Първо изберете канал")
            return
        dialog = Gtk.Dialog(title="Нов канал" if new else "Редактиране",
                            transient_for=self, modal=True)
        dialog.add_buttons("Отказ", Gtk.ResponseType.CANCEL, "Запази", Gtk.ResponseType.OK)
        name = Gtk.Entry(placeholder_text="Име", text=old or "")
        url = Gtk.Entry(placeholder_text="Адрес (резервните – след интервал)", width_chars=60,
                        text=" ".join(self.channels[country][old]) if old else "")
        content = dialog.get_content_area()
        content.set_spacing(6)
        content.add(name)
        content.add(url)
        dialog.show_all()
        ok = dialog.run() == Gtk.ResponseType.OK
        title_, urls = name.get_text().strip(), url.get_text().split()
        dialog.destroy()
        if not (ok and title_ and urls):
            return
        items = list(self.channels[country].items())
        if old:
            items = [(title_, urls) if k == old else (k, v) for k, v in items]
        else:
            items.append((title_, urls))
        self.channels[country] = dict(items)
        save("channels.json", self.channels)
        self.fill_stations(title_)

    def remove_channel(self):
        country, name = self.country.get_active_id(), self.station.get_active_id()
        if not name:
            return
        dialog = Gtk.MessageDialog(transient_for=self, modal=True,
                                   buttons=Gtk.ButtonsType.YES_NO, text=f"Да премахна ли {name}?")
        yes = dialog.run() == Gtk.ResponseType.YES
        dialog.destroy()
        if yes:
            del self.channels[country][name]
            save("channels.json", self.channels)
            self.fill_stations()

    # --- възпроизвеждане ---
    def play(self):
        if not self.urls:
            return
        self.index %= len(self.urls)
        if "ertflix.gr" in self.urls[self.index]:
            self.stop()
            webbrowser.open(self.urls[self.index])
            self.status.set_text("Отворено в браузъра")
            return
        self.wanted, self.failures = True, 0
        self.status.set_text(f"Зареждане: {self.name}")
        self.connect_stream()

    def reset_stream(self):
        if self.retry_id:
            GLib.source_remove(self.retry_id)
            self.retry_id = 0
        self.player.set_state(Gst.State.NULL)
        self.state_led.set_on(False)

    def connect_stream(self):
        self.retry_id = 0
        self.reset_stream()
        self.position, self.progress = -1, time.monotonic()
        self.player.set_property("uri", self.urls[self.index])
        result = self.player.set_state(Gst.State.PLAYING)
        self.live = result == Gst.StateChangeReturn.NO_PREROLL
        return False

    def reconnect(self):
        if not self.wanted or self.retry_id:
            return
        self.reset_stream()
        self.failures += 1
        self.index = (self.index + 1) % len(self.urls)  # редува резервните адреси
        delay = min(2 * self.failures, 15)
        self.status.set_text(f"{self.name}: няма сигнал, опит след {delay} с")
        self.retry_id = GLib.timeout_add_seconds(delay, self.connect_stream)

    def stop(self):
        self.wanted = False
        self.reset_stream()
        self.status.set_text("Спряно")

    def on_source(self, _playbin, source):
        for prop, value in (("user-agent", "Mozilla/5.0"), ("timeout", 10)):
            if source.find_property(prop):
                source.set_property(prop, value)

    def on_message(self, _bus, message):
        if message.type in (Gst.MessageType.ERROR, Gst.MessageType.EOS):
            self.reconnect()
        elif message.type == Gst.MessageType.BUFFERING and self.wanted and not self.live:
            if not self.retry_id:
                full = message.parse_buffering() >= 100
                self.player.set_state(Gst.State.PLAYING if full else Gst.State.PAUSED)
        elif message.type == Gst.MessageType.CLOCK_LOST:
            self.player.set_state(Gst.State.PAUSED)
            self.player.set_state(Gst.State.PLAYING)

    def check_state(self):
        """Пази от тихо замръзване: ако картината не напредва, свързва отново."""
        if not self.wanted or self.retry_id:
            return True
        ok, position = self.player.query_position(Gst.Format.TIME)
        now = time.monotonic()
        if ok and position > 0 and position != self.position:
            if self.position >= 0:
                self.failures = 0
                self.state_led.set_on(True)
                self.status.set_text(self.name)
            self.position, self.progress = position, now
        elif now - self.progress > STALL:
            self.reconnect()
        return True

    # --- еквалайзер ---
    def apply_eq(self):
        if not hasattr(self, "eq_led"):
            return
        preamp = self.preamp.get_value() if self.eq_on else 0
        self.pre.set_property("volume", 10 ** (preamp / 20))
        for i, s in enumerate(self.bands):
            self.eq.set_property(f"band{i}", s.get_value() if self.eq_on else 0.0)
        self.eq_button.set_label("Еквалайзер: вкл." if self.eq_on else "Еквалайзер: изкл.")
        self.eq_led.set_on(self.eq_on)

    def set_volume(self, value):
        self.player.set_property("volume", (value / 100) ** 3)

    def toggle_eq(self):
        self.eq_on = not self.eq_on
        self.apply_eq()

    def reset_eq(self):
        for s in [self.preamp] + self.bands:
            s.set_value(0)

    def save_settings(self):
        save("settings.json", {
            "volume": self.volume.get_value(), "preamp": self.preamp.get_value(),
            "bands": [s.get_value() for s in self.bands], "eq_on": self.eq_on,
            "country": self.country.get_active_id()})
        self.status.set_text("Настройките са запазени")

    # --- прозорец ---
    def toggle_panel(self):
        show = not self.panel.get_visible()
        self.panel.set_visible(show)
        self.handle.set_label("❯" if show else "❮")

    def toggle_full(self):
        self.is_full = not self.is_full
        if self.is_full:
            self.was_visible = self.panel.get_visible()
            self.panel.hide()
            self.handle.hide()
            self.fullscreen()
        else:
            self.unfullscreen()
            self.handle.show()
            self.panel.set_visible(self.was_visible)

    def on_click(self, _widget, event):
        if event.type == Gdk.EventType._2BUTTON_PRESS:
            self.toggle_full()

    def on_key(self, _widget, event):
        key = Gdk.keyval_name(event.keyval)
        if key in ("f", "F", "F11") or (key == "Escape" and self.is_full):
            self.toggle_full()
        elif key == "Tab" and not self.is_full:
            self.toggle_panel()
        elif key == "space":
            self.stop() if self.wanted else self.play()
        elif key in [f"F{n}" for n in range(1, 10)]:
            self.station.set_active(int(key[1:]) - 1)
        else:
            return False
        return True

    def quit(self, *_):
        self.wanted = False
        self.reset_stream()
        Gtk.main_quit()


def install():
    target = Path.home() / ".local/share/applications/balkan-tv.desktop"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "[Desktop Entry]\nType=Application\nName=Балкан ТВ\n"
        f'Exec=python3 "{Path(__file__).resolve()}"\n'
        "Icon=multimedia-video-player\nTerminal=false\nCategories=AudioVideo;Video;TV;\n",
        encoding="utf-8")
    print("Добавено в менюто:", target)


if __name__ == "__main__":
    if "--install" in sys.argv:
        install()
    else:
        Player().show_all()
        Gtk.main()

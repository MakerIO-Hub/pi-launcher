#!/usr/bin/env python3
import os
import sys
import json
import math
import time
import glob
import fcntl
import struct
import signal
import select
import random
import threading
import subprocess
import xml.etree.ElementTree as ET
from array import array
from datetime import datetime
import pygame

DATA_DIR = os.path.expanduser("~/.local/share/retro-launcher")
ICONS_DIR = os.path.join(DATA_DIR, "icons")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
CARDS_PATH = os.path.join(DATA_DIR, "cards.json")
PADMAP_PATH = os.path.join(DATA_DIR, "controller_map.json")
ES_INPUT_PATH = os.path.expanduser("~/.emulationstation/es_input.cfg")
RA_JOYPAD_DIR = "/opt/retropie/configs/all/retroarch-joypads"

DEFAULT_CARDS = [
    {
        "id": "retropie",
        "title": "RetroPie",
        "subtitle": "Retro Gaming Console",
        "accent": [147, 51, 234],
        "icon": "retropie.png",
        "action": "retropie",
    },
    {
        "id": "desktop",
        "title": "Raspberry Pi OS",
        "subtitle": "Desktop Mode",
        "accent": [16, 185, 129],
        "icon": "desktop.png",
        "action": "desktop",
    },
]

PAD_STEPS = [
    ("up", "D-Pad UP"),
    ("down", "D-Pad DOWN"),
    ("left", "D-Pad LEFT"),
    ("right", "D-Pad RIGHT"),
    ("a", "Button A (Confirm / Bottom)"),
    ("b", "Button B (Back / Right)"),
    ("x", "Button X (Top)"),
    ("y", "Button Y (Left)"),
    ("pageup", "L1 (Left Shoulder)"),
    ("pagedown", "R1 (Right Shoulder)"),
    ("l2", "L2 (Left Trigger)"),
    ("r2", "R2 (Right Trigger)"),
    ("select", "SELECT Button"),
    ("start", "START Button"),
]

SS_TIMES = [0, 10, 30, 60, 120, 180]
SS_TIME_LABELS = ["Off", "10s", "30s", "1m", "2m", "3m"]
SS_STYLES = ["Starfield Clock", "Bouncing Logos", "Synthwave Grid", "Dim Night Clock"]

DAYS_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS_SHORT = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def load_cards():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(CARDS_PATH):
        try:
            with open(CARDS_PATH, "w") as f:
                json.dump(DEFAULT_CARDS, f, indent=2)
        except Exception:
            pass
    try:
        with open(CARDS_PATH, "r") as f:
            raw = json.load(f)
        if not isinstance(raw, list) or not raw:
            raw = DEFAULT_CARDS
    except Exception:
        raw = DEFAULT_CARDS

    cards = []
    for i, c in enumerate(raw):
        if not isinstance(c, dict):
            continue
        icon_p = str(c.get("icon", ""))
        if icon_p and not os.path.isabs(icon_p):
            icon_p = os.path.join(ICONS_DIR, icon_p)
        acc = c.get("accent", [139, 92, 246])
        if not isinstance(acc, (list, tuple)) or len(acc) < 3:
            acc = [139, 92, 246]
        cards.append({
            "id": str(c.get("id", f"card_{i}")),
            "title": str(c.get("title", "App")),
            "subtitle": str(c.get("subtitle", "")),
            "accent": (int(acc[0]), int(acc[1]), int(acc[2])),
            "icon": icon_p,
            "action": str(c.get("action", "cmd")),
            "cmd": c.get("cmd", []),
        })
    return cards if cards else [dict(x, icon=os.path.join(ICONS_DIR, x["icon"]), accent=tuple(x["accent"])) for x in DEFAULT_CARDS]


def save_card_order(cards):
    try:
        with open(CARDS_PATH, "r") as f:
            raw = json.load(f)
        if not isinstance(raw, list):
            return
        by_id = {str(item.get("id")): item for item in raw if isinstance(item, dict)}
        ordered = [by_id[c["id"]] for c in cards if c["id"] in by_id]
        for item in raw:
            if isinstance(item, dict) and item not in ordered:
                ordered.append(item)
        with open(CARDS_PATH, "w") as f:
            json.dump(ordered, f, indent=2)
    except Exception:
        pass


def load_settings():
    defaults = {
        "ui_sfx": True,
        "auto_launch": True,
        "last_card_id": "retropie",
        "ss_time_idx": 2,
        "ss_style_idx": 0,
    }
    try:
        with open(SETTINGS_PATH, "r") as f:
            data = json.load(f)
            defaults["ui_sfx"] = bool(data.get("ui_sfx", True))
            defaults["auto_launch"] = bool(data.get("auto_launch", True))
            defaults["last_card_id"] = str(data.get("last_card_id", "retropie"))
            defaults["ss_time_idx"] = max(0, min(len(SS_TIMES) - 1, int(data.get("ss_time_idx", 2))))
            defaults["ss_style_idx"] = max(0, min(len(SS_STYLES) - 1, int(data.get("ss_style_idx", 0))))
    except Exception:
        pass
    return defaults


def save_settings(cfg):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(SETTINGS_PATH, "w") as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass


def load_pad_maps():
    try:
        with open(PADMAP_PATH, "r") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_controller_configs(dev_name, dev_guid, mapped):
    os.makedirs(DATA_DIR, exist_ok=True)
    all_maps = load_pad_maps()
    all_maps[dev_name] = mapped
    with open(PADMAP_PATH, "w") as f:
        json.dump(all_maps, f, indent=2)

    es_dir = os.path.dirname(ES_INPUT_PATH)
    os.makedirs(es_dir, exist_ok=True)
    if os.path.exists(ES_INPUT_PATH):
        try:
            tree = ET.parse(ES_INPUT_PATH)
            root = tree.getroot()
        except Exception:
            root = ET.Element("inputList")
            tree = ET.ElementTree(root)
    else:
        root = ET.Element("inputList")
        tree = ET.ElementTree(root)

    for cfg_el in list(root.findall("inputConfig")):
        dn = cfg_el.get("deviceName", "")
        dg = cfg_el.get("deviceGUID", "")
        if dn == dev_name or (dev_guid and dg == dev_guid):
            root.remove(cfg_el)

    new_cfg = ET.SubElement(root, "inputConfig", {
        "type": "joystick",
        "deviceName": dev_name,
        "deviceGUID": dev_guid or "-1",
    })
    es_allowed = {"up", "down", "left", "right", "a", "b", "x", "y", "pageup", "pagedown", "select", "start"}
    for key, info in mapped.items():
        if key not in es_allowed:
            continue
        ET.SubElement(new_cfg, "input", {
            "name": key,
            "type": info["type"],
            "id": str(info["id"]),
            "value": str(info["value"]),
        })
    try:
        ET.indent(tree, space="  ")
    except Exception:
        pass
    tree.write(ES_INPUT_PATH, encoding="utf-8", xml_declaration=True)

    os.makedirs(RA_JOYPAD_DIR, exist_ok=True)
    safe_name = "".join(c if c not in '/\\:*?"<>|' else "_" for c in dev_name)
    ra_path = os.path.join(RA_JOYPAD_DIR, f"{safe_name}.cfg")

    preserved_analog = []
    if os.path.exists(ra_path):
        try:
            with open(ra_path, "r") as f:
                for line in f:
                    if any(k in line for k in ("_l_x_", "_l_y_", "_r_x_", "_r_y_", "input_l3", "input_r3")):
                        preserved_analog.append(line.strip())
        except Exception:
            pass

    vid, pid = None, None
    if dev_guid and len(dev_guid) >= 20:
        try:
            vid = int.from_bytes(bytes.fromhex(dev_guid[8:12]), "little")
            pid = int.from_bytes(bytes.fromhex(dev_guid[16:20]), "little")
        except Exception:
            pass

    def fmt_ra(key_prefix, info):
        t, idx, val = info["type"], info["id"], int(info["value"])
        if t == "button":
            return f'{key_prefix}_btn = "{idx}"'
        if t == "hat":
            hmap = {1: "up", 2: "right", 4: "down", 8: "left"}
            return f'{key_prefix}_btn = "h{idx}{hmap.get(val, "up")}"'
        if t == "axis":
            return f'{key_prefix}_axis = "{"+" if val > 0 else "-"}{idx}"'
        return None

    ra_key_map = {
        "up": "input_up", "down": "input_down", "left": "input_left", "right": "input_right",
        "a": "input_a", "b": "input_b", "x": "input_x", "y": "input_y",
        "pageup": "input_l", "pagedown": "input_r", "l2": "input_l2", "r2": "input_r2",
        "select": "input_select", "start": "input_start",
    }
    hotkey_map = {
        "select": "input_enable_hotkey", "start": "input_exit_emulator",
        "x": "input_menu_toggle", "pagedown": "input_save_state", "pageup": "input_load_state",
        "right": "input_state_slot_increase", "left": "input_state_slot_decrease", "b": "input_reset",
    }

    lines = [f'input_device = "{dev_name}"', 'input_driver = "udev"']
    if vid is not None and pid is not None:
        lines.extend([f'input_vendor_id = "{vid}"', f'input_product_id = "{pid}"'])
    for k, prefix in ra_key_map.items():
        if k in mapped:
            ln = fmt_ra(prefix, mapped[k])
            if ln:
                lines.append(ln)
    for k, prefix in hotkey_map.items():
        if k in mapped:
            ln = fmt_ra(prefix, mapped[k])
            if ln:
                lines.append(ln)
    lines.extend(preserved_analog)

    with open(ra_path, "w") as f:
        f.write("\n".join(lines) + "\n")


def make_tone(freq_start, freq_end, duration_s, volume=0.22):
    sr = 44100
    n = int(sr * duration_s)
    buf = array("h")
    phase = 0.0
    for i in range(n):
        t = i / max(1, n - 1)
        freq = freq_start + (freq_end - freq_start) * t
        env = math.sin(min(1.0, t * 10.0) * math.pi * 0.5) * math.exp(-4.5 * t)
        phase += 2.0 * math.pi * freq / sr
        sample = int(32767 * volume * env * math.sin(phase))
        buf.append(max(-32768, min(32767, sample)))
    return pygame.mixer.Sound(buffer=buf)


def init_ui_sounds():
    try:
        pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)
        return make_tone(540, 760, 0.065, 0.18), make_tone(523, 784, 0.14, 0.24)
    except Exception:
        return None, None


def get_font(size, bold=False):
    path = pygame.font.match_font("dejavusans,liberationsans,notosans,freesans", bold=bold)
    if path:
        return pygame.font.Font(path, max(10, int(size)))
    return pygame.font.SysFont(None, max(12, int(size)), bold=bold)


def load_scaled_icon(path, max_dim):
    if not path or not os.path.exists(path):
        return None
    try:
        img = pygame.image.load(path).convert_alpha()
        iw, ih = img.get_size()
        scale = min(max_dim / max(1, iw), max_dim / max(1, ih))
        return pygame.transform.smoothscale(img, (max(1, int(iw * scale)), max(1, int(ih * scale))))
    except Exception:
        return None


def short_pad_name(raw):
    name = raw.strip()
    for p in ("Google LLC ", "Sony Interactive Entertainment ", "Microsoft ", "8BitDo ", "Nintendo "):
        if name.startswith(p):
            name = name[len(p):]
    name = name.replace(" Controller", "").replace(" Wireless", "")
    return (name[:11] + "…") if len(name) > 12 else (name or "Gamepad")


def get_backlight_pct():
    for d in glob.glob("/sys/class/backlight/*"):
        bp = os.path.join(d, "brightness")
        mp = os.path.join(d, "max_brightness")
        if os.path.exists(bp) and os.path.exists(mp):
            try:
                cur = int(open(bp).read().strip())
                mx = max(1, int(open(mp).read().strip()))
                return int(round((cur / mx) * 100)), bp, mx
            except Exception:
                pass
    return None, None, None


def set_backlight_pct(target_pct):
    pct, bp, mx = get_backlight_pct()
    if pct is None or not bp:
        return None
    new_pct = max(10, min(100, int(target_pct)))
    val = max(1, int(round((new_pct / 100.0) * mx)))
    try:
        with open(bp, "w") as f:
            f.write(str(val))
        return new_pct
    except Exception:
        return pct


def change_brightness(delta):
    pct, _, _ = get_backlight_pct()
    if pct is None:
        return None
    return set_backlight_pct(pct + delta)


def read_sys_stats():
    ip_str, temp_str, vol_str, tv_mode, low_power = "", "--°C", "--%", False, False
    try:
        out = subprocess.check_output(["hostname", "-I"], timeout=1).decode().strip()
        parts = out.split()
        v4 = [p for p in parts if "." in p]
        ip_str = v4[0] if v4 else (parts[0][:15] if parts else "")
    except Exception:
        pass
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            temp_str = f"{int(f.read().strip()) / 1000.0:.0f}°C"
    except Exception:
        pass
    try:
        out = subprocess.check_output(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], timeout=1).decode()
        for part in out.split():
            try:
                vol_str = f"{int(round(float(part) * 100))}%"
                break
            except ValueError:
                continue
    except Exception:
        pass
    try:
        if "video=DSI-1:d" in open("/proc/cmdline").read():
            tv_mode = True
        if not tv_mode:
            for p in glob.glob("/sys/class/drm/card*-HDMI-A-*/status"):
                if open(p).read().strip() == "connected":
                    tv_mode = True
                    break
    except Exception:
        pass
    try:
        out = subprocess.check_output(["vcgencmd", "get_throttled"], timeout=1).decode().strip()
        if "=" in out:
            val = int(out.split("=")[-1], 16)
            if (val & 0x1) or (val & 0x10000):
                low_power = True
    except Exception:
        pass
    return ip_str, temp_str, vol_str, tv_mode, low_power


def change_volume(delta):
    try:
        sign = "+" if delta > 0 else "-"
        subprocess.run(
            ["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", f"{abs(delta)}%{sign}"],
            timeout=1, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def get_js_select_start_indices(fd, pad_maps):
    name = ""
    try:
        nbuf = bytearray(128)
        fcntl.ioctl(fd, 0x80806A13, nbuf)
        name = nbuf.split(b"\x00")[0].decode(errors="ignore").strip()
    except Exception:
        pass

    if name in pad_maps:
        mp = pad_maps[name]
        si = mp.get("select", {}).get("id") if mp.get("select", {}).get("type") == "button" else None
        st = mp.get("start", {}).get("id") if mp.get("start", {}).get("type") == "button" else None
        if si is not None and st is not None:
            return int(si), int(st)

    try:
        buf = array("H", [0] * 512)
        fcntl.ioctl(fd, 0x84006A34, buf)
        sel_idx, start_idx = None, None
        for idx, code in enumerate(buf):
            if code in (314, 158) and sel_idx is None:
                sel_idx = idx
            elif code == 315 and start_idx is None:
                start_idx = idx
        if sel_idx is not None and start_idx is not None:
            return sel_idx, start_idx
    except Exception:
        pass

    return 6, 7


def wait_with_gamepad_exit(proc):
    pad_maps = load_pad_maps()
    fds = {}
    hold_since = None
    last_scan = 0.0

    def scan_js():
        for path in glob.glob("/dev/input/js*"):
            if path in [v[0] for v in fds.values()]:
                continue
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
                si, st = get_js_select_start_indices(fd, pad_maps)
                if si is not None and st is not None:
                    fds[fd] = [path, si, st, set()]
                else:
                    os.close(fd)
            except Exception:
                pass

    try:
        while proc.poll() is None:
            now = time.time()
            if now - last_scan > 2.0:
                scan_js()
                last_scan = now
            if fds:
                rlist, _, _ = select.select(list(fds.keys()), [], [], 0.1)
                for fd in rlist:
                    try:
                        while True:
                            data = os.read(fd, 8)
                            if len(data) < 8:
                                break
                            _, val, ev_type, num = struct.unpack("IhBB", data)
                            if (ev_type & ~0x80) == 1:
                                pressed = fds[fd][3]
                                if val:
                                    pressed.add(num)
                                else:
                                    pressed.discard(num)
                    except BlockingIOError:
                        pass
                    except OSError:
                        fds.pop(fd, None)
                        try:
                            os.close(fd)
                        except Exception:
                            pass
                if any((v[1] in v[3] and v[2] in v[3]) for v in fds.values()):
                    if hold_since is None:
                        hold_since = time.time()
                    elif time.time() - hold_since >= 0.6:
                        try:
                            os.killpg(proc.pid, signal.SIGTERM)
                        except Exception:
                            proc.terminate()
                        break
                else:
                    hold_since = None
            else:
                time.sleep(0.2)
        proc.wait(timeout=5)
    except Exception:
        pass
    finally:
        for fd in list(fds.keys()):
            try:
                os.close(fd)
            except Exception:
                pass


def lerp_color(c1, c2, t):
    return (c1[0] + (c2[0] - c1[0]) * t, c1[1] + (c2[1] - c1[1]) * t, c1[2] + (c2[2] - c1[2]) * t)


def draw_dynamic_bg(surf, w, h, accent):
    base_top, base_bot = (11, 14, 24), (18, 24, 42)
    top = tuple(int(base_top[k] * 0.90 + accent[k] * 0.10) for k in range(3))
    bot = tuple(int(base_bot[k] * 0.78 + accent[k] * 0.22) for k in range(3))
    step = 6
    for y in range(0, h, step):
        r = y / max(1, h)
        c = tuple(int(top[k] + (bot[k] - top[k]) * r) for k in range(3))
        pygame.draw.rect(surf, c, (0, y, w, step))


def draw_fallback_icon(surf, cx, cy, s, color):
    pygame.draw.circle(surf, color, (cx, cy), int(28 * s), width=max(2, int(3 * s)))


def draw_badge_row(surf, items, start_right, cy, s, font):
    rx = start_right
    ph = int(26 * s)
    y = cy - ph // 2
    for text, dot_col, kind in items:
        is_warn = (kind == "warn")
        txt_col = (254, 243, 199) if is_warn else (235, 240, 250)
        bg_col = (88, 52, 12) if is_warn else (26, 34, 54)
        bd_col = (245, 158, 11) if is_warn else (52, 65, 98)

        txt = font.render(text, True, txt_col)
        pw = txt.get_width() + int(24 * s)
        rx -= pw
        pill = pygame.Rect(rx, y, pw, ph)
        pygame.draw.rect(surf, bg_col, pill, border_radius=ph // 2)
        pygame.draw.rect(surf, bd_col, pill, width=1, border_radius=ph // 2)

        ix, iy = rx + int(11 * s), cy
        if is_warn:
            r = max(4, int(5 * s))
            pygame.draw.polygon(surf, dot_col, [(ix, iy - r), (ix - r, iy + r - 1), (ix + r, iy + r - 1)])
        else:
            pygame.draw.circle(surf, dot_col, (ix, iy), max(3, int(3.5 * s)))
        surf.blit(txt, (rx + int(19 * s), y + (ph - txt.get_height()) // 2))
        rx -= int(6 * s)


def close_curtain():
    try:
        if os.path.exists("/tmp/retro-curtain.pid"):
            cpid = int(open("/tmp/retro-curtain.pid").read().strip())
            os.kill(cpid, signal.SIGTERM)
            os.remove("/tmp/retro-curtain.pid")
    except Exception:
        pass


def launch_card(card, cfg, snd_select):
    if cfg.get("ui_sfx", True) and snd_select:
        try:
            snd_select.play()
            time.sleep(0.16)
        except Exception:
            pass
    try:
        pygame.mixer.quit()
    except Exception:
        pass

    act = card["action"]
    if act == "desktop":
        close_curtain()
        pygame.quit()
        sys.exit(0)

    cfg["last_card_id"] = card["id"]
    save_settings(cfg)

    env = os.environ.copy()
    env.pop("WAYLAND_DISPLAY", None)
    env["DISPLAY"] = ":0"
    env["SDL_VIDEODRIVER"] = "x11"

    try:
        subprocess.Popen([sys.executable, os.path.expanduser("~/.local/bin/retro-curtain.py")], env=env)
        time.sleep(0.35)
    except Exception:
        pass

    pygame.quit()

    if act == "retropie":
        subprocess.run(["/opt/retropie/supplementary/emulationstation/emulationstation"], env=env)
    elif act == "cmd" and card.get("cmd"):
        proc = subprocess.Popen(card["cmd"], env=env, start_new_session=True)
        wait_with_gamepad_exit(proc)

    os.execv(sys.executable, [sys.executable, os.path.abspath(__file__), "--no-countdown"])


def main():
    os.environ.setdefault("SDL_VIDEODRIVER", "x11")
    os.environ.pop("WAYLAND_DISPLAY", None)

    no_countdown = ("--no-countdown" in sys.argv)
    cfg = load_settings()
    cards = load_cards()
    pad_maps = load_pad_maps()

    pygame.init()
    pygame.joystick.init()
    pygame.mouse.set_visible(True)
    snd_move, snd_select = init_ui_sounds()

    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    close_curtain()
    pygame.display.set_caption("Pi Launcher")
    W, H = screen.get_size()
    S = min(W / 800.0, H / 480.0)

    icon_cache = {}
    for c in cards:
        p = c.get("icon")
        icon_cache[c["id"]] = (load_scaled_icon(p, int(74 * S)), load_scaled_icon(p, int(88 * S)))

    ss_logos = []
    for lp in sorted(glob.glob(os.path.join(ICONS_DIR, "*.png"))):
        im = load_scaled_icon(lp, int(88 * S))
        if im:
            ss_logos.append(im)

    joysticks = {}
    for i in range(pygame.joystick.get_count()):
        try:
            j = pygame.joystick.Joystick(i)
            j.init()
            joysticks[j.get_instance_id()] = j
        except Exception:
            pass

    f_clock = get_font(22 * S, bold=True)
    f_date = get_font(12 * S)
    f_badge = get_font(11 * S, bold=True)
    f_title = get_font(24 * S, bold=True)
    f_sub = get_font(14 * S)
    f_btn = get_font(13 * S, bold=True)
    f_hint = get_font(12 * S)
    f_modal_t = get_font(19 * S, bold=True)
    f_modal_i = get_font(14 * S, bold=True)
    f_osk = get_font(14 * S, bold=True)
    f_about = get_font(12 * S)
    f_about_b = get_font(12 * S, bold=True)
    f_ss_clock = get_font(68 * S, bold=True)
    f_ss_date = get_font(18 * S)

    sel_card = 0
    for idx, c in enumerate(cards):
        if c["id"] == cfg.get("last_card_id"):
            sel_card = idx
            break

    row = 0
    sel_bar = 0
    last_nav = 0.0
    reorder_mode = False

    modal = None  # None | "settings" | "power" | "net" | "osk" | "cfg_pad" | "about"
    sel_set = 0
    sel_pow = 0
    toast_msg = ""
    toast_until = 0.0

    net_tab = 0
    net_sel = 0
    net_msg = "Ready"
    bt_devices = []
    wifi_nets = []

    osk_ssid = ""
    osk_text = ""
    osk_shift = False
    osk_sym = False
    osk_r, osk_c = 0, 0

    wiz_joy = None
    wiz_step = 0
    wiz_mapped = {}
    wiz_rest_axes = {}
    wiz_cooldown = 0.0

    ss_active = False
    last_activity = time.time()
    saved_bri_before_ss = None
    stars = [[random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(0.2, 1.0)] for _ in range(75)]
    bounce_x, bounce_y = W * 0.35, H * 0.35
    bounce_vx, bounce_vy = 145.0 * S, 115.0 * S
    bounce_idx = 0

    def enter_screensaver():
        nonlocal ss_active, saved_bri_before_ss, bri_pct
        if ss_active:
            return
        ss_active = True
        if SS_STYLES[cfg.get("ss_style_idx", 0)] == "Dim Night Clock" and not tv_mode:
            cur_b, _, _ = get_backlight_pct()
            if cur_b is not None:
                saved_bri_before_ss = cur_b
                set_backlight_pct(15)
                bri_pct = 15

    def exit_screensaver():
        nonlocal ss_active, saved_bri_before_ss, last_activity, bri_pct
        if not ss_active:
            return
        ss_active = False
        last_activity = time.time()
        if saved_bri_before_ss is not None:
            set_backlight_pct(saved_bri_before_ss)
            bri_pct = saved_bri_before_ss
            saved_bri_before_ss = None
        play_move()

    def finish_reorder():
        nonlocal reorder_mode, toast_msg, toast_until
        save_card_order(cards)
        reorder_mode = False
        toast_msg = "Card order saved!"
        toast_until = time.time() + 2.5
        play_move()

    def move_selected_card(dx):
        nonlocal sel_card
        if len(cards) < 2:
            return
        new_i = (sel_card + dx) % len(cards)
        cards[sel_card], cards[new_i] = cards[new_i], cards[sel_card]
        card_scales[sel_card], card_scales[new_i] = card_scales[new_i], card_scales[sel_card]
        sel_card = new_i
        play_move()

    def start_pad_wizard():
        nonlocal modal, wiz_joy, wiz_step, wiz_mapped, wiz_rest_axes, wiz_cooldown, toast_msg, toast_until
        if not joysticks:
            toast_msg = "No Gamepad Connected!"
            toast_until = time.time() + 3.0
            return
        wiz_joy = next(iter(joysticks.values()))
        wiz_step = 0
        wiz_mapped = {}
        wiz_rest_axes = {}
        for ai in range(wiz_joy.get_numaxes()):
            try:
                wiz_rest_axes[ai] = wiz_joy.get_axis(ai)
            except Exception:
                wiz_rest_axes[ai] = 0.0
        wiz_cooldown = time.time() + 0.45
        modal = "cfg_pad"

    def finish_pad_wizard():
        nonlocal modal, pad_maps, toast_msg, toast_until
        try:
            dname = wiz_joy.get_name()
            dguid = wiz_joy.get_guid() if hasattr(wiz_joy, "get_guid") else "-1"
            save_controller_configs(dname, dguid, wiz_mapped)
            pad_maps = load_pad_maps()
            toast_msg = f"Saved mapping for {short_pad_name(dname)}!"
        except Exception as e:
            toast_msg = f"Save error: {str(e)[:28]}"
        toast_until = time.time() + 3.5
        modal = "settings"

    def wizard_capture(ev_type, ev_id, ev_val):
        nonlocal wiz_step, wiz_cooldown
        if time.time() < wiz_cooldown:
            return
        wiz_mapped[PAD_STEPS[wiz_step][0]] = {"type": ev_type, "id": ev_id, "value": ev_val}
        play_move()
        wiz_step += 1
        wiz_cooldown = time.time() + 0.35
        if wiz_step >= len(PAD_STEPS):
            finish_pad_wizard()

    def match_mapped_action(joy_name, ev_type, ev_id, ev_val):
        mp = pad_maps.get(joy_name)
        if not mp:
            return None
        for action, info in mp.items():
            if info.get("type") == ev_type and info.get("id") == ev_id and info.get("value") == ev_val:
                return action
        return None

    def get_osk_rows():
        if osk_sym:
            return [
                list("1234567890"),
                list("!@#$%^&*()"),
                list("-_=+[]{};:"),
                ["⇧", ".", ",", "/", "?", "'", '"', "⌫"],
                ["ABC", "SPACE", "CONNECT", "CANCEL"],
            ]
        return [
            list("1234567890"),
            list("QWERTYUIOP" if osk_shift else "qwertyuiop"),
            list("ASDFGHJKL" if osk_shift else "asdfghjkl"),
            ["⇧"] + list("ZXCVBNM" if osk_shift else "zxcvbnm") + ["⌫"],
            ["!@#", "SPACE", "CONNECT", "CANCEL"],
        ]

    def refresh_bt(scan=False):
        nonlocal bt_devices, net_msg
        def worker():
            nonlocal bt_devices, net_msg
            try:
                if scan:
                    net_msg = "Scanning Bluetooth (5s)..."
                    subprocess.run(["bluetoothctl", "--timeout", "5", "scan", "on"], timeout=7, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                out = subprocess.check_output(["bluetoothctl", "devices"], timeout=3).decode(errors="ignore")
                devs = []
                for line in out.splitlines():
                    parts = line.split(" ", 2)
                    if len(parts) >= 3 and parts[0] == "Device":
                        mac, name = parts[1], parts[2].strip()
                        conn = False
                        try:
                            info = subprocess.check_output(["bluetoothctl", "info", mac], timeout=2).decode(errors="ignore")
                            conn = ("Connected: yes" in info)
                        except Exception:
                            pass
                        devs.append((mac, name, conn))
                devs.sort(key=lambda x: (not x[2], x[1].lower()))
                bt_devices = devs
                net_msg = f"Found {len(devs)} device(s)"
            except Exception:
                net_msg = "Bluetooth check failed"
        threading.Thread(target=worker, daemon=True).start()

    def connect_bt(mac, name, connected):
        nonlocal net_msg
        def worker():
            nonlocal net_msg
            try:
                if connected:
                    net_msg = f"Disconnecting {name}..."
                    subprocess.run(["bluetoothctl", "disconnect", mac], timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    net_msg = f"Connecting {name}..."
                    subprocess.run(["bluetoothctl", "trust", mac], timeout=3, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    subprocess.run(["bluetoothctl", "pair", mac], timeout=6, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    res = subprocess.run(["bluetoothctl", "connect", mac], timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    net_msg = f"Connected {name}" if res.returncode == 0 else f"Failed: {name}"
                refresh_bt(False)
            except Exception:
                net_msg = "Bluetooth error"
        threading.Thread(target=worker, daemon=True).start()

    def refresh_wifi():
        nonlocal wifi_nets, net_msg
        def worker():
            nonlocal wifi_nets, net_msg
            try:
                net_msg = "Scanning Wi-Fi..."
                out = subprocess.check_output(
                    ["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list", "--rescan", "yes"],
                    timeout=8,
                ).decode(errors="ignore")
                seen = {}
                for line in out.splitlines():
                    parts = line.split(":")
                    if len(parts) < 4:
                        continue
                    act = (parts[0] == "yes")
                    ssid = parts[1].strip()
                    sig = int(parts[2]) if parts[2].isdigit() else 0
                    sec = parts[3].strip()
                    if not ssid:
                        continue
                    if ssid not in seen or act or sig > seen[ssid][1]:
                        seen[ssid] = (ssid, sig, sec, act)
                wifi_nets = sorted(seen.values(), key=lambda x: (not x[3], -x[1]))
                net_msg = f"Found {len(wifi_nets)} network(s)"
            except Exception:
                net_msg = "Wi-Fi scan failed"
        threading.Thread(target=worker, daemon=True).start()

    def connect_wifi(ssid, password=None):
        nonlocal net_msg, modal, osk_ssid, osk_text, osk_r, osk_c
        def worker():
            nonlocal net_msg, modal, osk_ssid, osk_text, osk_r, osk_c
            try:
                net_msg = f"Connecting to {ssid}..."
                if password is None:
                    res = subprocess.run(["nmcli", "con", "up", ssid], timeout=12, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if res.returncode != 0:
                        res = subprocess.run(["nmcli", "dev", "wifi", "connect", ssid], timeout=12, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if res.returncode == 0:
                        net_msg = f"Connected to {ssid}"
                        refresh_wifi()
                    else:
                        osk_ssid, osk_text, osk_r, osk_c = ssid, "", 1, 0
                        modal = "osk"
                        net_msg = f"Password required for {ssid}"
                else:
                    res = subprocess.run(["nmcli", "dev", "wifi", "connect", ssid, "password", password], timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    net_msg = f"Connected to {ssid}" if res.returncode == 0 else "Wrong password / Failed"
                    refresh_wifi()
            except Exception:
                net_msg = "Wi-Fi error"
        threading.Thread(target=worker, daemon=True).start()

    COUNTDOWN_TOTAL = 10.0
    countdown_active = (cfg.get("auto_launch", True) and not no_countdown)
    countdown_end = time.time() + COUNTDOWN_TOTAL

    base_cw = 286.0 * S
    base_ch = 228.0 * S
    step_x = base_cw + 28.0 * S
    anim_scroll = sel_card * step_x
    card_scales = [1.04 if i == sel_card else 0.90 for i in range(len(cards))]
    bg_accent = list(cards[sel_card]["accent"])

    ip_str, temp_str, vol_str, tv_mode, low_power = read_sys_stats()
    bri_pct, _, _ = get_backlight_pct()
    last_stats = time.time()
    prev_tick = time.time()

    clock = pygame.time.Clock()
    running = True

    def play_move():
        if cfg.get("ui_sfx", True) and snd_move:
            try:
                snd_move.play()
            except Exception:
                pass

    def mark_active():
        nonlocal countdown_active, last_activity
        countdown_active = False
        last_activity = time.time()

    while running:
        now = time.time()
        dt_sec = min(0.05, max(0.001, now - prev_tick))
        prev_tick = now

        if now - last_stats > 2.0:
            ip_str, temp_str, vol_str, tv_mode, low_power = read_sys_stats()
            if not ss_active:
                bri_pct, _, _ = get_backlight_pct()
            last_stats = now

        if toast_msg and now > toast_until:
            toast_msg = ""

        if countdown_active and now >= countdown_end:
            launch_card(cards[sel_card], cfg, snd_select)

        ss_sec = SS_TIMES[cfg.get("ss_time_idx", 2)]
        if not ss_active and ss_sec > 0 and not countdown_active and not reorder_mode and modal is None:
            if (now - last_activity) >= ss_sec:
                enter_screensaver()

        target_scroll = sel_card * step_x
        anim_scroll += (target_scroll - anim_scroll) * min(1.0, dt_sec * 12.0)

        for i in range(len(cards)):
            t_sc = 1.04 if (row == 0 and sel_card == i and modal is None) else 0.90
            card_scales[i] += (t_sc - card_scales[i]) * min(1.0, dt_sec * 14.0)

        bg_accent = list(lerp_color(bg_accent, cards[sel_card]["accent"], min(1.0, dt_sec * 6.0)))

        cy_center = H // 2 + int(2 * S)
        card_rects = []
        for i in range(len(cards)):
            sc = card_scales[i]
            cw, ch = int(base_cw * sc), int(base_ch * sc)
            cx = int(W // 2 + i * step_x - anim_scroll)
            card_rects.append(pygame.Rect(cx - cw // 2, cy_center - ch // 2, cw, ch))

        if reorder_mode:
            bar_labels = ["< Move Left", "Move Right >", "Done (Save)"]
            bw, bh, bgap = int(156 * S), int(36 * S), int(16 * S)
            bx0 = (W - (bw * 3 + bgap * 2)) // 2
            by0 = H - bh - int(34 * S)
            bar_rects = [pygame.Rect(bx0 + i * (bw + bgap), by0, bw, bh) for i in range(3)]
        else:
            bar_labels = ["Vol -", "Vol +", "Settings (Y)", "Power"]
            bw, bh, bgap = int(138 * S), int(36 * S), int(14 * S)
            bx0 = (W - (bw * 4 + bgap * 3)) // 2
            by0 = H - bh - int(34 * S)
            bar_rects = [pygame.Rect(bx0 + i * (bw + bgap), by0, bw, bh) for i in range(4)]

        # Settings Modal (11 items)
        smw, smh = int(450 * S), int(406 * S)
        s_rect = pygame.Rect((W - smw) // 2, (H - smh) // 2, smw, smh)
        bri_label = "N/A (TV Mode)" if (tv_mode or bri_pct is None) else f"{bri_pct}%  (◄ / ►)"
        s_items = [
            "Wi-Fi & Bluetooth",
            "Configure Controller",
            "Reorder Cards",
            f"Auto Launch (10s): {'On' if cfg.get('auto_launch', True) else 'Off'}",
            f"UI Sounds (SFX): {'On' if cfg.get('ui_sfx', True) else 'Off'}",
            f"Volume: {vol_str}  (◄ / ►)",
            f"Brightness: {bri_label}",
            f"Screensaver Time: {SS_TIME_LABELS[cfg.get('ss_time_idx', 2)]}  (◄ / ►)",
            f"Screensaver Style: {SS_STYLES[cfg.get('ss_style_idx', 0)]}  (◄ / ►)",
            "About Pi Launcher",
            "Close (B)",
        ]
        s_rects = [pygame.Rect(s_rect.x + int(20 * S), s_rect.y + int(42 * S) + i * int(32 * S), smw - int(40 * S), int(27 * S)) for i in range(len(s_items))]

        # About Modal
        amw, amh = int(610 * S), int(406 * S)
        a_rect = pygame.Rect((W - amw) // 2, (H - amh) // 2, amw, amh)
        a_back_rect = pygame.Rect(a_rect.centerx - int(90 * S), a_rect.bottom - int(44 * S), int(180 * S), int(32 * S))

        pmw, pmh = int(380 * S), int(235 * S)
        p_rect = pygame.Rect((W - pmw) // 2, (H - pmh) // 2, pmw, pmh)
        p_items = ["Reboot System", "Shutdown System", "Close Launcher (Desktop)", "Cancel (B)"]
        p_rects = [pygame.Rect(p_rect.x + int(22 * S), p_rect.y + int(54 * S) + i * int(42 * S), pmw - int(44 * S), int(35 * S)) for i in range(len(p_items))]

        nmw, nmh = int(560 * S), int(350 * S)
        n_rect = pygame.Rect((W - nmw) // 2, (H - nmh) // 2, nmw, nmh)
        tab_w = (nmw - int(56 * S)) // 2
        tab_rects = [
            pygame.Rect(n_rect.x + int(22 * S), n_rect.y + int(48 * S), tab_w, int(30 * S)),
            pygame.Rect(n_rect.x + int(34 * S) + tab_w, n_rect.y + int(48 * S), tab_w, int(30 * S)),
        ]
        if net_tab == 0:
            net_rows = [("__SCAN__", "Scan for Bluetooth Devices (5s)", False)] + [(m, f"{nm}  ({'Connected' if c else 'Paired/Found'})", c) for m, nm, c in bt_devices[:5]]
        else:
            net_rows = [("__SCAN__", "Rescan Wi-Fi Networks", False)] + [(ss, f"{ss}  ({sg}%{' • Active' if act else ''})", act) for ss, sg, sc, act in wifi_nets[:5]]
        n_item_rects = [pygame.Rect(n_rect.x + int(22 * S), n_rect.y + int(88 * S) + i * int(36 * S), nmw - int(44 * S), int(31 * S)) for i in range(len(net_rows))]

        omw, omh = int(600 * S), int(320 * S)
        o_rect = pygame.Rect((W - omw) // 2, (H - omh) // 2, omw, omh)
        osk_rows = get_osk_rows()
        osk_key_rects = []
        ky0, kh, kgap = o_rect.y + int(92 * S), int(36 * S), int(5 * S)
        for ri, rchars in enumerate(osk_rows):
            row_r = []
            tot_w = omw - int(36 * S)
            kw = (tot_w - kgap * (len(rchars) - 1)) // len(rchars)
            kx0 = o_rect.x + int(18 * S)
            for ci in range(len(rchars)):
                row_r.append(pygame.Rect(kx0 + ci * (kw + kgap), ky0 + ri * (kh + kgap), kw, kh))
            osk_key_rects.append(row_r)

        cmw, cmh = int(480 * S), int(260 * S)
        c_rect = pygame.Rect((W - cmw) // 2, (H - cmh) // 2, cmw, cmh)
        c_skip_rect = pygame.Rect(c_rect.x + int(40 * S), c_rect.bottom - int(54 * S), int(180 * S), int(36 * S))
        c_cancel_rect = pygame.Rect(c_rect.right - int(220 * S), c_rect.bottom - int(54 * S), int(180 * S), int(36 * S))

        def trigger_settings(idx, dx=1):
            nonlocal modal, net_sel, vol_str, bri_pct, reorder_mode, row
            play_move()
            if idx == 0:
                modal = "net"
                net_sel = 0
                refresh_bt(False)
                refresh_wifi()
            elif idx == 1:
                start_pad_wizard()
            elif idx == 2:
                modal = None
                row = 0
                reorder_mode = True
            elif idx == 3:
                cfg["auto_launch"] = not cfg.get("auto_launch", True)
                save_settings(cfg)
            elif idx == 4:
                cfg["ui_sfx"] = not cfg.get("ui_sfx", True)
                save_settings(cfg)
            elif idx == 5:
                change_volume(5 if dx >= 0 else -5)
                _, _, vol_str, _, _ = read_sys_stats()
            elif idx == 6:
                if not tv_mode:
                    new_b = change_brightness(10 if dx >= 0 else -10)
                    if new_b is not None:
                        bri_pct = new_b
            elif idx == 7:
                cfg["ss_time_idx"] = (cfg.get("ss_time_idx", 2) + (1 if dx >= 0 else -1)) % len(SS_TIMES)
                save_settings(cfg)
            elif idx == 8:
                cfg["ss_style_idx"] = (cfg.get("ss_style_idx", 0) + (1 if dx >= 0 else -1)) % len(SS_STYLES)
                save_settings(cfg)
            elif idx == 9:
                modal = "about"
            elif idx == 10:
                modal = None

        def trigger_power(idx):
            nonlocal modal
            play_move()
            if idx == 0:
                pygame.quit()
                subprocess.Popen(["systemctl", "reboot"])
                sys.exit(0)
            elif idx == 1:
                pygame.quit()
                subprocess.Popen(["systemctl", "poweroff"])
                sys.exit(0)
            elif idx == 2:
                pygame.quit()
                sys.exit(0)
            elif idx == 3:
                modal = None

        def trigger_net(idx):
            if idx >= len(net_rows):
                return
            play_move()
            key, _, _ = net_rows[idx]
            if net_tab == 0:
                if key == "__SCAN__":
                    refresh_bt(True)
                else:
                    for m, nm, c in bt_devices:
                        if m == key:
                            connect_bt(m, nm, c)
                            break
            else:
                if key == "__SCAN__":
                    refresh_wifi()
                else:
                    connect_wifi(key)

        def trigger_osk_key(ri, ci):
            nonlocal osk_text, osk_shift, osk_sym, modal
            play_move()
            k = osk_rows[ri][ci]
            if k == "⇧":
                osk_shift = not osk_shift
            elif k in ("!@#", "ABC"):
                osk_sym = not osk_sym
            elif k == "⌫":
                osk_text = osk_text[:-1]
            elif k == "SPACE":
                osk_text += " "
            elif k == "CONNECT":
                modal = "net"
                connect_wifi(osk_ssid, osk_text)
            elif k == "CANCEL":
                modal = "net"
            else:
                osk_text += k

        def trigger_bar(idx):
            nonlocal vol_str, modal, sel_set, sel_pow
            if reorder_mode:
                if idx == 0:
                    move_selected_card(-1)
                elif idx == 1:
                    move_selected_card(1)
                elif idx == 2:
                    finish_reorder()
                return
            play_move()
            if idx == 0:
                change_volume(-5)
                _, _, vol_str, _, _ = read_sys_stats()
            elif idx == 1:
                change_volume(5)
                _, _, vol_str, _, _ = read_sys_stats()
            elif idx == 2:
                modal = "settings"
                sel_set = 0
            elif idx == 3:
                modal = "power"
                sel_pow = 0

        def nav(dx, dy):
            nonlocal row, sel_card, sel_bar, sel_set, sel_pow, net_tab, net_sel, osk_r, osk_c, last_nav
            if now - last_nav < 0.16:
                return
            last_nav = now
            mark_active()

            if modal == "settings":
                if dy != 0:
                    sel_set = (sel_set + (1 if dy > 0 else -1)) % len(s_items)
                    play_move()
                elif dx != 0 and sel_set in (5, 6, 7, 8):
                    trigger_settings(sel_set, dx=dx)
                return
            if modal == "power":
                if dy != 0:
                    sel_pow = (sel_pow + (1 if dy > 0 else -1)) % len(p_items)
                    play_move()
                return
            if modal == "net":
                if dx != 0:
                    net_tab = 1 - net_tab
                    net_sel = 0
                    play_move()
                elif dy != 0 and net_rows:
                    net_sel = (net_sel + (1 if dy > 0 else -1)) % len(net_rows)
                    play_move()
                return
            if modal == "osk":
                if dy != 0:
                    osk_r = (osk_r + (1 if dy > 0 else -1)) % len(osk_rows)
                    osk_c = min(osk_c, len(osk_rows[osk_r]) - 1)
                    play_move()
                elif dx != 0:
                    osk_c = (osk_c + (1 if dx > 0 else -1)) % len(osk_rows[osk_r])
                    play_move()
                return
            if modal in ("cfg_pad", "about"):
                return

            if reorder_mode:
                if dx != 0:
                    move_selected_card(dx)
                return

            moved = False
            if dy < 0 and row != 0:
                row = 0
                moved = True
            elif dy > 0 and row != 1:
                row = 1
                moved = True
            elif dx != 0:
                if row == 0:
                    sel_card = (sel_card + dx) % len(cards)
                    moved = True
                else:
                    sel_bar = (sel_bar + dx) % 4
                    moved = True
            if moved:
                play_move()

        def handle_action(act):
            nonlocal modal, row, sel_set, osk_text
            if reorder_mode and act in ("a", "b"):
                finish_reorder()
                return
            if act == "a":
                if modal == "settings":
                    trigger_settings(sel_set, dx=1)
                elif modal == "about":
                    modal = "settings"
                    play_move()
                elif modal == "power":
                    trigger_power(sel_pow)
                elif modal == "net":
                    trigger_net(net_sel)
                elif modal == "osk":
                    trigger_osk_key(osk_r, osk_c)
                elif row == 0:
                    launch_card(cards[sel_card], cfg, snd_select)
                else:
                    trigger_bar(sel_bar)
            elif act == "b":
                if modal == "osk":
                    modal = "net"
                    play_move()
                elif modal in ("net", "about"):
                    modal = "settings"
                    play_move()
                elif modal is not None:
                    modal = None
                    play_move()
                elif row == 1:
                    row = 0
                    play_move()
            elif act == "x" and modal == "osk":
                osk_text = osk_text[:-1]
                play_move()
            elif act in ("y", "start") and modal in (None, "settings") and not reorder_mode:
                modal = None if modal == "settings" else "settings"
                sel_set = 0
                play_move()
            elif act == "pageup":
                if reorder_mode:
                    move_selected_card(-1)
                elif modal == "net":
                    nav(-1, 0)
                elif modal is None:
                    row = 0
                    nav(-1, 0)
            elif act == "pagedown":
                if reorder_mode:
                    move_selected_card(1)
                elif modal == "net":
                    nav(1, 0)
                elif modal is None:
                    row = 0
                    nav(1, 0)
            elif act in ("left", "right", "up", "down"):
                dx = -1 if act == "left" else (1 if act == "right" else 0)
                dy = -1 if act == "up" else (1 if act == "down" else 0)
                nav(dx, dy)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.JOYDEVICEADDED:
                try:
                    j = pygame.joystick.Joystick(event.device_index)
                    j.init()
                    joysticks[j.get_instance_id()] = j
                except Exception:
                    pass
            elif event.type == pygame.JOYDEVICEREMOVED:
                joysticks.pop(event.instance_id, None)
            else:
                if ss_active:
                    wake = False
                    if event.type in (pygame.KEYDOWN, pygame.JOYBUTTONDOWN):
                        wake = True
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        wake = True
                    elif event.type == pygame.JOYHATMOTION and event.value != (0, 0):
                        wake = True
                    elif event.type == pygame.JOYAXISMOTION and abs(event.value) > 0.65:
                        wake = True
                    if wake:
                        exit_screensaver()
                    continue

                if event.type == pygame.KEYDOWN:
                    mark_active()
                    if modal == "cfg_pad":
                        if event.key == pygame.K_SPACE:
                            wiz_step += 1
                            wiz_cooldown = time.time() + 0.30
                            play_move()
                            if wiz_step >= len(PAD_STEPS):
                                finish_pad_wizard()
                        elif event.key == pygame.K_ESCAPE:
                            modal = "settings"
                            play_move()
                    elif modal == "osk" and event.unicode and event.unicode.isprintable() and event.key not in (pygame.K_RETURN, pygame.K_ESCAPE):
                        osk_text += event.unicode
                    elif modal == "osk" and event.key == pygame.K_BACKSPACE:
                        osk_text = osk_text[:-1]
                    elif event.key == pygame.K_LEFT:
                        nav(-1, 0)
                    elif event.key == pygame.K_RIGHT:
                        nav(1, 0)
                    elif event.key == pygame.K_UP:
                        nav(0, -1)
                    elif event.key == pygame.K_DOWN:
                        nav(0, 1)
                    elif event.key in (pygame.K_y, pygame.K_m) and modal in (None, "settings") and not reorder_mode:
                        modal = None if modal == "settings" else "settings"
                        sel_set = 0
                        play_move()
                    elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        handle_action("a")
                    elif event.key == pygame.K_ESCAPE:
                        if reorder_mode:
                            finish_reorder()
                        elif modal == "osk":
                            modal = "net"
                            play_move()
                        elif modal in ("net", "about"):
                            modal = "settings"
                            play_move()
                        elif modal is not None:
                            modal = None
                            play_move()
                        else:
                            pygame.quit()
                            sys.exit(0)
                elif event.type == pygame.JOYHATMOTION:
                    mark_active()
                    hx, hy = event.value
                    if modal == "cfg_pad":
                        if hx == -1:
                            wizard_capture("hat", event.hat, 8)
                        elif hx == 1:
                            wizard_capture("hat", event.hat, 2)
                        elif hy == 1:
                            wizard_capture("hat", event.hat, 1)
                        elif hy == -1:
                            wizard_capture("hat", event.hat, 4)
                    else:
                        joy = joysticks.get(event.instance_id)
                        jname = joy.get_name() if joy else ""
                        hval = 1 if hy == 1 else (4 if hy == -1 else (2 if hx == 1 else (8 if hx == -1 else 0)))
                        if hval:
                            act = match_mapped_action(jname, "hat", event.hat, hval)
                            if act:
                                handle_action(act)
                            else:
                                if hx != 0:
                                    nav(hx, 0)
                                if hy != 0:
                                    nav(0, -hy)
                elif event.type == pygame.JOYAXISMOTION:
                    if modal == "cfg_pad":
                        rest = wiz_rest_axes.get(event.axis, 0.0)
                        if abs(event.value - rest) > 0.75 and abs(event.value) > 0.65:
                            mark_active()
                            wizard_capture("axis", event.axis, 1 if event.value > 0 else -1)
                    else:
                        if event.axis in (0, 2) and abs(event.value) > 0.70:
                            mark_active()
                            nav(1 if event.value > 0 else -1, 0)
                        elif event.axis == 1 and abs(event.value) > 0.70:
                            mark_active()
                            nav(0, 1 if event.value > 0 else -1)
                elif event.type == pygame.JOYBUTTONDOWN:
                    mark_active()
                    if modal == "cfg_pad":
                        wizard_capture("button", event.button, 1)
                    else:
                        joy = joysticks.get(event.instance_id)
                        jname = joy.get_name() if joy else ""
                        act = match_mapped_action(jname, "button", event.button, 1)
                        if act:
                            handle_action(act)
                        else:
                            dmap = {0: "a", 1: "b", 2: "x", 3: "y", 4: "pageup", 5: "pagedown", 7: "start"}
                            if event.button in dmap:
                                handle_action(dmap[event.button])
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    mark_active()
                    pos = event.pos
                    if modal == "cfg_pad":
                        if c_skip_rect.collidepoint(pos):
                            wiz_step += 1
                            wiz_cooldown = time.time() + 0.30
                            play_move()
                            if wiz_step >= len(PAD_STEPS):
                                finish_pad_wizard()
                        elif c_cancel_rect.collidepoint(pos):
                            modal = "settings"
                            play_move()
                    elif modal == "about":
                        if a_back_rect.collidepoint(pos) or not a_rect.collidepoint(pos):
                            modal = "settings"
                            play_move()
                    elif modal == "settings":
                        if not s_rect.collidepoint(pos):
                            modal = None
                        else:
                            for i, r in enumerate(s_rects):
                                if r.collidepoint(pos):
                                    sel_set = i
                                    trigger_settings(i, dx=1)
                    elif modal == "power":
                        if not p_rect.collidepoint(pos):
                            modal = None
                        else:
                            for i, r in enumerate(p_rects):
                                if r.collidepoint(pos):
                                    sel_pow = i
                                    trigger_power(i)
                    elif modal == "net":
                        if not n_rect.collidepoint(pos):
                            modal = "settings"
                        else:
                            for i, tr in enumerate(tab_rects):
                                if tr.collidepoint(pos):
                                    net_tab = i
                                    net_sel = 0
                                    play_move()
                            for i, nr in enumerate(n_item_rects):
                                if nr.collidepoint(pos):
                                    net_sel = i
                                    trigger_net(i)
                    elif modal == "osk":
                        if not o_rect.collidepoint(pos):
                            modal = "net"
                        else:
                            for ri, row_r in enumerate(osk_key_rects):
                                for ci, kr in enumerate(row_r):
                                    if kr.collidepoint(pos):
                                        osk_r, osk_c = ri, ci
                                        trigger_osk_key(ri, ci)
                    else:
                        if reorder_mode:
                            for i, r in enumerate(bar_rects):
                                if r.collidepoint(pos):
                                    trigger_bar(i)
                            for i, r in enumerate(card_rects):
                                if r.collidepoint(pos):
                                    sel_card = i
                                    play_move()
                        else:
                            for i, r in enumerate(card_rects):
                                if r.collidepoint(pos):
                                    if row == 0 and sel_card == i:
                                        launch_card(cards[i], cfg, snd_select)
                                    else:
                                        sel_card = i
                                        row = 0
                                        play_move()
                            for i, r in enumerate(bar_rects):
                                if r.collidepoint(pos):
                                    sel_bar = i
                                    row = 1
                                    trigger_bar(i)

        # ---------------- SCREENSAVER ----------------
        if ss_active:
            style = SS_STYLES[cfg.get("ss_style_idx", 0)]
            dt = datetime.now()
            t_str = dt.strftime("%H:%M")
            d_str = f"{DAYS_SHORT[dt.weekday()]} • {MONTHS_SHORT[dt.month]} {dt.day}, {dt.year}"

            if style == "Starfield Clock":
                screen.fill((4, 6, 14))
                cx_s, cy_s = W // 2, H // 2
                for st in stars:
                    st[2] -= dt_sec * 0.25
                    if st[2] <= 0.02:
                        st[0], st[1], st[2] = random.uniform(-1, 1), random.uniform(-1, 1), 1.0
                    sx = int(cx_s + (st[0] / st[2]) * W * 0.45)
                    sy = int(cy_s + (st[1] / st[2]) * H * 0.45)
                    if 0 <= sx < W and 0 <= sy < H:
                        br = int(max(60, min(255, (1.0 - st[2]) * 255)))
                        pygame.draw.circle(screen, (br, br, min(255, br + 25)), (sx, sy), max(1, int((1.0 - st[2]) * 2.8 * S)))
                ox = int(math.sin(now * 0.22) * W * 0.14)
                oy = int(math.cos(now * 0.16) * H * 0.12)
                ts = f_ss_clock.render(t_str, True, (240, 246, 255))
                ds = f_ss_date.render(d_str, True, (148, 163, 194))
                screen.blit(ts, (cx_s + ox - ts.get_width() // 2, cy_s + oy - ts.get_height() // 2 - int(12 * S)))
                screen.blit(ds, (cx_s + ox - ds.get_width() // 2, cy_s + oy + ts.get_height() // 2 - int(6 * S)))

            elif style == "Bouncing Logos":
                screen.fill((8, 10, 20))
                if ss_logos:
                    logo = ss_logos[bounce_idx % len(ss_logos)]
                    lw, lh = logo.get_size()
                    bounce_x += bounce_vx * dt_sec
                    bounce_y += bounce_vy * dt_sec
                    hit = False
                    if bounce_x <= 0:
                        bounce_x, bounce_vx, hit = 0, abs(bounce_vx), True
                    elif bounce_x + lw >= W:
                        bounce_x, bounce_vx, hit = W - lw, -abs(bounce_vx), True
                    if bounce_y <= 0:
                        bounce_y, bounce_vy, hit = 0, abs(bounce_vy), True
                    elif bounce_y + lh >= H:
                        bounce_y, bounce_vy, hit = H - lh, -abs(bounce_vy), True
                    if hit:
                        bounce_idx = (bounce_idx + 1) % len(ss_logos)
                    screen.blit(logo, (int(bounce_x), int(bounce_y)))
                ts = f_clock.render(t_str, True, (200, 212, 236))
                ds = f_date.render(d_str, True, (120, 134, 164))
                screen.blit(ts, (W - ts.get_width() - int(24 * S), H - ts.get_height() - int(32 * S)))
                screen.blit(ds, (W - ds.get_width() - int(24 * S), H - int(26 * S)))

            elif style == "Synthwave Grid":
                hor = int(H * 0.56)
                for y in range(0, hor, 4):
                    r = y / max(1, hor)
                    pygame.draw.rect(screen, (int(18 + 38 * r), int(8 + 12 * r), int(46 + 44 * r)), (0, y, W, 4))
                pygame.draw.rect(screen, (14, 8, 32), (0, hor, W, H - hor))
                sun_r, sun_cx, sun_cy = int(86 * S), W // 2, hor - int(18 * S)
                pygame.draw.circle(screen, (244, 63, 94), (sun_cx, sun_cy), sun_r)
                for sy in range(sun_cy, sun_cy + sun_r, max(4, int(10 * S))):
                    pygame.draw.rect(screen, (42, 16, 72), (sun_cx - sun_r, sy, sun_r * 2, max(2, int(4 * S))))
                pygame.draw.rect(screen, (14, 8, 32), (0, hor, W, H - hor))
                pygame.draw.line(screen, (217, 70, 239), (0, hor), (W, hor), 2)
                for gx in range(-8, 9):
                    pygame.draw.line(screen, (126, 34, 206), (W // 2 + gx * int(44 * S), hor), (W // 2 + gx * int(170 * S), H), 1)
                off = (now * 0.7) % 1.0
                for gz in range(1, 10):
                    gy = int(hor + (((gz - off) / 9.0) ** 2) * (H - hor))
                    pygame.draw.line(screen, (168, 85, 247), (0, gy), (W, gy), 1)
                ts = f_ss_clock.render(t_str, True, (250, 245, 255))
                ds = f_ss_date.render(d_str, True, (216, 180, 254))
                screen.blit(ts, (W // 2 - ts.get_width() // 2, int(36 * S)))
                screen.blit(ds, (W // 2 - ds.get_width() // 2, int(112 * S)))

            else:
                screen.fill((0, 0, 0))
                pulse_n = 0.5 + 0.5 * math.sin(now * 1.6)
                ox, oy = int(math.sin(now * 0.14) * W * 0.10), int(math.cos(now * 0.11) * H * 0.08)
                cx_n, cy_n = W // 2 + ox, H // 2 + oy
                pygame.draw.circle(screen, (18, 28, int(48 + 20 * pulse_n)), (cx_n, cy_n), int(125 * S), width=2)
                ts = f_ss_clock.render(t_str, True, (145, 175, 225))
                ds = f_ss_date.render(d_str, True, (90, 110, 145))
                screen.blit(ts, (cx_n - ts.get_width() // 2, cy_n - ts.get_height() // 2 - int(10 * S)))
                screen.blit(ds, (cx_n - ds.get_width() // 2, cy_n + ts.get_height() // 2 - int(4 * S)))

            wt = f_hint.render("Press any button or tap to wake", True, (95, 108, 134))
            screen.blit(wt, (W // 2 - wt.get_width() // 2, H - int(22 * S)))
            pygame.display.flip()
            clock.tick(60)
            continue

        # ---------------- MAIN LAUNCHER ----------------
        draw_dynamic_bg(screen, W, H, bg_accent)

        bar_h = int(52 * S)
        top_cy = bar_h // 2
        pygame.draw.rect(screen, (14, 19, 34), (0, 0, W, bar_h))
        pygame.draw.line(screen, (40, 50, 80), (0, bar_h), (W, bar_h), 1)

        dt = datetime.now()
        t_surf = f_clock.render(dt.strftime("%H:%M"), True, (245, 248, 255))
        d_str = f"{DAYS_SHORT[dt.weekday()]}, {MONTHS_SHORT[dt.month]} {dt.day}"
        d_surf = f_date.render(d_str, True, (155, 168, 196))
        tx = int(20 * S)
        screen.blit(t_surf, (tx, top_cy - t_surf.get_height() // 2))
        screen.blit(d_surf, (tx + t_surf.get_width() + int(12 * S), top_cy - d_surf.get_height() // 2 + int(2 * S)))

        pad_count = len(joysticks)
        if pad_count == 0:
            pad_txt, pad_col = "No Pad", (100, 116, 139)
        elif pad_count == 1:
            pad_txt, pad_col = short_pad_name(next(iter(joysticks.values())).get_name()), (34, 197, 94)
        else:
            pad_txt, pad_col = f"{pad_count} Pads", (34, 197, 94)

        mode_txt = "TV Mode" if tv_mode else "Handheld"
        mode_col = (56, 189, 248) if tv_mode else (16, 185, 129)

        badges = [
            (f"Vol {vol_str}", (59, 130, 246), "dot"),
            (temp_str, (245, 158, 11), "dot"),
            (ip_str if ip_str else "Offline", (16, 185, 129) if ip_str else (100, 116, 139), "dot"),
            (mode_txt, mode_col, "dot"),
            (pad_txt, pad_col, "dot"),
        ]
        if low_power:
            badges.append(("Low Power", (250, 204, 21), "warn"))
        draw_badge_row(screen, badges, W - int(18 * S), top_cy, S, f_badge)

        pulse = 0.5 + 0.5 * math.sin(now * 3.8)
        order = [i for i in range(len(cards)) if i != sel_card] + [sel_card]

        for i in order:
            r = card_rects[i]
            if r.right < -20 or r.left > W + 20:
                continue
            card = cards[i]
            active = (row == 0 and sel_card == i and modal is None)
            acc = (245, 158, 11) if (reorder_mode and active) else card["accent"]

            if active:
                pad_g = int((10 + 4 * pulse) * S)
                glow_surf = pygame.Surface((r.w + pad_g * 2, r.h + pad_g * 2), pygame.SRCALPHA)
                pygame.draw.rect(glow_surf, (acc[0], acc[1], acc[2], int(48 + 52 * pulse)), glow_surf.get_rect(), border_radius=int(26 * S))
                screen.blit(glow_surf, (r.x - pad_g, r.y - pad_g))
                bg_col = (32, 41, 68)
                border_col = tuple(min(255, int(acc[k] + 35 * pulse)) for k in range(3))
                bw_px = max(2, int(3 * S))
            else:
                bg_col, border_col, bw_px = (22, 28, 46), (48, 60, 90), max(1, int(2 * S))

            pygame.draw.rect(screen, bg_col, r, border_radius=int(20 * S))
            pygame.draw.rect(screen, border_col, r, width=bw_px, border_radius=int(20 * S))

            ic_norm, ic_act = icon_cache.get(card["id"], (None, None))
            ic_surf = ic_act if active else ic_norm
            icx, icy = r.centerx, r.top + int(66 * S * card_scales[i])
            if ic_surf:
                screen.blit(ic_surf, (icx - ic_surf.get_width() // 2, icy - ic_surf.get_height() // 2))
            else:
                draw_fallback_icon(screen, icx, icy, S, acc if active else (180, 192, 218))

            ts = f_title.render(card["title"], True, (250, 252, 255) if active else (195, 204, 224))
            ss = f_sub.render(card["subtitle"], True, (175, 188, 215) if active else (130, 144, 174))
            screen.blit(ts, (r.centerx - ts.get_width() // 2, r.top + int(122 * S * card_scales[i])))
            screen.blit(ss, (r.centerx - ss.get_width() // 2, r.top + int(154 * S * card_scales[i])))

            if active:
                if reorder_mode:
                    lbl = f"◄  POS {i + 1}/{len(cards)}  ►"
                elif countdown_active:
                    lbl = f"AUTO IN {max(1, int(math.ceil(countdown_end - now)))}s"
                else:
                    lbl = "LAUNCH"
                pill_t = f_badge.render(lbl, True, (255, 255, 255))
                pw, ph = pill_t.get_width() + int(24 * S), int(24 * S)
                pr = pygame.Rect(r.centerx - pw // 2, r.bottom - ph - int(15 * S), pw, ph)
                pygame.draw.rect(screen, acc, pr, border_radius=ph // 2)
                screen.blit(pill_t, (pr.centerx - pill_t.get_width() // 2, pr.centery - pill_t.get_height() // 2))
                if countdown_active and not reorder_mode:
                    frac = max(0.0, min(1.0, (countdown_end - now) / COUNTDOWN_TOTAL))
                    bx, by = r.x + int(24 * S), r.bottom - int(8 * S)
                    pygame.draw.rect(screen, (60, 72, 102), (bx, by, r.w - int(48 * S), max(2, int(3 * S))), border_radius=2)
                    pygame.draw.rect(screen, acc, (bx, by, int((r.w - int(48 * S)) * frac), max(2, int(3 * S))), border_radius=2)

        dot_y = cy_center + int(base_ch * 1.04) // 2 + int(18 * S)
        dot_gap = int(14 * S)
        dot_x0 = W // 2 - ((len(cards) - 1) * dot_gap) // 2
        for i in range(len(cards)):
            is_sel = (i == sel_card)
            pygame.draw.circle(screen, cards[i]["accent"] if is_sel else (72, 86, 118), (dot_x0 + i * dot_gap, dot_y), max(3, int((5 if is_sel else 3.5) * S)))

        for i, r in enumerate(bar_rects):
            if reorder_mode:
                bg = (22, 163, 74) if i == 2 else (72, 52, 16)
                bd = (74, 222, 128) if i == 2 else (245, 158, 11)
                active = (i == 2)
            else:
                active = (row == 1 and sel_bar == i and modal is None)
                bg = (56, 72, 114) if active else (24, 31, 50)
                bd = (139, 92, 246) if active else (52, 64, 96)
            pygame.draw.rect(screen, bg, r, border_radius=int(10 * S))
            pygame.draw.rect(screen, bd, r, width=max(1, int(2 * S)) if active else 1, border_radius=int(10 * S))
            bt = f_btn.render(bar_labels[i], True, (240, 245, 255))
            screen.blit(bt, (r.centerx - bt.get_width() // 2, r.centery - bt.get_height() // 2))

        if reorder_mode:
            hint_txt = "REORDER MODE:  D-Pad ◄/► to Move Card   •   A / B / Done to Save"
        else:
            hint_txt = "L1/R1 or D-Pad: Switch   •   A/Enter/Touch: Launch   •   Y: Quick Settings"
        hint = f_hint.render(hint_txt, True, (250, 204, 21) if reorder_mode else (130, 144, 174))
        screen.blit(hint, (W // 2 - hint.get_width() // 2, H - int(22 * S)))

        if modal is not None:
            dim = pygame.Surface((W, H), pygame.SRCALPHA)
            dim.fill((6, 9, 18, 185))
            screen.blit(dim, (0, 0))

        if modal == "settings":
            pygame.draw.rect(screen, (22, 28, 48), s_rect, border_radius=int(18 * S))
            pygame.draw.rect(screen, (139, 92, 246), s_rect, width=2, border_radius=int(18 * S))
            mt = f_modal_t.render("Quick Settings", True, (245, 248, 255))
            screen.blit(mt, (s_rect.centerx - mt.get_width() // 2, s_rect.y + int(10 * S)))
            for i, mr in enumerate(s_rects):
                is_s = (i == sel_set)
                pygame.draw.rect(screen, (56, 72, 114) if is_s else (30, 38, 62), mr, border_radius=int(7 * S))
                pygame.draw.rect(screen, (139, 92, 246) if is_s else (50, 62, 92), mr, width=1, border_radius=int(7 * S))
                it = f_modal_i.render(s_items[i], True, (245, 248, 255))
                screen.blit(it, (mr.x + int(12 * S), mr.centery - it.get_height() // 2))

        elif modal == "about":
            pygame.draw.rect(screen, (20, 26, 46), a_rect, border_radius=int(18 * S))
            pygame.draw.rect(screen, (56, 189, 248), a_rect, width=2, border_radius=int(18 * S))

            mt = f_modal_t.render("Pi Launcher  v1.0", True, (245, 248, 255))
            sub = f_date.render("Hybrid Handheld & TV Console Interface  •  MakerIO-Hub", True, (125, 211, 252))
            screen.blit(mt, (a_rect.centerx - mt.get_width() // 2, a_rect.y + int(14 * S)))
            screen.blit(sub, (a_rect.centerx - sub.get_width() // 2, a_rect.y + int(42 * S)))
            pygame.draw.line(screen, (48, 62, 94), (a_rect.x + int(22 * S), a_rect.y + int(66 * S)), (a_rect.right - int(22 * S), a_rect.y + int(66 * S)), 1)

            about_rows = [
                ("Hardware:", "Raspberry Pi 4 (8GB)  •  Raspberry Pi OS 64-bit (X11)"),
                ("Display:", "Waveshare 4.3\" DSI + Auto Hotplug Micro-HDMI (TV)"),
                ("Audio:", "MAX98357A I2S Amp + Auto HDMI Audio (PipeWire-ALSA)"),
                ("Retro:", "RetroPie (NES, SNES, GB/GBC/GBA, Sega, PS1, N64) & PPSSPP"),
                ("Cloud / PC:", "Boosteroid, Xbox Cloud, Moonlight, GeForce NOW, Steam Link"),
                ("", ""),
                ("Features:", "Touchscreen, Gamepad & Keyboard full navigation"),
                ("", "Unified controller mapper (Launcher, ES & RetroArch)"),
                ("", "Built-in Wi-Fi / Bluetooth, Brightness & Volume control"),
                ("", "4 Screensaver styles, Reorder Cards & black Loading curtain"),
                ("Network IP:", ip_str if ip_str else "Offline (No IP)"),
                ("Controls:", "D-Pad/L1-R1: Move  •  A: Launch  •  Y: Settings  •  Sel+Start: Exit"),
            ]
            ay = a_rect.y + int(76 * S)
            for k, v in about_rows:
                if not k and not v:
                    ay += int(6 * S)
                    continue
                if k:
                    ks = f_about_b.render(k, True, (147, 197, 253))
                    screen.blit(ks, (a_rect.x + int(24 * S), ay))
                vs = f_about.render(v, True, (226, 232, 240))
                screen.blit(vs, (a_rect.x + int(118 * S), ay))
                ay += int(20 * S)

            pygame.draw.rect(screen, (37, 99, 235), a_back_rect, border_radius=int(8 * S))
            bt = f_modal_i.render("Back (B)", True, (255, 255, 255))
            screen.blit(bt, (a_back_rect.centerx - bt.get_width() // 2, a_back_rect.centery - bt.get_height() // 2))

        elif modal == "power":
            pygame.draw.rect(screen, (22, 28, 48), p_rect, border_radius=int(18 * S))
            pygame.draw.rect(screen, (239, 68, 68), p_rect, width=2, border_radius=int(18 * S))
            mt = f_modal_t.render("Power Menu", True, (245, 248, 255))
            screen.blit(mt, (p_rect.centerx - mt.get_width() // 2, p_rect.y + int(15 * S)))
            for i, pr in enumerate(p_rects):
                is_s = (i == sel_pow)
                pygame.draw.rect(screen, (88, 36, 48) if (is_s and i < 2) else ((56, 72, 114) if is_s else (30, 38, 62)), pr, border_radius=int(8 * S))
                pygame.draw.rect(screen, (239, 68, 68) if (is_s and i < 2) else ((139, 92, 246) if is_s else (50, 62, 92)), pr, width=1, border_radius=int(8 * S))
                it = f_modal_i.render(p_items[i], True, (245, 248, 255))
                screen.blit(it, (pr.centerx - it.get_width() // 2, pr.centery - it.get_height() // 2))

        elif modal == "net":
            pygame.draw.rect(screen, (22, 28, 48), n_rect, border_radius=int(18 * S))
            pygame.draw.rect(screen, (56, 189, 248), n_rect, width=2, border_radius=int(18 * S))
            mt = f_modal_t.render("Wi-Fi & Bluetooth", True, (245, 248, 255))
            screen.blit(mt, (n_rect.centerx - mt.get_width() // 2, n_rect.y + int(14 * S)))
            for ti, tlbl in enumerate(["Bluetooth", "Wi-Fi"]):
                tr = tab_rects[ti]
                t_act = (net_tab == ti)
                pygame.draw.rect(screen, (37, 99, 235) if t_act else (30, 38, 62), tr, border_radius=int(8 * S))
                tt = f_modal_i.render(tlbl, True, (255, 255, 255) if t_act else (160, 174, 200))
                screen.blit(tt, (tr.centerx - tt.get_width() // 2, tr.centery - tt.get_height() // 2))
            for i, nr in enumerate(n_item_rects):
                _, lbl, conn = net_rows[i]
                is_s = (i == net_sel)
                pygame.draw.rect(screen, (56, 72, 114) if is_s else (28, 36, 58), nr, border_radius=int(8 * S))
                pygame.draw.rect(screen, (56, 189, 248) if is_s else (48, 60, 90), nr, width=1, border_radius=int(8 * S))
                if conn:
                    pygame.draw.circle(screen, (34, 197, 94), (nr.x + int(14 * S), nr.centery), max(3, int(4 * S)))
                it = f_modal_i.render(lbl[:42], True, (245, 248, 255))
                screen.blit(it, (nr.x + int(26 * S if conn else 14 * S), nr.centery - it.get_height() // 2))
            st = f_hint.render(f"{net_msg}   •   L1/R1: Tab   •   B: Back", True, (148, 163, 194))
            screen.blit(st, (n_rect.centerx - st.get_width() // 2, n_rect.bottom - int(26 * S)))

        elif modal == "osk":
            pygame.draw.rect(screen, (22, 28, 48), o_rect, border_radius=int(18 * S))
            pygame.draw.rect(screen, (56, 189, 248), o_rect, width=2, border_radius=int(18 * S))
            mt = f_modal_t.render(f"Password: {osk_ssid}", True, (245, 248, 255))
            screen.blit(mt, (o_rect.centerx - mt.get_width() // 2, o_rect.y + int(14 * S)))
            box = pygame.Rect(o_rect.x + int(20 * S), o_rect.y + int(48 * S), omw - int(40 * S), int(34 * S))
            pygame.draw.rect(screen, (14, 18, 32), box, border_radius=int(8 * S))
            pygame.draw.rect(screen, (60, 74, 108), box, width=1, border_radius=int(8 * S))
            pt = f_modal_i.render(osk_text + "|", True, (245, 248, 255))
            screen.blit(pt, (box.x + int(10 * S), box.centery - pt.get_height() // 2))
            for ri, row_r in enumerate(osk_key_rects):
                for ci, kr in enumerate(row_r):
                    is_s = (ri == osk_r and ci == osk_c)
                    k_lbl = osk_rows[ri][ci]
                    bg = (37, 99, 235) if is_s else ((22, 163, 74) if k_lbl == "CONNECT" else (34, 44, 70))
                    pygame.draw.rect(screen, bg, kr, border_radius=int(6 * S))
                    kt = f_osk.render(k_lbl, True, (255, 255, 255))
                    screen.blit(kt, (kr.centerx - kt.get_width() // 2, kr.centery - kt.get_height() // 2))

        elif modal == "cfg_pad" and wiz_joy is not None:
            pygame.draw.rect(screen, (22, 28, 48), c_rect, border_radius=int(18 * S))
            pygame.draw.rect(screen, (34, 197, 94), c_rect, width=2, border_radius=int(18 * S))
            mt = f_modal_t.render("Configure Controller", True, (245, 248, 255))
            screen.blit(mt, (c_rect.centerx - mt.get_width() // 2, c_rect.y + int(16 * S)))

            dn = f_date.render(f"Device: {wiz_joy.get_name()[:36]}", True, (155, 168, 196))
            screen.blit(dn, (c_rect.centerx - dn.get_width() // 2, c_rect.y + int(46 * S)))

            step_lbl = PAD_STEPS[min(wiz_step, len(PAD_STEPS) - 1)][1]
            pbox = pygame.Rect(c_rect.x + int(30 * S), c_rect.y + int(82 * S), cmw - int(60 * S), int(68 * S))
            pygame.draw.rect(screen, (32, 44, 72), pbox, border_radius=int(12 * S))
            pygame.draw.rect(screen, (34, 197, 94), pbox, width=2, border_radius=int(12 * S))
            pt = f_modal_t.render(f"Press: {step_lbl}", True, (255, 255, 255))
            screen.blit(pt, (pbox.centerx - pt.get_width() // 2, pbox.centery - pt.get_height() // 2))

            sc_t = f_date.render(f"Step {wiz_step + 1} of {len(PAD_STEPS)}", True, (165, 178, 204))
            screen.blit(sc_t, (c_rect.centerx - sc_t.get_width() // 2, c_rect.y + int(164 * S)))

            pygame.draw.rect(screen, (38, 48, 76), c_skip_rect, border_radius=int(8 * S))
            pygame.draw.rect(screen, (72, 86, 120), c_skip_rect, width=1, border_radius=int(8 * S))
            sk_t = f_modal_i.render("Skip (Space)", True, (235, 240, 250))
            screen.blit(sk_t, (c_skip_rect.centerx - sk_t.get_width() // 2, c_skip_rect.centery - sk_t.get_height() // 2))

            pygame.draw.rect(screen, (72, 30, 42), c_cancel_rect, border_radius=int(8 * S))
            pygame.draw.rect(screen, (239, 68, 68), c_cancel_rect, width=1, border_radius=int(8 * S))
            ca_t = f_modal_i.render("Cancel (Esc)", True, (254, 226, 226))
            screen.blit(ca_t, (c_cancel_rect.centerx - ca_t.get_width() // 2, c_cancel_rect.centery - ca_t.get_height() // 2))

        if toast_msg:
            tt = f_modal_i.render(toast_msg, True, (255, 255, 255))
            tw, th = tt.get_width() + int(32 * S), int(34 * S)
            tr = pygame.Rect((W - tw) // 2, bar_h + int(14 * S), tw, th)
            pygame.draw.rect(screen, (22, 101, 52), tr, border_radius=th // 2)
            pygame.draw.rect(screen, (34, 197, 94), tr, width=1, border_radius=th // 2)
            screen.blit(tt, (tr.centerx - tt.get_width() // 2, tr.centery - tt.get_height() // 2))

        pygame.display.flip()
        clock.tick(60)

    pygame.quit()


if __name__ == "__main__":
    main()

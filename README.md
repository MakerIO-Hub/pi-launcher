# Pi Launcher

A fast, gamepad- and touchscreen-ready boot launcher for **Raspberry Pi 4 (X11 Desktop)**, built with Python and Pygame.

Switch cleanly between **RetroPie**, **PPSSPP**, **Cloud Gaming** (Boosteroid, Xbox Cloud, GeForce NOW), **PC Streaming** (Moonlight, Steam Link), and **Raspberry Pi OS Desktop** from a single console interface.

## Follow the complete Raspberry Pi 4 Retro Game Console project:


- 📺 **Part 1 – Watch the full video: [I Built a Hybrid Raspberry Pi 4 Retro Gaming Console! (Handheld + TV!)
](https://youtu.be/Y1UqzVt5Uwc)
- 📺 **Part 2 – Watch the full video: [ Gaming Launcher for Raspberry Pi 4 Gaming Console!](https://youtu.be/kQhRaIKeTs0)
  
---

### **PCB Design & Manufacturing**

If you have a schematic but want to speed up the process of generating PCB files, you can try [JLCPCB Layout Service](https://jlcpcb.com/?from=MakerIO).

Their professional engineers can turn your schematic into manufacturing-ready PCB files in as little as 3 working days. You can then use the completed PCB files to directly place an order for PCB fabrication or PCBA on JLCPCB.

If you'd like to give this service a try, why not claim a \$90 Layout Service coupon first: [Claim your \$90 Coupon Center](https://jlcpcb.com/coupon-center?from=MakerIO_couponcenter)

---

## Features

- **60 FPS Carousel UI:** Smooth sliding cards, pulsing glow, dynamic background colors, and custom PNG icons.
- **Gamepad, Touch & Keyboard:** Works on both DSI touchscreens (800×480) and HDMI TVs (1080p).
- **Live Status Bar:** Clock, date, connected gamepad name, `Handheld / TV Mode`, IP address, CPU temp, volume, and low-voltage warning.
- **Quick Settings (`Y`):** Wi-Fi & Bluetooth manager (with on-screen keyboard), Controller Mapper (syncs Launcher, EmulationStation & RetroArch), Card Reordering, Volume, DSI Brightness, Auto-Launch (10s), UI Sounds, 4 Screensavers, and About screen.
- **No Desktop Flash:** Black `Loading...` screen hides the desktop while launching or exiting apps.
- **Easy Exit Combo:** Hold `Select + Start` (0.6s) inside cloud/external apps to return to Pi Launcher.

## Requirements

- Raspberry Pi 4 with **Raspberry Pi OS (64-bit) Desktop**
- Display server set to **X11** (`sudo raspi-config` → `Advanced Options` → `Wayland` → `X11`)
- **Desktop Autologin** enabled (`sudo raspi-config` → `System Options` → `Boot / Auto Login` → `Desktop Autologin`)

## Quick Install

### Option 1: Git Clone

```bash
git clone https://github.com/MakerIO-Hub/pi-launcher.git
cd pi-launcher
chmod +x install.sh
./install.sh
sudo reboot
```

### Option 2: Download ZIP

1. Click **Code → Download ZIP** and extract it to `~/pi-launcher`.
2. Run:

```bash
cd ~/pi-launcher
chmod +x install.sh
./install.sh
sudo reboot
```

## Controls

| Action | Gamepad | Keyboard | Touch / Mouse |
| :--- | :--- | :--- | :--- |
| Navigate | `D-Pad` / `Stick` / `L1` `R1` | Arrow Keys | Tap side card |
| Launch | `A` | `Enter` / `Space` | Tap center card |
| Quick Settings | `Y` / `Start` | `Y` | Tap `Settings (Y)` |
| Back / Close | `B` | `Esc` | Tap outside |
| Exit Cloud App | Hold `Select + Start` | `Alt + F4` | — |

## Adding Custom Cards

Edit `~/.local/share/retro-launcher/cards.json` and place your PNG icons (`256×256`) inside `~/.local/share/retro-launcher/icons/`.

Example card:

```json
{
  "id": "xbox",
  "title": "Xbox Cloud",
  "subtitle": "Xbox Game Pass",
  "accent": [16, 124, 16],
  "icon": "xbox.png",
  "action": "cmd",
  "cmd": [
    "/home/YOUR_USER/.local/bin/cloud-launch.sh",
    "/home/YOUR_USER/.local/share/retro-launcher/xbox-profile",
    "https://www.xbox.com/play"
  ]
}
```

## Optional Apps

```bash
# Browser for Boosteroid / Xbox Cloud / GeForce NOW
sudo apt install -y chromium

# Flatpak PPSSPP & Moonlight
sudo apt install -y flatpak
flatpak remote-add --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo
flatpak install -y flathub org.ppsspp.PPSSPP com.moonlight_stream.Moonlight
sudo flatpak override --filesystem=home org.ppsspp.PPSSPP

# Steam Link
sudo apt install -y steamlink
```

## Uninstall

```bash
rm -f ~/.local/bin/retro-launcher.py ~/.local/bin/retro-curtain.py \
      ~/.local/bin/cloud-launch.sh ~/.local/bin/tv-res-cap.sh \
      ~/.config/autostart/retro-launcher.desktop \
      ~/.config/autostart/tv-res-cap.desktop \
      ~/Desktop/Pi-Launcher.desktop
rm -rf ~/.local/share/retro-launcher
```

## License

MIT License — Created by **MakerIO-Hub**.

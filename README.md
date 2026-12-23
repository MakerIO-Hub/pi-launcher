# Pi Launcher v1.0

**Pi Launcher** is a modern, lightweight, gamepad- and touchscreen-ready boot launcher for **Raspberry Pi 4 (X11 Desktop)**, built with Python and Pygame.

It transforms a Raspberry Pi running **Raspberry Pi OS (64-bit) Desktop** into a seamless **hybrid handheld + TV console** (similar to Steam Deck / Nintendo Switch), letting you switch effortlessly between **RetroPie**, **PPSSPP**, **Cloud Gaming** (Boosteroid, Xbox Cloud Gaming, GeForce NOW), **PC Streaming** (Moonlight, Steam Link), and **Raspberry Pi OS Desktop**—all controlled by a Bluetooth gamepad, touchscreen, or keyboard.

---

## Table of Contents

1. [Features](#features)
2. [Tested Hardware & Software](#tested-hardware--software)
3. [Project Structure](#project-structure)
4. [Step-by-Step Installation](#step-by-step-installation)
   - [Option A: Install via Git Clone (Recommended)](#option-a-install-via-git-clone-recommended)
   - [Option B: Download as ZIP](#option-b-download-as-zip)
5. [First Launch & Controls](#first-launch--controls)
6. [Quick Settings Menu (`Y`)](#quick-settings-menu-y)
7. [Adding or Editing Cards (`cards.json`)](#adding-or-editing-cards-cardsjson)
8. [Custom PNG Icons](#custom-png-icons)
9. [Troubleshooting](#troubleshooting)
10. [Uninstalling](#uninstalling)
11. [License](#license)

---

## Features

- **Modern 60 FPS Carousel UI:** Smooth horizontal sliding cards, focus scaling, pulsing neon glow border, custom PNG logos, and dynamic background tinting matching the active card.
- **Responsive Dual-Screen Layout:** Automatically scales cleanly on both small DSI touchscreens (**800×480**) and big HDMI TVs (**1920×1080**).
- **Single-Row Live Status Bar:** Real-time clock & date (synced with NTP), connected gamepad name/count, active mode badge (`Handheld` / `TV Mode`), local IP address (handy for SSH/SFTP), CPU temperature, PipeWire volume, and automatic low-voltage warning (`Low Power`).
- **Full Gamepad, Touch & Keyboard Support:** Hotplug Bluetooth controller detection—even if your gamepad powers on *after* the launcher opens.
- **Built-in Quick Settings (`Y`):**
  - **Wi-Fi & Bluetooth Manager** with built-in **on-screen keyboard** (works with gamepad and touch).
  - **Unified Controller Mapper:** Configure a gamepad once inside Pi Launcher and automatically sync mappings to **Pi Launcher**, **EmulationStation** (`es_input.cfg`), and **RetroArch** (`retroarch-joypads`).
  - **Live Card Reordering:** Rearrange carousel cards directly from the UI (`Reorder Cards`).
  - **Volume & DSI Backlight Brightness Control:** Direct PipeWire (`wpctl`) volume and `/sys/class/backlight/*` brightness controls.
  - **Auto-Launch Countdown (10s):** Optional boot countdown that launches your last used gaming mode unless canceled by any input.
  - **Synthesized UI Sound Effects:** Soft navigation and confirmation chimes (zero external audio files required, toggleable).
  - **4 Built-in Screensavers:** *Starfield Clock*, *Bouncing Logos*, *Synthwave Grid*, and *Dim Night Clock* (auto-dims DSI brightness to 15% and restores on wake), with configurable timers (`Off`, `10s`, `30s`, `1m`, `2m`, `3m`).
  - **About Pi Launcher:** Displays hardware, platform summary, controls, and live network IP.
- **Seamless Black Loading Curtain (`retro-curtain.py`):** Eliminates desktop flashes by displaying a pure black `Loading...` screen while switching into or out of games and apps.
- **Console Loop:** Exiting RetroPie, PPSSPP, or Cloud Gaming returns cleanly to **Pi Launcher**. Select **Raspberry Pi OS** whenever you want the desktop.
- **Smart Cloud Gaming Wrapper (`cloud-launch.sh`):** Launches web-based cloud services in true full-screen Chromium (`--kiosk`) with isolated user profiles, clears stale `800×480` window bounds, temporarily drops HDMI TVs to smooth **1280×720 @ 60Hz** during gameplay, and restores the original resolution on exit.
- **Gamepad Exit Combo:** Hold **`Select + Start` (0.6s)** inside any Cloud Gaming / external app to close it and return straight to Pi Launcher.
- **4K TV Protection (`tv-res-cap.sh`):** Automatically caps 4K HDMI TVs to **1920×1080 @ 60Hz** to prevent 30Hz desktop lag.

---

## Tested Hardware & Software

- **Board:** Raspberry Pi 4 (8GB) *(compatible with other Pi 4 models)*
- **OS:** Raspberry Pi OS (64-bit) Desktop (Debian Trixie / Bookworm)
- **Display Server:** **X11** *(switch from Wayland via `sudo raspi-config` > Advanced Options > Wayland > X11)*
- **Displays:** Waveshare 4.3" DSI Touchscreen (800×480) & HDMI TV/Monitor (720p/1080p/4K)
- **Audio:** PipeWire (`pipewire-alsa` recommended for unified volume control) + MAX98357A I2S Amp or HDMI Audio
- **Auto-Login:** Desktop Autologin enabled in `raspi-config` for instant console boot

---

## Project Structure

```text
pi-launcher/
├── pi-launcher.py      # Main Pygame launcher application
├── retro-curtain.py    # Black "Loading..." transition curtain (Tkinter)
├── cloud-launch.sh     # Chromium kiosk + 720p HDMI auto-switcher wrapper
├── tv-res-cap.sh       # Automatically caps 4K HDMI outputs to 1080p @ 60Hz
├── install.sh          # One-command installer & autostart configurator
├── icons/              # 256×256 transparent PNG card icons
│   ├── retropie.png
│   ├── desktop.png
│   ├── ppsspp.png
│   ├── boosteroid.png
│   ├── xbox.png
│   └── moonlight.png
├── LICENSE             # MIT License
└── README.md

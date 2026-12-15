# AirPlay 2 for the Bose Companion 5

Play to your **Bose Companion 5** speakers from an iPhone, iPad or Mac with **AirPlay 2**, using
a small ESP32-S3 board that plugs into the speakers' own USB cable.

The Companion 5 has no wireless input of its own, only a 3.5 mm jack and a USB cable, and the USB
cable is a digital sound card. This board connects to it as a USB host and sends the audio
digitally: no DAC, no analog cable, nothing to open or modify on the speakers.

```
iPhone / Mac ──AirPlay 2 (Wi-Fi)──► ESP32-S3 board ──USB──► Bose Companion 5
```

**Status:** works. Tested with an iPhone and a Mac, with music apps and with YouTube. Stereo only.

The firmware is [airplay-esp32](https://github.com/rbouteiller/airplay-esp32) with a patch that
adds a USB host audio output. See [docs/how-it-works.md](docs/how-it-works.md) for the details.

## What you need

| Part | Notes |
|---|---|
| ESP32-S3 board with two USB-C ports, 16 MB flash and 8 MB PSRAM | Tested: **YD-ESP32-S3 N16R8** (a clone of Espressif's ESP32-S3-DevKitC-1, sold under the VCC-GND / YD name). Other ESP32-S3 boards with USB OTG may work but are untested. |
| USB-C (male) to USB-A (female) OTG adapter | The Bose cable ends in USB-A. |
| 5 V USB charger and a USB-C cable | Powers the board. The speakers draw nothing from it. |
| A soldering iron | To bridge one solder jumper on the board (below). |
| Optional: a 3D-printed case | See [The case](#the-case). |

## 1. Prepare the board

The YD-ESP32-S3 has two USB-C ports, labelled **COM** and **USB**:

- **COM** is the serial port: power, flashing and logs.
- **USB** is the ESP32-S3's own USB port. The speakers plug in here.

On the underside of the board there is a solder jumper labelled **USB-OTG**. **Bridge it with a
blob of solder.** Without it the USB port does not supply 5 V, and the Companion 5 only appears
on the bus when it sees 5 V, even though it has its own power supply.

> With the jumper bridged, the 5 V lines of both ports are connected. Never connect two power
> sources at once (for example a charger on one port and a computer on the other).

## 2. Install the firmware

You need the file `bose-airplay-esp32s3-full.bin`, either from this project's
[Releases](../../releases) page or built yourself (see [Building from source](#building-from-source)).

Connect the board's **COM** port to your computer, with nothing plugged into the other port.

**From a browser** (Chrome or Edge): open the
[ESP web flasher](https://espressif.github.io/esptool-js/), click **Connect** and pick the
board's port, then add `bose-airplay-esp32s3-full.bin` at address **0x0** and click **Program**.

**From a terminal:**

```bash
pip install esptool
esptool --chip esp32s3 --port PORT write-flash 0x0 bose-airplay-esp32s3-full.bin
```

`PORT` is the port the board appears as: `/dev/cu.usbmodem…` or `/dev/cu.wchusbserial…` on macOS,
`/dev/ttyACM0` or `/dev/ttyUSB0` on Linux, `COM3` or similar on Windows. Older esptool versions
spell the command `esptool.py … write_flash`.

If the board is not detected or flashing does not start: hold the **BOOT** button, press and
release **RST**, then release **BOOT**, and try again.

The full image erases the board's saved settings, including Wi-Fi. Use it for the first install
only; later updates go through the web page (step 5).

## 3. Connect it to your Wi-Fi

1. Power the board from the charger (COM port).
2. On your phone or computer, join the Wi-Fi network **ESP32-AirPlay-Setup**.
3. Open **http://192.168.4.1** and choose your network. Only 2.4 GHz networks work.
4. The board restarts and joins your network.

## 4. Connect the speakers and play

```
5 V charger ──► COM port        (power)
Bose USB cable ──► OTG adapter ──► USB port   (audio)
```

Turn the speakers on. On your iPhone or Mac, open the AirPlay menu (Control Center, or the
AirPlay icon in an app) and choose **ESP32 AirPlay**.

**From a Mac, play music from the Music app's own AirPlay button**, not by choosing the speaker
as the Mac's sound output. The Music app sends each song ahead of time (AirPlay 2 buffered
mode), so play, pause and skip respond at once, as they do from an iPhone. The Mac's sound
output (Control Center → Sound) streams in real time with about two seconds of delay built in
by macOS: every play, pause or skip takes that long, and video apps hold the picture back by the
same amount so it stays in sync. That delay comes from the Mac and cannot be shortened on the
board.

To rename it, open the board's web page: **http://esp32-airplay.local**, or its IP address, which
your router shows.

## 5. Updating

Open the board's web page, choose `bose-airplay-esp32s3-update.bin` under **Firmware** and press
**Install and restart**. Your settings are kept.

## How it behaves

| Situation | What happens |
|---|---|
| Power on | Joins your Wi-Fi, opens the speakers and shows up in the AirPlay menu |
| Speaker USB cable unplugged while playing | The board ends the AirPlay session and your phone stops |
| Cable plugged back in | The board opens the speakers again by itself (about 2 s); choose it again and press play |
| Speakers turned off from their control pod | Playback continues: the Companion 5 does not report this over USB |
| Nothing playing for 30 s | The board stops the USB stream. The speakers stay on (green light) and play again as soon as you send audio |
| Nothing playing for 1 hour | The board also suspends the USB bus, like a sleeping computer, and the speakers go to standby (red light). When audio arrives they wake up muted (amber): touch the control pod once to unmute |

## The case

A two-part case you can 3D-print: a base that holds the board, with both USB-C ports facing out
through one window on the short side, and a lid that closes with two screws.

| Base | Lid |
|---|---|
| ![Base of the case](enclosure/images/base.png) | ![Lid of the case](enclosure/images/lid.png) |

The STL files, print settings and the generator to change the measurements are in
[enclosure/](enclosure/). It has not been test-printed yet: check the two measurements listed
there against your board and cables first.

## Troubleshooting

- **Doesn't appear in the AirPlay menu:** check the board is on the same Wi-Fi network as your
  phone. Your network must be 2.4 GHz (or dual-band with 2.4 GHz enabled).
- **Appears but there is no sound:** check that the **USB-OTG** jumper is bridged and the speaker
  cable is on the **USB** port, not COM.
- **Live log:** `python3 tools/wslog.py <board IP> 60` prints the board's log for 60 seconds.
  Look for `audio_usbh` lines: they report when the speaker is found and how the stream is doing.

## Building from source

Needs Git, Python 3 and PlatformIO:

```bash
pip install platformio esptool
scripts/build.sh
```

The script clones airplay-esp32 at the commit the patch was made for, applies
[the patch](patches/airplay-esp32-usb-host.patch), builds it and writes both images to `dist/`.
The first build downloads the ESP-IDF toolchain and takes a while.

To work on the firmware itself, edit the source in `build/airplay-esp32` and rebuild it with
`pio run -e esp32s3-usbh` from that folder. To flash over the cable from there, use
`pio run -e esp32s3-usbh -t upload` and then `-t uploadfs` for the web interface.

## Repository layout

| Path | Contents |
|---|---|
| `patches/` | The patch to airplay-esp32 that adds the USB host audio output |
| `scripts/build.sh` | Fetches, patches and builds the firmware |
| `enclosure/` | A 3D-printable case and its generator |
| `tools/wslog.py` | Reads the board's live log over Wi-Fi |
| `tools/dump_uac.py` | Dumps a USB speaker's audio descriptors from a computer, to check whether another speaker could work |
| `docs/` | How it works, measurements and the Companion 5's USB descriptors |

## Credits

- [airplay-esp32](https://github.com/rbouteiller/airplay-esp32) and its contributors: the AirPlay 2
  receiver this is built on.
- Espressif's [usb_host_uac](https://components.espressif.com/components/espressif/usb_host_uac)
  driver.

## License

GPL-3.0-or-later, the same as airplay-esp32. See [LICENSE](LICENSE).

This project is not affiliated with Bose or Apple. Bose and Companion are trademarks of Bose
Corporation; AirPlay, iPhone, iPad and Mac are trademarks of Apple Inc.

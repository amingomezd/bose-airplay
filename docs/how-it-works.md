# How it works

```
iPhone / Mac ──AirPlay 2 (Wi-Fi)──► ESP32-S3 ──USB audio (board is the host)──► Bose Companion 5
```

The firmware is [airplay-esp32](https://github.com/rbouteiller/airplay-esp32), an AirPlay 2
receiver for ESP32 boards, plus a new audio output (`patches/airplay-esp32-usb-host.patch`):
instead of an I2S DAC, the board drives the speaker over USB as a USB Audio Class 1.0 host. The
Companion 5 already has a USB sound card inside (it is how a computer plays to it), so no DAC,
no analog cable and no change to the speakers are needed.

## The Bose Companion 5 over USB

Measured with `tools/dump_uac.py`; the full dump is in
[bose-companion5-descriptors.txt](bose-companion5-descriptors.txt).

- USB ID `05a7:1020`, UAC 1.0, full speed, self-powered.
- **One audio format only:** PCM, 6 channels (L R C LFE Ls Rs), 16 bit, 48 000 Hz. There is no
  stereo mode, which is why most phones cannot play to it directly. A Mac set to "Stereo" also
  sends 6 channels with the music in L/R; the firmware does the same.
- Isochronous OUT endpoint `0x01`, **adaptive**, 576-byte packets every 1 ms.
- It **enumerates muted**: the host has to unmute it.
- It only attaches when it sees 5 V on VBUS, even though it has its own power supply.
- Its control pod (power touch and volume knob) is **not visible over USB**: the volume and mute
  controls do not change, and the HID interface (vendor page `0xFF00`, report ID 2, 63 bytes each
  way) sent nothing during testing. Turning the speaker off from the pod therefore cannot be
  detected.

## What the patch adds

| File | Purpose |
|---|---|
| `main/audio/audio_output_usbh.c` | The USB host output: finds and opens the speaker, unmutes it, streams to it, survives unplug/replug |
| `main/audio/polyphase_resample.{c,h}` | 44.1 → 48 kHz polyphase resampler in single precision |
| `main/audio/audio_stream_realtime.c` | With USB output, the realtime-stream receive tasks run on core 0 |
| `main/dacp_client.{c,h}` | `dacp_send_pause()` |
| `main/audio/usbh_hid_probe.{c,h}` | Optional diagnostic: logs the speaker's HID interface (`esp32s3-usbh-hidprobe` build) |
| `config/sdkconfig.defaults.usbh` | Configuration layer for the USB host output |
| `config/sdkconfig.defaults.usbh-hidprobe` | Configuration layer for the diagnostic build |
| Kconfig, CMake, `idf_component.yml`, `platformio.ini` | The `AUDIO_OUTPUT_USB_HOST` option, the `usb_host_uac` dependency, the build environments |

## Design notes

**Resampling.** AirPlay delivers 44.1 kHz and the speaker only takes 48 kHz. The stock sinc
resampler uses double-precision math and took about 40 % of a core on the ESP32-S3; the new
polyphase resampler takes about 6 % (0.5 ms per block instead of 3.2 ms).

**Queue depth and timing.** AirPlay keeps every speaker in sync with the sender's clock, so the
timing engine needs to know how much audio is queued between it and the speaker. The USB driver
does not report that. The output keeps a model instead: frames handed to the driver minus
elapsed time × 48 kHz. The model is corrected whenever a write finds the driver's ring buffer
full, the one moment the real depth is known. It also learns that the ESP32-S3's USB frame clock
runs 20.8 ppm slower than its system timer.

**Cores.** The USB host interrupt and tasks run on core 1. Wi-Fi, lwIP and the network receive
tasks run on core 0. With network tasks on core 1, the isochronous transfers went without data:
about 4 ms on every Wi-Fi burst for lwIP, and 12–49 ms every few seconds for the receive tasks of
an AirPlay realtime stream (video apps such as YouTube use this mode; music apps use buffered
mode). Either way the gap is audible.

**Standby.** A computer stops streaming to a USB speaker soon after the last
sound; streaming digital silence instead would keep the Companion 5 awake for good. After
30 s of silence the board stops the stream (the speaker's interface goes back to its
zero-bandwidth setting). The speaker stays on like that: tested for over 19 minutes. It only
goes to standby (red) once the USB bus is suspended, as when a computer sleeps, and it comes
back from standby muted (amber) until the control pod is touched, which nothing on USB can
undo. So the board suspends the bus only after an hour of silence. Both times are build
options: `CONFIG_USB_HOST_AUDIO_IDLE_STOP_S` and `CONFIG_USB_HOST_AUDIO_BUS_SUSPEND_S`.

**Unplugging the speaker.** An iPhone offers no remote-control channel (DACP) to this receiver,
so it cannot be asked to pause. When the speaker is unplugged, the board ends the AirPlay
session instead, and the phone stops.

## Measurements

Music (AirPlay buffered mode), 150 s each:

| | Stock resampler | New resampler | + queue model (current) |
|---|---|---|---|
| Audio task load | 63–74 % | 18–23 % | 15–16 % |
| Lowest queue depth | 4 ms | 57 ms | 65 ms |
| Queue underruns | 393 | 0 | 0 |
| Timing engine jumps | 159 | 0 | 0 |
| Sync error, mean / max | 2.1 / 16.8 ms | 0.99 / 3.5 ms | 0.038 / 0.11 ms |
| USB errors | 0 | 0 | 0 |

YouTube video from a Mac (AirPlay realtime mode: ALAC, 250 ms latency):

| | Receive tasks on core 1 (6 min) | On core 0 (9 min, current) |
|---|---|---|
| USB transfers stalled over 8 ms | dozens (12–49 ms) | 0 |
| Timing engine jumps (audible) | 12 | 0 |

How the lower-priority receive tasks held up the USB tasks on core 1 is not explained; it is
only measured that moving them stops it.

## Known limitations

- **Stereo only.** The firmware advertises 2 channels and plays them on the front left and right
  speakers. Receiving 5.1 over AirPlay 2 would mean rewriting the advertisement, negotiation,
  decoder and the whole audio chain.
- AirPlay volume is applied in software; the speaker's own USB volume is left as it is (the
  Companion 5 powers up at 57 %, which is only -1.35 dB). `CONFIG_USB_HOST_AUDIO_SPEAKER_VOLUME`
  can set it on connect, but is off: with it at 100 % the speaker once stayed silent with its
  light green, and it is not known whether the setting was the cause. For the loudest output,
  keep the phone's volume high and set the level with the control pod's knob.
- The speaker's own latency (`CONFIG_USB_HOST_AUDIO_LATENCY_MS`, 20 ms) is an estimate. It only
  matters for multi-room or video sync.
- If the USB transfers ever stall again, the queue model's correction makes the timing error
  worse for a moment (`model_full_sample()` in `audio_output_usbh.c`). With the stalls fixed it
  does not trigger.
- Not yet tested: recovery after a power cut, and many hours of continuous play.

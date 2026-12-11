"""Dump and decode the USB Audio Class 1.0 descriptors of a USB speaker.

Usage: python3 tools/dump_uac.py [VID PID]   (hex; default 05a7 1020 = Bose Companion 5)

Plug the speaker into the computer and run it. It only reads descriptors
(GET_DESCRIPTOR on the control endpoint) and changes nothing on the device.
Needs pyusb and libusb (pip install pyusb; brew install libusb or
apt install libusb-1.0-0). On Linux, run it with sudo or add a udev rule.
"""
import sys
import usb.core
import usb.backend.libusb1

VID = int(sys.argv[1], 16) if len(sys.argv) > 2 else 0x05A7
PID = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x1020

be = usb.backend.libusb1.get_backend()
if be is None:  # Homebrew on Apple silicon installs outside the default search path
    be = usb.backend.libusb1.get_backend(
        find_library=lambda _: "/opt/homebrew/lib/libusb-1.0.dylib")
if be is None:
    sys.exit("libusb not found: install it (brew install libusb / apt install libusb-1.0-0)")
dev = usb.core.find(idVendor=VID, idProduct=PID, backend=be)
if dev is None:
    sys.exit(f"No USB device {VID:04x}:{PID:04x} found")

print(f"Device {VID:04x}:{PID:04x}  bcdUSB={dev.bcdUSB:04x} class={dev.bDeviceClass} "
      f"ep0mps={dev.bMaxPacketSize0} bcdDevice={dev.bcdDevice:04x} configs={dev.bNumConfigurations}")

# Raw configuration descriptor
hdr = dev.ctrl_transfer(0x80, 6, 0x0200, 0, 9)
total = hdr[2] | (hdr[3] << 8)
raw = bytes(dev.ctrl_transfer(0x80, 6, 0x0200, 0, total))
print(f"Config: wTotalLength={total} bNumInterfaces={raw[4]} bmAttributes=0x{raw[7]:02x} "
      f"bMaxPower={raw[8] * 2} mA")
print("RAW:", raw.hex())
print()

TERM = {0x0101: "USB streaming", 0x0301: "Speaker", 0x0302: "Headphones",
        0x0304: "Desktop speaker", 0x0305: "Room speaker", 0x0306: "Communication speaker",
        0x0307: "LFE speaker", 0x0201: "Microphone", 0x0603: "Line connector",
        0x0602: "Digital audio interface", 0x0605: "SPDIF"}
CHAN = ["L", "R", "C", "LFE", "Ls", "Rs", "Lc", "Rc", "S", "Sl", "Sr", "T"]
SYNC = {0: "none", 1: "ASYNCHRONOUS", 2: "ADAPTIVE", 3: "SYNCHRONOUS"}
FU = ["Mute", "Volume", "Bass", "Mid", "Treble", "GraphicEQ", "AGC", "Delay",
      "BassBoost", "Loudness"]


def chans(mask):
    return "+".join(n for i, n in enumerate(CHAN) if mask & (1 << i)) or "none"


cls = sub = None
i = 0
while i < len(raw):
    ln, ty = raw[i], raw[i + 1]
    d = raw[i:i + ln]
    if ln == 0:
        break
    if ty == 4:
        cls, sub = d[5], d[6]
        name = {(1, 1): "AudioControl", (1, 2): "AudioStreaming", (1, 3): "MIDI"}.get(
            (cls, sub), {3: "HID", 1: "Audio?"}.get(cls, f"class {cls}"))
        print(f"\nINTERFACE {d[2]} alt {d[3]}: {name} (class {cls}/{sub}/{d[7]}), endpoints={d[4]}")
    elif ty == 5:
        addr, attr, mps, itv = d[2], d[3], d[4] | (d[5] << 8), d[6]
        ttype = ["control", "ISOCHRONOUS", "bulk", "interrupt"][attr & 3]
        extra = ""
        if attr & 3 == 1:
            extra = f" sync={SYNC[(attr >> 2) & 3]}"
            if ln >= 9:
                extra += f" bRefresh={d[7]} bSynchAddress=0x{d[8]:02x}"
        print(f"  ENDPOINT 0x{addr:02x} ({'IN' if addr & 0x80 else 'OUT'}) {ttype}{extra} "
              f"wMaxPacketSize={mps} bInterval={itv}")
    elif ty == 0x24 and cls == 1 and sub == 1:  # CS AudioControl
        st = d[2]
        if st == 1:
            print(f"  AC HEADER bcdADC={d[4]:x}.{d[3]:02x} total={d[5] | d[6] << 8} "
                  f"streaming ifaces={list(d[8:8 + d[7]])}")
        elif st == 2:
            wt = d[4] | d[5] << 8
            print(f"  INPUT TERMINAL id={d[3]} type=0x{wt:04x} ({TERM.get(wt, '?')}) "
                  f"channels={d[7]} config=0x{d[8] | d[9] << 8:04x} ({chans(d[8] | d[9] << 8)})")
        elif st == 3:
            wt = d[4] | d[5] << 8
            print(f"  OUTPUT TERMINAL id={d[3]} type=0x{wt:04x} ({TERM.get(wt, '?')}) source={d[7]}")
        elif st == 6:
            cs = d[5]
            n = (ln - 7) // cs if cs else 0
            ctl = []
            for c in range(n):
                v = int.from_bytes(d[6 + c * cs:6 + (c + 1) * cs], "little")
                names = [FU[b] for b in range(len(FU)) if v & (1 << b)]
                ctl.append(("master" if c == 0 else f"ch{c}") + ":" + ("/".join(names) or "-"))
            print(f"  FEATURE UNIT id={d[3]} source={d[4]} controlSize={cs} {' '.join(ctl)}")
        elif st == 4:
            print(f"  MIXER UNIT id={d[3]} inputs={list(d[5:5 + d[4]])} raw={d.hex()}")
        elif st == 5:
            print(f"  SELECTOR UNIT id={d[3]} inputs={list(d[5:5 + d[4]])}")
        else:
            print(f"  AC subtype {st}: {d.hex()}")
    elif ty == 0x24 and cls == 1 and sub == 2:  # CS AudioStreaming
        st = d[2]
        if st == 1:
            fmt = d[5] | d[6] << 8
            print(f"  AS GENERAL terminalLink={d[3]} delay={d[4]} formatTag=0x{fmt:04x} "
                  f"({'PCM' if fmt == 1 else 'AC-3' if fmt == 0x2001 else '?'})")
        elif st == 2:
            n = d[7]
            if n == 0:
                lo = int.from_bytes(d[8:11], "little")
                hi = int.from_bytes(d[11:14], "little")
                rates = f"continuous {lo}-{hi} Hz"
            else:
                rates = ", ".join(str(int.from_bytes(d[8 + 3 * k:11 + 3 * k], "little"))
                                  for k in range(n)) + " Hz"
            print(f"  FORMAT TYPE {d[3]}: channels={d[4]} subframe={d[5]} bytes "
                  f"bits={d[6]} rates=[{rates}]")
        else:
            print(f"  AS subtype {st}: {d.hex()}")
    elif ty == 0x25:
        attr = d[3]
        flags = [n for b, n in ((0, "SamplingFreqControl"), (1, "PitchControl"),
                                (7, "MaxPacketsOnly")) if attr & (1 << b)]
        print(f"    CS ENDPOINT attributes=0x{attr:02x} ({', '.join(flags) or 'none'}) "
              f"lockDelayUnits={d[4]} lockDelay={d[5] | d[6] << 8}")
    elif ty == 0x21 and cls == 3:
        print(f"  HID bcdHID={d[3]:x}.{d[2]:02x} reportDescLen={d[7] | d[8] << 8}")
    elif ty not in (2,):
        print(f"  desc type 0x{ty:02x}: {d.hex()}")
    i += ln

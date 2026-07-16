#!/usr/bin/env python3
"""
Standalone BLE controller for Moonside lamps (Nordic UART Service).

Usage:
  python3 moonside_ble.py scan                     # find devices
  python3 moonside_ble.py on                       # turn on
  python3 moonside_ble.py off                      # turn off
  python3 moonside_ble.py color 255 0 128          # set color
  python3 moonside_ble.py color 255 0 128 --brightness 80
  python3 moonside_ble.py theme rainbow3           # activate theme
  python3 moonside_ble.py theme fire2 --colors 255,50,0
  python3 moonside_ble.py raw "THEME.GRADIENT1.255,0,0,0,0,255"
  python3 moonside_ble.py interactive              # REPL mode

Set MOONSIDE_MAC to pin a specific device (on macOS this is a UUID).
"""

import argparse
import asyncio
import os
import sys

from bleak import BleakClient, BleakScanner

NUS_TX_UUID = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
NAME_PREFIXES = ("MOONSIDE",)


def build_color_cmd(r: int, g: int, b: int) -> str:
    return f"COLOR{r:03d}{g:03d}{b:03d}"


def build_brightness_cmd(level: int) -> str:
    return f"BRIGH{level:03d}"


def build_theme_cmd(name: str, colors: str | None) -> str:
    cmd = f"THEME.{name.upper()}."
    if colors:
        cmd += colors.rstrip(",") + ","
    return cmd


async def scan(timeout: float = 10.0):
    print(f"Scanning for {timeout:.0f}s...")
    devices = await BleakScanner.discover(timeout=timeout)
    found = False
    for d in sorted(devices, key=lambda d: (d.name or "").upper()):
        name = d.name or ""
        marker = " <-- Moonside" if name.upper().startswith(NAME_PREFIXES) else ""
        if name:
            print(f"  {d.address}  {name}{marker}")
            found = found or bool(marker)
    if not found:
        print(f"No device named {'/'.join(NAME_PREFIXES)}* found")


async def find_device(timeout: float = 10.0):
    address = os.environ.get("MOONSIDE_MAC")
    if address:
        device = await BleakScanner.find_device_by_address(address, timeout=timeout)
        if device is None:
            print(f"Device {address} not found", file=sys.stderr)
            sys.exit(1)
        return device
    device = await BleakScanner.find_device_by_filter(
        lambda d, ad: (d.name or "").upper().startswith(NAME_PREFIXES),
        timeout=timeout,
    )
    if device is None:
        print(f"No device named {'/'.join(NAME_PREFIXES)}* found", file=sys.stderr)
        sys.exit(1)
    return device


async def send_commands(cmds: list[str]):
    device = await find_device()
    print(f"Connecting to {device.name or device.address}...")
    async with BleakClient(device, timeout=15.0) as client:
        for cmd in cmds:
            print(f"TX {cmd}")
            await client.write_gatt_char(NUS_TX_UUID, cmd.encode("utf-8"), response=True)
            await asyncio.sleep(0.3)


async def interactive():
    device = await find_device()
    print(f"Connecting to {device.name or device.address}...")
    async with BleakClient(device, timeout=15.0) as client:
        print("Connected. Type commands (e.g. LEDON, COLOR255000128), 'quit' to exit.")
        loop = asyncio.get_running_loop()
        while True:
            line = await loop.run_in_executor(None, input, "> ")
            cmd = line.strip()
            if not cmd:
                continue
            if cmd.lower() in ("quit", "exit", "q"):
                break
            await client.write_gatt_char(NUS_TX_UUID, cmd.encode("utf-8"), response=True)
            print(f"TX {cmd}")


def main():
    parser = argparse.ArgumentParser(description="Moonside BLE controller")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="list BLE devices")
    p_scan.add_argument("--timeout", type=float, default=10.0)

    sub.add_parser("on", help="turn LED on")
    sub.add_parser("off", help="turn LED off")

    p_color = sub.add_parser("color", help="set solid color")
    p_color.add_argument("r", type=int)
    p_color.add_argument("g", type=int)
    p_color.add_argument("b", type=int)
    p_color.add_argument("--brightness", type=int, help="0-120")

    p_theme = sub.add_parser("theme", help="activate a theme")
    p_theme.add_argument("name")
    p_theme.add_argument("--colors", help="comma-separated RGB values, e.g. 255,50,0")

    p_raw = sub.add_parser("raw", help="send a raw command string")
    p_raw.add_argument("cmd")

    sub.add_parser("interactive", help="REPL mode")

    args = parser.parse_args()

    if args.command == "scan":
        asyncio.run(scan(args.timeout))
        return
    if args.command == "interactive":
        asyncio.run(interactive())
        return

    if args.command == "on":
        cmds = ["LEDON"]
    elif args.command == "off":
        cmds = ["LEDOFF"]
    elif args.command == "color":
        for v in (args.r, args.g, args.b):
            if not 0 <= v <= 255:
                parser.error("color values must be 0-255")
        cmds = ["LEDON", build_color_cmd(args.r, args.g, args.b)]
        if args.brightness is not None:
            if not 0 <= args.brightness <= 120:
                parser.error("brightness must be 0-120")
            cmds.append(build_brightness_cmd(args.brightness))
    elif args.command == "theme":
        cmds = ["LEDON", build_theme_cmd(args.name, args.colors)]
    elif args.command == "raw":
        cmds = [args.cmd]

    asyncio.run(send_commands(cmds))


if __name__ == "__main__":
    main()

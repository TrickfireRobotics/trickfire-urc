#!/usr/bin/env python3

import sys
import threading
import time
from collections.abc import Callable

import serial

BAUD_RATE = 115200
RESEND_PERIOD_SEC = 0.05

# ls -l /dev/serial/by-id/
DEFAULT_PORT = "/dev/serial/by-id/usb-Arduino__www.arduino.cc__0043_950383033313511080F1-if00"


def read_replies(ser: serial.Serial, stop_event: threading.Event) -> None:
    """Prints complete Uno replies as they arrive"""
    buffer = bytearray()

    while not stop_event.is_set():
        chunk = ser.read(256)
        if not chunk:
            continue

        buffer.extend(chunk)
        while b"\n" in buffer:
            line, _, buffer = buffer.partition(b"\n")
            message = line.rstrip(b"\r").decode("ascii", errors="replace")
            print(f"\nUno> {message}")


def resend_claw(
    ser: serial.Serial, get_value: Callable[[], float], stop_event: threading.Event
) -> None:
    """Keeps the Uno's command fresh so its watchdog doesn't stop the claw"""
    while not stop_event.is_set():
        ser.write(f"claw {get_value():.3f}\n".encode("ascii"))
        time.sleep(RESEND_PERIOD_SEC)


def main(port: str) -> None:
    ser = serial.Serial(port, BAUD_RATE, timeout=0.1)

    value = 0.0
    value_lock = threading.Lock()
    stop_event = threading.Event()

    def get_value() -> float:
        with value_lock:
            return value

    reader = threading.Thread(target=read_replies, args=(ser, stop_event), daemon=True)
    sender = threading.Thread(target=resend_claw, args=(ser, get_value, stop_event), daemon=True)
    reader.start()
    sender.start()

    try:
        print("Enter a speed from -1.0 (close) to 1.0 (open), 0 or enter to stop, q to quit")

        while True:
            text = input("> ").strip().lower()
            if text == "q":
                break

            text = text or "0"
            try:
                new_value = max(-1.0, min(1.0, float(text)))
            except ValueError:
                print("Enter a number between -1.0 and 1.0, 0 to stop, or q to quit")
                continue

            with value_lock:
                value = new_value
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        with value_lock:
            value = 0.0
        time.sleep(RESEND_PERIOD_SEC * 2)
        stop_event.set()
        reader.join()
        sender.join()
        ser.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PORT)

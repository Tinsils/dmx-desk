import time
import socket
import struct
import serial
from serial.tools import list_ports

class LightingEngine:
    def __init__(self):
        self.live = [0] * 512
        self.master = 1.0
        self.output = "Simulator"

        # ENTTEC
        self.enttec = None

        # Art-Net
        self.artnet_ip = "255.255.255.255"
        self.artnet_port = 6454
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

    # ---------- OUTPUT SELECT ----------
    def set_output(self, name):
        self.output = name

        if name == "ENTTEC USB DMX":
            self.open_enttec()
        else:
            self.close_enttec()

    # ---------- ENTTEC ----------
    def open_enttec(self):
        self.close_enttec()

        for p in list_ports.comports():
            desc = f"{p.description} {p.manufacturer}".lower()
            if "enttec" in desc or "dmx" in desc:
                try:
                    self.enttec = serial.Serial(p.device, 57600, timeout=1)
                    print("ENTTEC found on", p.device)
                    return
                except Exception as e:
                    print("ENTTEC open failed:", e)

        print("No ENTTEC device found")

    def close_enttec(self):
        if self.enttec:
            try:
                self.enttec.close()
            except:
                pass
            self.enttec = None

    def send_enttec(self, frame):
        if not self.enttec:
            return

        # ENTTEC USB Pro packet
        packet = (
            b"\x7E"        # Start
            b"\x06"        # Send DMX
            + struct.pack("<H", len(frame) + 1)
            + b"\x00"
            + bytes(frame)
            + b"\xE7"
        )

        self.enttec.write(packet)

    # ---------- ART-NET ----------
    def send_artnet(self, frame):
        header = b"Art-Net\x00"
        opcode = struct.pack("<H", 0x5000)
        prot = struct.pack(">H", 14)
        seq = b"\x00"
        phys = b"\x00"
        uni = struct.pack("<H", 0)
        length = struct.pack(">H", 512)

        packet = header + opcode + prot + seq + phys + uni + length + bytes(frame)
        self.sock.sendto(packet, (self.artnet_ip, self.artnet_port))

    # ---------- MAIN LOOP ----------
    def render(self):
        while True:
            frame = [int(v * self.master) for v in self.live]

            if self.output == "ENTTEC USB DMX":
                self.send_enttec(frame)

            elif self.output == "Art-Net":
                self.send_artnet(frame)

            time.sleep(0.03)  # ~30 FPS

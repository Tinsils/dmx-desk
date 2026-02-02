try:
    import serial
except:
    serial = None


class EnttecDMX:
    def __init__(self, port=None):
        self.enabled = False

        if port and serial:
            try:
                self.ser = serial.Serial(port, 57600)
                self.enabled = True
                print("ENTTEC connected")
            except:
                print("ENTTEC not found – running in virtual mode")
        else:
            print("Virtual DMX mode")

    def send(self, data):
        if not self.enabled:
            print("DMX:", data[:8])
            return

        data = data[:512] + [0] * (512 - len(data))
        packet = bytearray([0x7E, 6, len(data), 0])
        packet += bytes(data)
        packet += bytearray([0xE7])
        self.ser.write(packet)

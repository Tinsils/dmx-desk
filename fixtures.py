class Fixture:
    def __init__(self, name, address, channels):
        self.name = name
        self.address = address
        self.channels = channels
        self.x = 50
        self.y = 50
        self.angle = 0   # direction in degrees

    def map(self, values, engine):
        for i, val in enumerate(values):
            ch = self.address - 1 + i
            engine.live[ch] = val

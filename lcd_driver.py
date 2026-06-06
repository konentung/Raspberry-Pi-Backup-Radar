import smbus2 as smbus
import time

class LCD:
    def __init__(self, addr=0x27, bus_num=1):
        self.bus = smbus.SMBus(bus_num)
        self.addr = addr
        self.init()

    def write_word(self, data):
        # 0x08 為開啟背光
        self.bus.write_byte(self.addr, (data | 0x08))

    def send_command(self, cmd):
        # 傳送高 4 位元
        for val in [(cmd & 0xF0), (cmd & 0xF0) | 0x04, (cmd & 0xF0)]:
            self.write_word(val)
        # 傳送低 4 位元
        for val in [((cmd << 4) & 0xF0), ((cmd << 4) & 0xF0) | 0x04, ((cmd << 4) & 0xF0)]:
            self.write_word(val)
        time.sleep(0.002)

    def send_data(self, data):
        # 傳送高 4 位元
        for val in [(data & 0xF0) | 0x05, (data & 0xF0) | 0x01]:
            self.write_word(val)
        # 傳送低 4 位元
        for val in [((data << 4) & 0xF0) | 0x05, ((data << 4) & 0xF0) | 0x01]:
            self.write_word(val)
        time.sleep(0.002)

    def init(self):
        time.sleep(0.05)          # 等待 LCD 上電穩定
        self.send_command(0x33)   # 8-bit 模式
        time.sleep(0.005)
        self.send_command(0x32)   # 切換為 4-bit 模式
        time.sleep(0.005)
        self.send_command(0x28)   # 4-bit、2 行、5x8 字型
        self.send_command(0x0C)   # 顯示開、不顯示游標
        self.send_command(0x06)   # 輸入模式：游標右移（缺這行會亂碼/疊字）
        self.send_command(0x01)   # 清除畫面
        time.sleep(0.005)

    def display_text(self, x, y, text):
        addr = 0x80 + x if y == 0 else 0xC0 + x
        self.send_command(addr)
        for c in text[:16-x]: # 確保不超出 16 字元
            self.send_data(ord(c))

    def clear(self):
        self.send_command(0x01)
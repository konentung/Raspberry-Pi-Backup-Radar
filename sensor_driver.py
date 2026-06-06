import RPi.GPIO as GPIO
import time

class HCSR04:
    def __init__(self, trigger_pin, echo_pin):
        self.trigger = trigger_pin
        self.echo = echo_pin
        GPIO.setup(self.trigger, GPIO.OUT)
        GPIO.setup(self.echo, GPIO.IN)

    def get_distance(self):
        # 送出 10微秒的觸發訊號
        GPIO.output(self.trigger, True)
        time.sleep(0.00001)
        GPIO.output(self.trigger, False)

        pulse_start = time.time()
        timeout = pulse_start + 0.04  # 40ms 超時限制

        # 等待 Echo 變為高電位
        while GPIO.input(self.echo) == 0:
            pulse_start = time.time()
            if pulse_start > timeout:
                return None

        # 等待 Echo 變為低電位
        pulse_end = time.time()
        while GPIO.input(self.echo) == 1:
            pulse_end = time.time()
            if pulse_end > timeout:
                return None

        duration = pulse_end - pulse_start
        # 距離計算公式：(時間 * 音速343m/s) / 2
        distance = round(duration * 17150, 1)
        
        # 過濾不合理的數值
        if distance > 400 or distance < 2:
            return None
        return distance
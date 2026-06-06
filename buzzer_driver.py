import RPi.GPIO as GPIO


class Buzzer:
    """被動式蜂鳴器 (Passive Buzzer) 的 PWM 控制封裝。

    透過改變 PWM 頻率發出不同音高，並可隨時開啟 / 關閉發聲。
    """

    def __init__(self, pin, default_freq=2000):
        self.pin = pin
        self.default_freq = default_freq
        self.playing = False

        GPIO.setup(self.pin, GPIO.OUT)
        # 初始化 PWM，duty cycle 之後在 on() 才啟動
        self.pwm = GPIO.PWM(self.pin, self.default_freq)

    def on(self, freq=None):
        """開始發聲，可指定頻率 (Hz)。"""
        target = freq if freq else self.default_freq
        # 必須先 start 再 ChangeFrequency，否則尚未啟動的 PWM 改頻率會丟例外
        if not self.playing:
            self.pwm.start(50)  # 50% duty cycle 音量適中
            self.playing = True
        self.pwm.ChangeFrequency(target)

    def off(self):
        """停止發聲。"""
        if self.playing:
            self.pwm.stop()
            self.playing = False

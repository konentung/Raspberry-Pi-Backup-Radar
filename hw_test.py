#!/usr/bin/env python3
"""LED + 蜂鳴器 獨立硬體測試

用途：不牽涉超音波 / LCD / Flask，只單純驗證 GPIO21 的 LED 與 GPIO18
的無源蜂鳴器接線是否正常。

執行： sudo python3 hw_test.py
"""
import time
import RPi.GPIO as GPIO

LED_PIN = 16      # 警示 LED (接 GPIO16)
BUZZER_PIN = 17   # 無源蜂鳴器 (軟體 PWM，接 GPIO17)

GPIO.setwarnings(False)
GPIO.setmode(GPIO.BCM)
GPIO.setup(LED_PIN, GPIO.OUT)
GPIO.setup(BUZZER_PIN, GPIO.OUT)

try:
    # ---- 1) LED 測試：閃 5 次 ----
    print(">>> LED 測試：GPIO16 應該閃爍 5 次")
    for i in range(5):
        GPIO.output(LED_PIN, 1)
        print(f"    LED ON  ({i + 1}/5)")
        time.sleep(0.5)
        GPIO.output(LED_PIN, 0)
        time.sleep(0.5)

    # ---- 2) 蜂鳴器測試：三種音高各響 0.5 秒 ----
    print(">>> 蜂鳴器測試：GPIO17 應該發出三個不同音高")
    pwm = GPIO.PWM(BUZZER_PIN, 1000)
    pwm.start(50)  # 50% duty cycle
    for freq in (1000, 2000, 3000):
        print(f"    嗶 {freq} Hz")
        pwm.ChangeFrequency(freq)
        time.sleep(0.5)
    pwm.stop()

    print(">>> 測試完成。若 LED 沒閃或蜂鳴器沒響，問題在接線或腳位被佔用。")
finally:
    GPIO.cleanup()

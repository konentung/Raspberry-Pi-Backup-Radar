#!/usr/bin/env python3
"""倒車雷達偵測應用 - 主程式

功能：
  1. HC-SR04 超音波量測距離
  2. LED 閃爍頻率隨距離連續變快（越接近緊急距離閃越快）
  3. 蜂鳴器嗶聲隨距離連續變急促（危險時近乎連續快速嗶嗶聲）
  4. I2C LCD 顯示即時距離與安全狀態（對照網頁）
  5. Flask 網頁顯示各種狀態
"""
import time
import threading

import RPi.GPIO as GPIO
from flask import Flask, jsonify, render_template

# 匯入自定義硬體模組
from lcd_driver import LCD
from sensor_driver import HCSR04
from buzzer_driver import Buzzer

# ================= GPIO 腳位定義 =================
TRIG_PIN = 23      # 超音波觸發 (同文件)
ECHO_PIN = 24      # 超音波回波 (同文件)
LED_PIN = 16       # 警示 LED (接 GPIO16)
BUZZER_PIN = 17    # 被動式蜂鳴器 (軟體 PWM，接 GPIO17)
LCD_ADDR = 0x27    # I2C LCD 位址 (同文件)

# ================= 距離分級門檻 (cm) =================
SAFE_DIST = 20.0     # 大於此距離視為安全 (無反應)
WARN_DIST = 10.0     # 進入警告區間
DANGER_DIST = 5.0    # 進入危險區間 (反應最急促)

# LED 閃爍半週期 (秒)：越近越短 → 閃越快 (連續漸進)
LED_BLINK_MIN = 0.04   # 緊急距離時的最快閃爍
LED_BLINK_MAX = 0.50   # 剛進入警示範圍時的最慢閃爍

# 蜂鳴器嗶聲間隔 (秒)：越近越短 → 越急促 (連續漸進)
BEEP_MIN = 0.04        # 緊急距離時近乎連續的快速嗶嗶聲
BEEP_MAX = 0.50        # 剛進入警示範圍時的最慢嗶聲
BEEP_DURATION = 0.05   # 每一聲嗶的長度
BUZZER_FREQ = 2500     # 蜂鳴器音高 (Hz)

# ================= 初始化 =================
app = Flask(__name__)

GPIO.setwarnings(False)
GPIO.setmode(GPIO.BCM)

# 硬體實例化（各自獨立 try/except：單一硬體失敗不會讓整支程式崩潰）
mylcd = None
sonar = None
buzzer = None

try:
    mylcd = LCD(addr=LCD_ADDR)
    print(f"[init] LCD OK (addr={hex(LCD_ADDR)})")
except Exception as e:
    print(f"[init] LCD 初始化失敗：{e}  → 請用 'sudo i2cdetect -y 1' 確認位址 (常見 0x27 或 0x3F)")

try:
    sonar = HCSR04(trigger_pin=TRIG_PIN, echo_pin=ECHO_PIN)
    print("[init] 超音波 OK")
except Exception as e:
    print(f"[init] 超音波初始化失敗：{e}")

try:
    buzzer = Buzzer(BUZZER_PIN)
    print(f"[init] 蜂鳴器 OK (GPIO{BUZZER_PIN})")
except Exception as e:
    print(f"[init] 蜂鳴器初始化失敗：{e}")

try:
    GPIO.setup(LED_PIN, GPIO.OUT)
    GPIO.output(LED_PIN, 0)
    print(f"[init] LED OK (GPIO{LED_PIN})")
except Exception as e:
    print(f"[init] LED 初始化失敗：{e}")


def self_test():
    """開機自我測試：不靠超音波，直接驗證 LED / 蜂鳴器 / LCD 接線是否正常。"""
    print("[self_test] 開始硬體自我測試 …")

    # LED 亮 1 秒
    try:
        GPIO.output(LED_PIN, 1)
        print("[self_test] LED 應該亮起")
        time.sleep(1)
        GPIO.output(LED_PIN, 0)
    except Exception as e:
        print(f"[self_test] LED 失敗：{e}")

    # 蜂鳴器嗶 0.5 秒
    if buzzer is not None:
        try:
            buzzer.on(BUZZER_FREQ)
            print("[self_test] 蜂鳴器應該響起")
            time.sleep(0.5)
            buzzer.off()
        except Exception as e:
            print(f"[self_test] 蜂鳴器失敗：{e}")

    # LCD 顯示測試字串
    if mylcd is not None:
        try:
            mylcd.clear()
            mylcd.display_text(0, 0, "ReverseRadar".ljust(16))
            mylcd.display_text(0, 1, "SELF TEST OK".ljust(16))
            print("[self_test] LCD 應該顯示 SELF TEST OK")
            time.sleep(1)
        except Exception as e:
            print(f"[self_test] LCD 失敗：{e}")

    print("[self_test] 自我測試結束")

# 提供給網頁的即時狀態
web_data = {
    "distance": "--.-",   # 目前距離 (cm)
    "direction": "REVERSE",  # 車行狀態
    "level": "SAFE",       # 警示等級文字
    "status": "GREEN",     # 顏色狀態 (對應前端 CSS class)
    "led_state": "OFF",    # LED 狀態
    "buzzer": "OFF",       # 蜂鳴器狀態
}

# 致動器執行緒共用的控制狀態
# led_interval / beep_interval 為 None 代表停止 (安全範圍)，否則為目前間隔秒數
actuator_state = {
    "level": 0,                # 0:安全 1:注意 2:警告 3:危險
    "led_interval": None,      # LED 閃爍半週期 (None=熄滅)
    "beep_interval": None,     # 蜂鳴器嗶聲間隔 (None=靜音)
}


# ================= 邏輯函式 =================
def classify(dist):
    """依距離回傳警示等級資訊。

    Returns: (level, level_text, status_color)
      level: 0=安全 1=注意 2=警告 3=危險
    """
    if dist is None or dist > SAFE_DIST:
        return 0, "SAFE", "GREEN"
    if dist > WARN_DIST:
        return 1, "CAUTION", "YELLOW"
    if dist > DANGER_DIST:
        return 2, "WARNING", "RED"
    return 3, "DANGER", "RED"


def calc_interval(dist, min_interval, max_interval):
    """把距離連續映射為間隔秒數，越近間隔越短 (反應越頻繁)。

    - 距離 >= SAFE_DIST 或量測失敗：回傳 None (停止反應)
    - 距離 <= DANGER_DIST：回傳 min_interval (最急促)
    - 中間：在 [min_interval, max_interval] 之間線性內插
    """
    if dist is None or dist >= SAFE_DIST:
        return None
    d = max(DANGER_DIST, min(SAFE_DIST, dist))
    ratio = (d - DANGER_DIST) / (SAFE_DIST - DANGER_DIST)  # 0=危險 1=接近安全
    return min_interval + ratio * (max_interval - min_interval)


# ================= 網頁路由 =================
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/data")
def get_data():
    return jsonify(web_data)


# ================= 感測執行緒 =================
def sensor_loop():
    """量測距離、更新狀態與 LCD。"""
    global web_data
    last_lcd_update = 0

    while True:
        try:
            if sonar is None:
                time.sleep(0.5)
                continue
            dist = sonar.get_distance()
            level, level_text, status = classify(dist)

            # 依距離連續計算 LED 閃爍與蜂鳴器嗶聲間隔（越近越頻繁）
            led_interval = calc_interval(dist, LED_BLINK_MIN, LED_BLINK_MAX)
            beep_interval = calc_interval(dist, BEEP_MIN, BEEP_MAX)

            # 更新致動器控制狀態（LED、蜂鳴器執行緒會讀取）
            actuator_state["level"] = level
            actuator_state["led_interval"] = led_interval
            actuator_state["beep_interval"] = beep_interval

            # 更新網頁資料
            web_data["distance"] = str(dist) if dist is not None else "--.-"
            web_data["level"] = level_text
            web_data["status"] = status
            web_data["led_state"] = "OFF" if led_interval is None else "BLINK"
            web_data["buzzer"] = "OFF" if beep_interval is None else "BEEP"

            # 每 0.5 秒更新一次 LCD，避免過度刷新；內容對照網頁（距離 + 安全狀態）
            now = time.time()
            if mylcd is not None and now - last_lcd_update > 0.5:
                try:
                    dist_str = web_data["distance"]
                    mylcd.display_text(0, 0, f"Dist:{dist_str} cm".ljust(16))
                    mylcd.display_text(0, 1, level_text.ljust(16))
                except Exception as e:
                    # LCD I2C 不穩不應影響感測與 LED/蜂鳴器
                    print(f"[lcd] I2C 寫入失敗（檢查接線/降低 I2C 速率）：{e}")
                last_lcd_update = now

            time.sleep(0.1)
        except Exception as e:
            # 單次量測失敗不應中斷整個迴圈
            print(f"[sensor_loop] error: {e}")
            time.sleep(0.2)


# ================= 蜂鳴器執行緒 =================
def buzzer_loop():
    """嗶聲間隔隨距離連續縮短：越近嗶得越急促，危險時近乎連續快速嗶嗶聲。"""
    while True:
        try:
            if buzzer is None:
                time.sleep(0.5)
                continue
            interval = actuator_state["beep_interval"]

            if interval is None:
                # 安全範圍：靜音
                buzzer.off()
                time.sleep(0.05)
            else:
                # 嗶一聲，再依距離決定靜音間隔（越近間隔越短）
                buzzer.on(BUZZER_FREQ)
                time.sleep(BEEP_DURATION)
                buzzer.off()
                time.sleep(interval)
        except Exception as e:
            print(f"[buzzer_loop] error: {e}")
            time.sleep(0.2)


# ================= LED 執行緒 =================
def led_loop():
    """LED 閃爍頻率隨距離連續變化：越近閃越快，安全範圍熄滅。"""
    while True:
        try:
            interval = actuator_state["led_interval"]

            if interval is None:
                # 安全範圍：熄滅
                GPIO.output(LED_PIN, 0)
                time.sleep(0.05)
            else:
                # 閃爍，半週期越短閃得越快（越接近緊急距離）
                GPIO.output(LED_PIN, 1)
                time.sleep(interval)
                GPIO.output(LED_PIN, 0)
                time.sleep(interval)
        except Exception as e:
            print(f"[led_loop] error: {e}")
            time.sleep(0.2)


# ================= 主程式 =================
if __name__ == "__main__":
    try:
        # 開機先做硬體自我測試，方便排除接線/位址問題
        self_test()

        threading.Thread(target=sensor_loop, daemon=True).start()
        threading.Thread(target=buzzer_loop, daemon=True).start()
        threading.Thread(target=led_loop, daemon=True).start()

        app.run(host="0.0.0.0", port=5000, debug=False)
    finally:
        buzzer.off()
        GPIO.cleanup()

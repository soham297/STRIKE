import time
import board
import adafruit_dht

dht = adafruit_dht.DHT11(board.D4)

while True:
    try:
        temperature = dht.temperature
        humidity = dht.humidity

        if temperature is not None and humidity is not None:
            print(f"Temp: {temperature}°C  Humidity: {humidity}%")

    except RuntimeError:
        pass  # ignore errors silently

    time.sleep(2)

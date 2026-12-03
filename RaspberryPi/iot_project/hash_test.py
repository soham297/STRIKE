import time
import board
import adafruit_dht
import hashlib

dht = adafruit_dht.DHT11(board.D4)

while True:
    try:
        temperature = dht.temperature
        humidity = dht.humidity

        if temperature is not None and humidity is not None:
            timestamp = time.time()

            data = f"{temperature},{humidity},{timestamp}"

            hash_value = hashlib.sha256(data.encode()).hexdigest()

            print("Data:", data)
            print("Hash:", hash_value)
            print("----------------------")

    except RuntimeError:
        pass

    time.sleep(3)

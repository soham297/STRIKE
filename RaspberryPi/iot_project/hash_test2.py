import adafruit_dht
import board
import hashlib
import time

dht = adafruit_dht.DHT11(board.D4)

while True:
    try:
        temperature = dht.temperature
        humidity = dht.humidity

        if temperature and humidity:
            data = f"{temperature},{humidity}"
            hash_value = hashlib.sha256(data.encode()).hexdigest()

            print("Temp:", temperature, "Humidity:", humidity)
            print("Hash:", hash_value)

        time.sleep(5)

    except Exception as e:
        print("Retrying...", e)
        time.sleep(2)

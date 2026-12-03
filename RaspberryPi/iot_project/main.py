import adafruit_dht
import board
import hashlib
import time
from send_hash2 import send_to_blockchain

dht = adafruit_dht.DHT11(board.D4)

while True:
    try:
        temperature = dht.temperature
        humidity = dht.humidity

        if temperature and humidity:
            data = f"{temperature},{humidity}"
            hash_value = hashlib.sha256(data.encode()).hexdigest()

            print("Sending hash:", hash_value)

            send_to_blockchain(hash_value)

        time.sleep(10)

    except Exception as e:
        print("Error:", e)
        time.sleep(3)

import pandas as pd
import random
from datetime import datetime, timedelta

random.seed(42)

rows = []

start = datetime(2026, 7, 29, 9, 0, 0)

machines = [
    ("M01", "LINE-A"),
    ("M02", "LINE-A"),
    ("M03", "LINE-B")
]

for machine, line in machines:

    current_time = start

    for i in range(70):

        # -------- NORMAL --------
        if i < 30:

            temp = random.uniform(34, 48)
            vib = random.uniform(0.20, 0.90)
            acoustic = random.uniform(18, 35)
            current = random.uniform(4.0, 6.0)

        # -------- WARNING --------
        elif i < 45:

            temp = random.uniform(55, 75)
            vib = random.uniform(1.0, 2.2)
            acoustic = random.uniform(40, 60)
            current = random.uniform(6.5, 8.5)

        # -------- FAULT --------
        elif i < 60:

            temp = random.uniform(88, 105)
            vib = random.uniform(3.2, 5.5)
            acoustic = random.uniform(72, 95)
            current = random.uniform(11.0, 14.0)

        # -------- RECOVERY --------
        else:

            temp = random.uniform(38, 50)
            vib = random.uniform(0.4, 1.0)
            acoustic = random.uniform(22, 38)
            current = random.uniform(4.5, 6.5)

        rows.append({

            "timestamp": current_time.strftime("%Y-%m-%d %H:%M:%S"),

            "machine_id": machine,

            "temperature": round(temp,2),

            "vibration": round(vib,2),

            "acoustic": round(acoustic,2),

            "current": round(current,2)

        })

        current_time += timedelta(seconds=10)

    start += timedelta(hours=1)

df = pd.DataFrame(rows)

df.to_csv("dataset/live_sensor_data.csv", index=False)

print("="*60)
print("Live Dataset Generated Successfully")
print("Total Records :", len(df))
print("Machines      :", df["machine_id"].nunique())
print("="*60)
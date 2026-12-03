import pandas as pd
import matplotlib.pyplot as plt

df = pd.read_csv("dataset/selected_dataset.csv")

df["timestamp"] = pd.to_datetime(df["timestamp"])

plt.figure(figsize=(14,7))

plt.plot(df["timestamp"], df["temperature"], label="Temperature")
plt.plot(df["timestamp"], df["vibration"], label="Vibration")
plt.plot(df["timestamp"], df["acoustic"], label="Acoustic")
plt.plot(df["timestamp"], df["current"], label="Current")

plt.title(
    "Industrial Sensor Readings Over Time",
    fontsize=16,
    fontweight="bold"
)

plt.xlabel("Time")
plt.ylabel("Sensor Value")

plt.legend()
plt.grid(alpha=0.3)

plt.xticks(rotation=30)

plt.tight_layout()

plt.savefig(
    "figures/sensor_timeline.png",
    dpi=300
)

plt.show()

print("Sensor Timeline Generated")
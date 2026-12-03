import pandas as pd

df = pd.read_csv("dataset/industrial_dataset.csv")

selected = df[
    [
        "timestamp",
        "machine_id",
        "temperature",
        "vibration",
        "acoustic",
        "current",
        "label"
    ]
]

selected.to_csv(
    "dataset/selected_dataset.csv",
    index=False
)

print(selected.head())

print("\nSelected Dataset Saved.")
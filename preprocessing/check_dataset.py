import pandas as pd

# Load dataset
df = pd.read_csv("dataset/industrial_dataset.csv")

print("=" * 60)
print("STRIKE DATASET SUMMARY")
print("=" * 60)

print("\nFirst 5 Records:")
print(df.head())

print("\nDataset Shape:")
print(df.shape)

print("\nColumns:")
print(df.columns.tolist())

print("\nMissing Values:")
print(df.isnull().sum())

print("\nData Types:")
print(df.dtypes)

print("\nLabel Distribution:")
print(df["label"].value_counts())

print("\nMachine IDs:")
print(df["machine_id"].unique())

print("\nStatistical Summary:")
print(df.describe())

print("\nDataset Loaded Successfully!")
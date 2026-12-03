import pandas as pd
import matplotlib.pyplot as plt

# ----------------------------------------
# Load Dataset
# ----------------------------------------

df = pd.read_csv("dataset/selected_dataset.csv")

# ----------------------------------------
# Count Classes
# ----------------------------------------

counts = df["label"].value_counts().sort_index()

normal = counts.get(0, 0)
fault = counts.get(1, 0)

labels = ["Normal", "Fault"]
values = [normal, fault]

# ----------------------------------------
# Plot
# ----------------------------------------

plt.figure(figsize=(7,6))

bars = plt.bar(
    labels,
    values,
    color=["#4CAF50", "#E53935"],
    edgecolor="black",
    linewidth=2
)

plt.title(
    "Dataset Class Distribution",
    fontsize=16,
    fontweight="bold"
)

plt.xlabel("Class", fontsize=13)
plt.ylabel("Number of Samples", fontsize=13)

plt.grid(axis="y", linestyle="--", alpha=0.4)

for bar in bars:

    height = bar.get_height()

    plt.text(
        bar.get_x() + bar.get_width()/2,
        height + 2,
        str(int(height)),
        ha="center",
        fontsize=12,
        fontweight="bold"
    )

plt.tight_layout()

plt.savefig(
    "figures/dataset_distribution.png",
    dpi=300
)

plt.show()

print("="*60)
print("Dataset Distribution Figure Generated")
print("="*60)
print("Normal Samples :", normal)
print("Fault Samples  :", fault)
print("="*60)
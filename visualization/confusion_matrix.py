import pandas as pd
import joblib
import matplotlib.pyplot as plt
from sklearn.metrics import confusion_matrix

# -----------------------------
# Load Model
# -----------------------------

model = joblib.load("ai/random_forest_model.pkl")

# -----------------------------
# Load Dataset
# -----------------------------

df = pd.read_csv("dataset/selected_dataset.csv")

features = [
    "temperature",
    "vibration",
    "acoustic",
    "current"
]

X = df[features]
y = df["label"]

pred = model.predict(X)

cm = confusion_matrix(y, pred)

# -----------------------------
# Plot
# -----------------------------

plt.figure(figsize=(6,6))

plt.imshow(cm)

plt.title(
    "Confusion Matrix",
    fontsize=16,
    fontweight="bold"
)

plt.colorbar()

classes = ["Normal","Fault"]

plt.xticks([0,1], classes)
plt.yticks([0,1], classes)

plt.xlabel("Predicted Label", fontsize=12)
plt.ylabel("True Label", fontsize=12)

for i in range(2):
    for j in range(2):

        plt.text(
            j,
            i,
            str(cm[i,j]),
            ha="center",
            va="center",
            fontsize=18,
            color="white" if cm[i,j] > cm.max()/2 else "black",
            fontweight="bold"
        )

plt.tight_layout()

plt.savefig(
    "figures/confusion_matrix.png",
    dpi=300
)

plt.show()

print("Confusion Matrix Generated Successfully")
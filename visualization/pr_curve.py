import pandas as pd
import joblib
import matplotlib.pyplot as plt

from sklearn.metrics import precision_recall_curve
from sklearn.metrics import average_precision_score

model = joblib.load("ai/random_forest_model.pkl")

df = pd.read_csv("dataset/selected_dataset.csv")

features = [
    "temperature",
    "vibration",
    "acoustic",
    "current"
]

X = df[features]
y = df["label"]

prob = model.predict_proba(X)[:,1]

precision, recall, _ = precision_recall_curve(y, prob)

ap = average_precision_score(y, prob)

plt.figure(figsize=(7,6))

plt.plot(
    recall,
    precision,
    linewidth=3,
    label=f"AP = {ap:.3f}"
)

plt.xlabel("Recall")
plt.ylabel("Precision")

plt.title(
    "Precision-Recall Curve",
    fontsize=16,
    fontweight="bold"
)

plt.grid(alpha=0.4)

plt.legend()

plt.tight_layout()

plt.savefig(
    "figures/pr_curve.png",
    dpi=300
)

plt.show()

print("Precision Recall Curve Generated")
import pandas as pd
import joblib
import matplotlib.pyplot as plt

from sklearn.metrics import roc_curve
from sklearn.metrics import auc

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

fpr, tpr, _ = roc_curve(y, prob)

roc_auc = auc(fpr, tpr)

plt.figure(figsize=(7,6))

plt.plot(
    fpr,
    tpr,
    linewidth=3,
    label=f"AUC = {roc_auc:.3f}"
)

plt.plot(
    [0,1],
    [0,1],
    "--"
)

plt.xlabel("False Positive Rate")
plt.ylabel("True Positive Rate")

plt.title(
    "ROC Curve",
    fontsize=16,
    fontweight="bold"
)

plt.legend()

plt.grid(alpha=0.4)

plt.tight_layout()

plt.savefig(
    "figures/roc_curve.png",
    dpi=300
)

plt.show()

print("ROC Curve Generated")
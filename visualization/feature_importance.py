import joblib
import matplotlib.pyplot as plt
import pandas as pd

# ----------------------------------------
# Load Model
# ----------------------------------------

model = joblib.load("ai/random_forest_model.pkl")

features = [
    "temperature",
    "vibration",
    "acoustic",
    "current"
]

importance = model.feature_importances_

df = pd.DataFrame({
    "Feature": features,
    "Importance": importance
})

df = df.sort_values(
    by="Importance",
    ascending=True
)

# ----------------------------------------
# Plot
# ----------------------------------------

plt.figure(figsize=(8,5))

plt.barh(
    df["Feature"],
    df["Importance"],
    color="steelblue",
    edgecolor="black"
)

plt.xlabel("Importance", fontsize=12)

plt.title(
    "Random Forest Feature Importance",
    fontsize=15,
    fontweight="bold"
)

for i, value in enumerate(df["Importance"]):

    plt.text(
        value + 0.003,
        i,
        f"{value:.3f}",
        va="center",
        fontsize=10
    )

plt.tight_layout()

plt.savefig(
    "figures/feature_importance.png",
    dpi=300
)

plt.show()

print("="*60)
print("Feature Importance Figure Generated")
print("="*60)
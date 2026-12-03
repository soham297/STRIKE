import json
import matplotlib.pyplot as plt

with open("logs/batches.json","r") as f:
    batches=json.load(f)

risk=[]

for b in batches:
    risk.append(b["risk_level"])

levels=["LOW","MEDIUM","HIGH"]

counts=[]

for level in levels:
    counts.append(risk.count(level))

plt.figure(figsize=(7,6))

bars=plt.bar(
    levels,
    counts,
    color=["green","orange","red"],
    edgecolor="black"
)

plt.title(
    "Industrial Batch Risk Levels",
    fontsize=16,
    fontweight="bold"
)

plt.ylabel("Number of Batches")

for b in bars:

    h=b.get_height()

    plt.text(
        b.get_x()+b.get_width()/2,
        h,
        str(int(h)),
        ha="center",
        fontsize=12
    )

plt.tight_layout()

plt.savefig(
    "figures/risk_distribution.png",
    dpi=300
)

plt.show()

print("Risk Distribution Generated")
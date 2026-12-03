import json
import matplotlib.pyplot as plt

with open("logs/batches.json","r") as f:
    batches=json.load(f)

ids=[]
incidents=[]

for b in batches:

    ids.append(b["batch_id"])

    incidents.append(b["total_incidents"])

plt.figure(figsize=(10,5))

plt.plot(
    ids,
    incidents,
    marker="o",
    linewidth=2
)

plt.title(
    "Industrial Audit Batches Stored on Blockchain",
    fontsize=16,
    fontweight="bold"
)

plt.xlabel("Batch")

plt.ylabel("Incidents")

plt.grid(alpha=0.3)

plt.tight_layout()

plt.savefig(
    "figures/blockchain_batches.png",
    dpi=300
)

plt.show()

print("Blockchain Timeline Generated")
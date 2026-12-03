import json
import matplotlib.pyplot as plt

with open("logs/merkle_roots.json") as f:
    roots=json.load(f)

x=[]
y=[]

for i,r in enumerate(roots):

    x.append(i+1)
    y.append(len(r["merkle_root"]))

plt.figure(figsize=(10,5))

plt.bar(
    x,
    y,
    edgecolor="black"
)

plt.xticks(x)

plt.xlabel("Batch Number")
plt.ylabel("Merkle Root Length")

plt.title(
    "Audit Batches Stored on Blockchain",
    fontsize=16,
    fontweight="bold"
)

plt.grid(alpha=.3)

plt.tight_layout()

plt.savefig(
    "figures/blockchain_storage.png",
    dpi=300
)

plt.show()
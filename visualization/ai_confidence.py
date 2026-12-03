import json
import matplotlib.pyplot as plt

with open("logs/incidents.json","r") as f:
    incidents=json.load(f)

confidence=[]

for i in incidents:
    confidence.append(i["fault_probability"])

plt.figure(figsize=(8,6))

plt.hist(
    confidence,
    bins=15,
    edgecolor="black"
)

plt.title(
    "AI Fault Confidence Distribution",
    fontsize=16,
    fontweight="bold"
)

plt.xlabel("Confidence (%)")
plt.ylabel("Number of Incidents")

plt.grid(alpha=0.3)

plt.tight_layout()

plt.savefig(
    "figures/ai_confidence_distribution.png",
    dpi=300
)

plt.show()

print("AI Confidence Figure Generated")
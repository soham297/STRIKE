import json
import matplotlib.pyplot as plt

with open("logs/incidents.json","r") as f:
    incidents=json.load(f)

machines={}

for i in incidents:

    m=i["machine_id"]

    if m not in machines:
        machines[m]=0

    machines[m]+=1

plt.figure(figsize=(8,6))

bars=plt.bar(
    machines.keys(),
    machines.values(),
    edgecolor="black"
)

plt.title(
    "Detected Faults per Machine",
    fontsize=16,
    fontweight="bold"
)

plt.xlabel("Machine ID")
plt.ylabel("Number of Incidents")

for b in bars:

    h=b.get_height()

    plt.text(
        b.get_x()+b.get_width()/2,
        h,
        str(int(h)),
        ha="center"
    )

plt.tight_layout()

plt.savefig(
    "figures/machine_faults.png",
    dpi=300
)

plt.show()

print("Machine Fault Figure Generated")
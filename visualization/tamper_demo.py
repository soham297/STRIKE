import matplotlib.pyplot as plt

labels=[
"Original\nIncident",
"SHA-256",
"Merkle Root",
"Blockchain",
"Verification"
]

good=[1,1,1,1,1]

bad=[1,0.8,0.45,0.45,0]

plt.figure(figsize=(12,4))

plt.plot(
    labels,
    good,
    marker="o",
    linewidth=3,
    label="Original Data"
)

plt.plot(
    labels,
    bad,
    marker="s",
    linewidth=3,
    label="Tampered Data"
)

plt.ylim(-0.1,1.2)

plt.title(
    "Forensic Tamper Detection in STRIKE",
    fontsize=16,
    fontweight="bold"
)

plt.grid(alpha=.3)

plt.legend()

plt.tight_layout()

plt.savefig(
    "figures/tamper_detection.png",
    dpi=300
)

plt.show()
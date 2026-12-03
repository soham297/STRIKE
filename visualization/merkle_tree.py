import matplotlib.pyplot as plt

plt.figure(figsize=(10,8))

nodes = {
    "Root": (5,9),

    "B1": (3,7),
    "B2": (7,7),

    "B3": (2,5),
    "B4": (4,5),
    "B5": (6,5),
    "B6": (8,5),

    "L1": (1,3),
    "L2": (2,3),
    "L3": (3,3),
    "L4": (4,3),
    "L5": (5,3),
    "L6": (6,3),
    "L7": (7,3),
    "L8": (8,3),
}

edges = [

("Root","B1"),
("Root","B2"),

("B1","B3"),
("B1","B4"),

("B2","B5"),
("B2","B6"),

("B3","L1"),
("B3","L2"),

("B4","L3"),
("B4","L4"),

("B5","L5"),
("B5","L6"),

("B6","L7"),
("B6","L8")

]

for s,e in edges:

    xs,ys = nodes[s]
    xe,ye = nodes[e]

    plt.plot([xs,xe],[ys,ye])

for name,(x,y) in nodes.items():

    plt.scatter(x,y,s=700)

    if name=="Root":
        label="Merkle Root"

    elif name.startswith("L"):
        label="SHA-256"

    else:
        label="Hash"

    plt.text(
        x,
        y,
        label,
        ha="center",
        va="center",
        fontsize=9,
        color="white",
        fontweight="bold"
    )

plt.axis("off")

plt.title(
    "Merkle Tree Used in STRIKE",
    fontsize=17,
    fontweight="bold"
)

plt.tight_layout()

plt.savefig(
    "figures/merkle_tree.png",
    dpi=400
)

plt.show()

print("Merkle Tree Generated")
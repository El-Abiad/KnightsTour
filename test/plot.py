import sys
from pathlib import Path
import matplotlib.pyplot as plt

from test_data import TESTS

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "test"))

from algorithms.backtracking import knightstour_backtrack
from algorithms.genetic import genetic_algorithm
from algorithms.memetic import memetic_algorithm

def average(histories):
    longest = max(len(h) for h in histories)
    padded = [h+[h[-1]] * (longest - len(h)) for h in histories]
    return [sum(col) / len(col) for col in zip(*padded)]

for test_conf in TESTS:
    n = test_conf["n"]
    print(f"Running test {test_conf['test']}: {test_conf['notes']}")
    ga_runs, ma_runs = [], []

    for _ in range(test_conf["trials"]):
        h = []
        genetic_algorithm(test_conf["pop_size"], n, 
                          test_conf["generations"], test_conf["mutation_rate"], history=h)
        ga_runs.append(h)
        h = []
        memetic_algorithm(n, test_conf["pop_size"], test_conf["generations"], 
                          test_conf["mutation_rate"], test_conf["local_search_iters"], test_conf["time_limit"], history=h)
        ma_runs.append(h)
        ga = average(ga_runs)
        ma = average(ma_runs)

        fig, axes = plt.subplots(1, 3, figsize=(15, 4), sharey=True)
        for ax, title in zip(axes, ["GA", "MA", "GA vs MA"]):
            ax.set_title(f"{title} - {test_conf['notes']}")
            ax.set_xlabel("Generation")
            ax.axhline(n*n, color="red", linestyle="--", label="full tour")
        axes[0].set_ylabel("Best path length (avg of trials)")
        axes[0].plot(ga, color="tab:blue", label="GA")
        axes[1].plot(ma, color="tab:orange", label="MA")
        axes[2].plot(ga, color="tab:blue", label="GA")
        axes[2].plot(ma, color="tab:orange", label="MA")

        for ax in axes:
            ax.legend()

        fig.tight_layout()
        out_dir = Path("test/plots")
        out_dir.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_dir / f"test{test_conf['test']}_plot.png")
plt.show()

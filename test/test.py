import csv
import json
import multiprocessing as mp
import statistics
import sys
import time
from pathlib import Path

from test_data import TESTS

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "test"))

from algorithms.backtracking import knightstour_backtrack
from algorithms.genetic import genetic_algorithm
from algorithms.memetic import memetic_algorithm

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

def eval_path(path, n):
    total = n * n
    if not path:
        return False, 0, 0.0
    coords = [tuple(sq) for sq in path]
    unique_valid = {
        sq for sq in coords
        if isinstance(sq, (list, tuple)) and len(sq) == 2 and 0 <= sq[0] < n and 0 <= sq[1] < n
    }
    solved = (len(coords) == total) and (len(unique_valid) == total)
    coverage = round(len(unique_valid) / total, 4)
    return solved, len(unique_valid), coverage


def _worker(conn, algo, cfg):
    try:
        sys.setrecursionlimit(10000)
        n = cfg["n"]
        start = tuple(cfg["start"])
        began = time.perf_counter()

        if algo == "backtracking":
            from algorithms.backtracking import knightstour_backtrack
            path = knightstour_backtrack(n, start)
        elif algo == "ga":
            from algorithms.genetic import genetic_algorithm
            path = genetic_algorithm(
                cfg["pop_size"],
                n,
                cfg["generations"],
                cfg["mutation_rate"],
            )
        elif algo == "memetic":
            from algorithms.memetic import memetic_algorithm
            path = memetic_algorithm(
                n,
                pop_size=cfg["pop_size"],
                generations=cfg["generations"],
                mutation_rate=cfg["mutation_rate"],
                local_search_iters=cfg["local_search_iters"],
                time_limit=cfg["time_limit"] * 0.8,
            )
        else:
            raise ValueError(f"Unknown algorithm: {algo}")

        elapsed = time.perf_counter() - began
        solved, unique_cnt, coverage = eval_path(path, n)
        conn.send({
            "ok": True,
            "timed_out": False,
            "solved": solved,
            "unique_cnt": unique_cnt,
            "coverage": coverage,
            "seconds": elapsed,
        })
    except Exception as exc:
        conn.send({
            "ok": False,
            "timed_out": False,
            "error": f"{type(exc).__name__}: {exc}",
        })


def run_once(algo, cfg):
    recv_end, send_end = mp.Pipe(duplex=False)
    proc = mp.Process(target=_worker, args=(send_end, algo, cfg), daemon=True)
    began = time.perf_counter()
    proc.start()
    send_end.close()

    timeout = cfg["time_limit"]
    timed_out = False
    msg = None

    while True:
        remaining = timeout - (time.perf_counter() - began)
        if remaining <= 0:
            timed_out = True
            break
        if recv_end.poll(min(0.1, remaining)):
            msg = recv_end.recv()
            break
        if not proc.is_alive():
            if recv_end.poll():
                msg = recv_end.recv()
            break

    if proc.is_alive():
        proc.terminate()
    proc.join(timeout=1.0)
    recv_end.close()

    wall_seconds = time.perf_counter() - began
    n = cfg["n"]

    if timed_out:
        return {
            "ok": False,
            "timed_out": True,
            "solved": False,
            "unique_cnt": 0,
            "coverage": 0.0,
            "seconds": round(timeout, 3),
            "error": f"Timeout ({timeout}s)",
        }

    if msg and msg.get("ok"):
        return {
            "ok": True,
            "timed_out": False,
            "solved": msg["solved"],
            "unique_cnt": msg["unique_cnt"],
            "coverage": msg["coverage"],
            "seconds": round(msg["seconds"], 3),
            "error": None,
        }

    err = msg.get("error") if msg else "Worker process exited unexpectedly"
    return {
        "ok": False,
        "timed_out": False,
        "solved": False,
        "unique_cnt": 0,
        "coverage": 0.0,
        "seconds": round(wall_seconds, 3),
        "unique_total": n * n,
        "error": err,
    }


def benchmark_test(cfg):
    n = cfg["n"]
    total_cells = n * n
    trials = max(1, int(cfg.get("trials", 1)))

    bt_res = run_once("backtracking", cfg)
    bt_solved_str = "Yes" if bt_res["solved"] else ("Timeout" if bt_res["timed_out"] else "No")
    bt_note = cfg["notes"]
    if bt_res["error"]:
        bt_note = f"{bt_note} | {bt_res['error']}"
    elif not bt_res["solved"]:
        bt_note = f"{bt_note} | Max reached: {bt_res['unique_cnt']}/{total_cells}"

    bt_row = {
        "test": cfg["test"],
        "solved": bt_solved_str,
        "time": bt_res["seconds"],
        "notes": bt_note,
        "quality": f"{bt_res['unique_cnt']}/{total_cells} ({bt_res['coverage']:.0%})",
    }

    meta_rows = {}
    for algo in ("ga", "memetic"):
        runs = [run_once(algo, cfg) for _ in range(trials)]
        best_fitness = max(r["coverage"] for r in runs)
        best_unique = max(r["unique_cnt"] for r in runs)
        success_cnt = sum(1 for r in runs if r["solved"])
        success_rate = f"{(success_cnt / trials) * 100:.1f}% ({success_cnt}/{trials})"
        avg_time = round(statistics.mean(r["seconds"] for r in runs), 3)

        errors = [r["error"] for r in runs if r["error"]]
        note = cfg["notes"]
        if errors:
            note = f"{note} | {errors[0]}"
        else:
            note = f"{note} | Best: {best_unique}/{total_cells} over {trials} runs"

        meta_rows[algo] = {
            "test": cfg["test"],
            "best_fitness": f"{best_fitness:.4f} ({best_unique}/{total_cells})",
            "success_rate": success_rate,
            "time": avg_time,
            "notes": note,
            "quality": f"Fit {best_fitness:.2f}, Succ {success_rate}",
        }

    return {
        "config": cfg,
        "backtracking": bt_row,
        "ga": meta_rows["ga"],
        "memetic": meta_rows["memetic"],
    }


def print_tables(results):
    print("\n5.3.1 Backtracking Results")
    print("Test #\tSolved?\tExecution Time (s)\tNotes")
    for item in results:
        r = item["backtracking"]
        print(f"{r['test']}\t{r['solved']}\t{r['time']}\t{r['notes']}")

    print("\n5.3.2 GA Results")
    print("Test #\tBest Fitness\tSuccess Rate\tExecution Time (s)\tNotes")
    for item in results:
        r = item["ga"]
        print(f"{r['test']}\t{r['best_fitness']}\t{r['success_rate']}\t{r['time']}\t{r['notes']}")

    print("\n5.3.3 MA Results")
    print("Test #\tBest Fitness\tSuccess Rate\tExecution Time (s)\tNotes")
    for item in results:
        r = item["memetic"]
        print(f"{r['test']}\t{r['best_fitness']}\t{r['success_rate']}\t{r['time']}\t{r['notes']}")

    print("\n5.4 Comparison Between Algorithms")
    print("Test #\tBacktracking (Time / Quality)\tGA (Time / Quality)\tMA (Time / Quality)")
    for item in results:
        t_num = item["config"]["test"]
        bt = item["backtracking"]
        ga = item["ga"]
        ma = item["memetic"]
        bt_cell = f"{bt['time']}s / {bt['quality']}"
        ga_cell = f"{ga['time']}s / {ga['quality']}"
        ma_cell = f"{ma['time']}s / {ma['quality']}"
        print(f"{t_num}\t{bt_cell}\t{ga_cell}\t{ma_cell}")


def save_outputs(results, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "benchmark_results.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8"
    )

    with (out_dir / "summary_5_4.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "Test #",
            "n",
            "Start",
            "BT Time (s)",
            "BT Solved",
            "BT Quality",
            "GA Time (s)",
            "GA Best Fitness",
            "GA Success Rate",
            "MA Time (s)",
            "MA Best Fitness",
            "MA Success Rate",
        ])
        for item in results:
            cfg = item["config"]
            bt = item["backtracking"]
            ga = item["ga"]
            ma = item["memetic"]
            writer.writerow([
                cfg["test"],
                cfg["n"],
                f"{cfg['start']}",
                bt["time"],
                bt["solved"],
                bt["quality"],
                ga["time"],
                ga["best_fitness"],
                ga["success_rate"],
                ma["time"],
                ma["best_fitness"],
                ma["success_rate"],
            ])


def main():
    mp.freeze_support()
    results = []
    for cfg in TESTS:
        print(f"Running Test #{cfg['test']} (n={cfg['n']}, start={cfg['start']})...")
        results.append(benchmark_test(cfg))

    print_tables(results)
    out_dir = ROOT / "benchmark_output"
    save_outputs(results, out_dir)
    print(f"\nSaved raw results to {out_dir / 'benchmark_results.json'} and {out_dir / 'summary_5_4.csv'}")


if __name__ == "__main__":
    main()

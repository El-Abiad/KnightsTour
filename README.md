# Knight's Tour Solver

An interactive, dependency-free Python application for finding a knight's tour on an `n × n` chessboard. A knight's tour is a sequence of legal knight moves that visits every square exactly once.

The project provides three complementary search strategies:

- **Heuristic backtracking**: an exact depth-first search guided by Warnsdorff's rule.
- **Genetic algorithm (GA)**: a stochastic population-based search that evolves partial tours.
- **Memetic algorithm (MA)**: a genetic-style search enhanced with local improvement and heuristic construction.

The browser UI displays the resulting path one move at a time and reports whether a complete tour was found or only a partial path was produced.

## Features

- Board sizes from `1` to `30` in the web interface.
- Configurable starting square for backtracking and the memetic algorithm.
- Configurable population size, generations, mutation rate, and local-search iterations for evolutionary solvers.
- A per-job timeout and a Stop button.
- Each solver runs in its own process, so an expensive search can be terminated without taking down the web server.
- No third-party Python packages are required.

## Project structure

```text
KnightsTour/
├── algorithms/
│   ├── imports.py       # Knight moves and shared board helpers
│   ├── backtracking.py  # DFS backtracking + Warnsdorff ordering
│   ├── genetic.py       # Genetic algorithm
│   └── memetic.py       # Genetic search + local improvement
├── ui/
│   ├── server.py        # Standard-library HTTP API and job manager
│   └── static/index.html# Browser UI and canvas animation
└── README.md
```

## Running the application

From the project directory:

```bash
cd KnightsTour
python3 ui/server.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) if the browser does not open automatically. Stop the server with `Ctrl+C`.

The genetic algorithm always starts at `(0, 0)`, while the other two solvers allow the starting square to be selected on the board. Coordinates are zero-based: `(row, column)`.

## Shared representation

A tour is represented as a list of coordinate pairs, for example:

```python
[(0, 0), (2, 1), (4, 2), ...]
```

`algorithms/imports.py` defines the eight possible knight offsets, bounds checking, neighbor validation, and the common `get_valid_neighbors` function. A valid path never repeats a square, remains inside the board, and makes a legal knight move between consecutive coordinates.

## Algorithms

### 1. Heuristic backtracking

`backtracking.py` performs depth-first search:

1. Start with the selected square.
2. Generate every unvisited legal neighbor.
3. Order those candidates by the number of onward moves available from each candidate.
4. Recursively explore them in ascending order.
5. Undo the last move when a branch cannot be completed.

The stopping condition is a path of `n²` squares. Because failed choices are undone and all relevant candidates are eventually explored, this remains an exact solver: if it finishes, it can prove that no tour exists from the selected start under the implemented search model.

#### Complexity

The worst-case running time is exponential because the solver may explore a large portion of the search tree. Each square has at most eight knight neighbors, so neighbor evaluation and candidate ordering are constant-bounded per recursion level; the path, visited set, and recursion stack use `O(n²)` space. In practice, the heuristic greatly reduces the part of the tree that must be searched on ordinary boards.

### 2. Genetic algorithm

`genetic.py` treats each candidate as a variable-length legal path rather than as a fixed permutation of all board squares. Its fitness is simply the path length:

1. Generate random legal paths from `(0, 0)`.
2. Select two relatively strong candidates from a random sample.
3. Build an offspring by attempting to reuse moves from both parents and randomly extending it when necessary.
4. Mutate occasionally by cutting a path and randomly regrowing its suffix.
5. Keep the better candidates and repeat for the requested number of generations.

The algorithm returns immediately when a path reaches `n²`; otherwise it returns the longest path in the final population.

#### Complexity and behavior

If `P` is the population size and `G` is the number of generations, the intended work is approximately proportional to `P + G·P` path operations, although actual cost varies with path lengths and regrowth. Memory is approximately `O(P·n²)` in the worst case.

This is a heuristic solver: failure to find a full tour does not mean that no tour exists. Results can also vary between runs because the implementation uses Python's global random generator and does not expose a seed through the UI.

### 3. Memetic algorithm

`memetic.py` combines evolutionary search with local search:

- It builds an initial population of random paths.
- Tournament selection chooses parents.
- Crossover regrows one parent while preferring edges derived from the other parent.
- Mutation regrows a child from a random cut point.
- Local improvement repeatedly regrows incomplete paths and keeps improvements.
- Elitism preserves the best two candidates in each generation.

Its `_choose_next` function also uses an onward-degree heuristic: among legal moves, it generally prefers the square with the fewest available next moves, while retaining controlled randomness for exploration. The solver supports a seed and a time limit, which makes it more reproducible and controllable than the older GA implementation.

## Comparison of the algorithms

| Algorithm | Main advantage | Main disadvantage | Result guarantee |
|---|---|---|---|
| Backtracking + Warnsdorff ordering | Exact and usually very effective on normal boards; low memory use | Worst-case exponential; can become slow on difficult starts or sizes | Complete if the search finishes; a full path is valid |
| Genetic algorithm | Simple population-based exploration; can return a useful partial path | Random, parameter-sensitive, and not reproducible through the UI; crossover/mutation may lose useful structure | No guarantee of finding a tour |
| Memetic algorithm | Combines global diversity with focused local improvement; supports seed and time limit | More parameters and overhead; still heuristic and can converge to a dead end | No guarantee of finding a tour |

### When each approach is appropriate

- Use **backtracking** when correctness and a full-tour answer matter, especially for small or moderate boards.
- Use the **genetic algorithm** when experimenting with evolutionary techniques or when a partial solution is acceptable.
- Use the **memetic algorithm** when a heuristic solution is desired but local refinement and stronger search control are valuable.

## Why Warnsdorff's algorithm is used in the backtracking solver

Warnsdorff's rule says: **from the current square, visit next the unvisited square with the fewest onward legal moves**. The intuition is to handle constrained squares early. A square with few exits is easy to strand; postponing it can leave it unreachable after the surrounding squares have been consumed.

In this project, the rule is implemented by `order_children`:

```python
onward_count = len(get_valid_neighbors(child, next_visited, n))
scored.append((onward_count, child))
scored.sort(key=lambda item: item[0])
```

The important design choice is that Warnsdorff's rule only determines the **order** in which children are tried. The recursive backtracking still tries the remaining children if the preferred branch fails. This gives the project both benefits:

- Warnsdorff's heuristic usually finds a promising route quickly and avoids exploring many obviously dangerous branches.
- Backtracking preserves completeness because it can recover from a locally poor heuristic choice.

A purely greedy Warnsdorff implementation would be faster and use less memory, but it could get stuck and incorrectly report failure even when a tour exists. Using it as a backtracking heuristic is therefore a good engineering compromise for this project: strong practical performance without sacrificing the exact-search behavior of backtracking.

## Important limitations

- A tour is not possible for every board size and starting condition. In particular, very small boards have known impossibility cases.
- Backtracking can still take a long time because Warnsdorff's rule is a heuristic, not a polynomial-time guarantee.
- The GA and MA return the best path they found when they run out of generations or time; that path may be incomplete.
- The GA is fixed to `(0, 0)` by the server/UI, whereas backtracking and MA accept a chosen start.
- The HTTP server is intended for local use. It binds to `127.0.0.1` and has no authentication or multi-user job isolation.
- There is currently no automated test suite or benchmark harness in the repository.

## API behavior

The server exposes a small local API used by the browser:

- `POST /api/start` validates parameters and starts a solver job.
- `GET /api/result?id=<job-id>` returns `running`, `done`, `timeout`, `error`, or `gone`.
- `POST /api/stop` terminates a running job.

On completion, `success` is true exactly when the returned path contains `n²` squares. For the evolutionary solvers, a shorter returned path is a best-effort partial result, not proof that a complete tour is impossible.

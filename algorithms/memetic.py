import random
import time

from algorithms.genetic import (
    crossover,
    fitness,
    get_best,
    initialize_population,
    mutation,
    remove_bad,
    selection,
)
from algorithms.imports import get_valid_neighbors


def local_search(path: list, n: int, iterations: int = 10):
    best = list(path)
    for _ in range(max(0, iterations)):
        cut = random.randrange(1, len(best)) if len(best) > 1 else 1
        candidate = best[:cut]
        visited = set(candidate)
        pos = candidate[-1]

        while True:
            neighbors = get_valid_neighbors(pos, visited, n)
            if not neighbors:
                break
            neighbors.sort(key=lambda sq: len(get_valid_neighbors(sq, visited | {sq}, n)))
            pos = random.choice(neighbors[:min(3, len(neighbors))])
            candidate.append(pos)
            visited.add(pos)

        if fitness(candidate) > fitness(best):
            best = candidate
    return best


def memetic_algorithm(
    n: int,
    pop_size: int = 30,
    generations: int = 100,
    mutation_rate: float = 0.2,
    local_search_iters: int = 10,
    time_limit: float | None = None,
    history: list | None = None,
):
    if n < 1:
        return []

    deadline = time.monotonic() + time_limit if time_limit is not None else None
    population = initialize_population(pop_size, n)

    for _ in range(generations):
        best = get_best(population)
        if history is not None:
            history.append(fitness(best))
        if fitness(best) == n * n:
            return best
        if deadline is not None and time.monotonic() >= deadline:
            break

        parents = selection(population)
        offspring = crossover(parents[0], parents[1], n)
        offspring = mutation(offspring, mutation_rate, n)
        offspring = local_search(offspring, n, local_search_iters)
        population.append(offspring)
        population = remove_bad(population)

    return get_best(population)

"""Walk connected areas of one paint mixture before loading another."""
from collections import defaultdict


def palette_walk(mixes, columns, key):
    by_mix = defaultdict(set)
    for cell, mix in enumerate(mixes):
        by_mix[mix].add(cell)

    previous = 0
    for mix in sorted(by_mix, key=key):
        remaining = by_mix[mix]
        frontier = set()
        while remaining:
            def distance(cell):
                return (abs(cell // columns - previous // columns) +
                        abs(cell % columns - previous % columns), cell)

            cell = min(frontier or remaining, key=distance)
            frontier.discard(cell)
            remaining.remove(cell)
            yield cell
            previous = cell

            column = cell % columns
            neighbors = [cell - columns, cell + columns]
            if column > 0:
                neighbors.append(cell - 1)
            if column < columns - 1:
                neighbors.append(cell + 1)
            frontier.update(neighbor for neighbor in neighbors if neighbor in remaining)


def value(color):
    return sum(channel * weight for channel, weight in zip(color, (.2126, .7152, .0722)))

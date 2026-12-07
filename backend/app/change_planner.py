"""Deterministic shortest reverse-dependency paths; no runtime guarantees."""
from collections import defaultdict, deque


def impact_paths(target: str, edges, depth: int) -> list[dict]:
    if not 1 <= depth <= 4:
        raise ValueError('depth must be 1–4')
    incoming = defaultdict(set)
    for source, dependency in edges:
        incoming[dependency].add(source)
    visited = {target}
    queue = deque([(target, [target])])
    result = []
    while queue:
        node, path = queue.popleft()
        if len(path) - 1 >= depth:
            continue
        for source in sorted(incoming[node]):
            if source in visited:
                continue
            visited.add(source)
            next_path = path + [source]
            result.append({'affected_path': source, 'depth': len(next_path)-1, 'path': next_path})
            queue.append((source, next_path))
    return result

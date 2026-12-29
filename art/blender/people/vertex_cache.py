"""Reorder triangles in place. Never remap a vertex or a sparse morph target."""

from collections import Counter


def misses(triangles, size=32):
    """Vertex invocations per distinct index in a simulated FIFO cache."""
    last = {}
    count = 0
    for face in triangles:
        for v in face:
            if count - last.get(v, -size) >= size:
                last[v] = count
                count += 1
    return count / len(last)


def order(faces, size=16):
    """Walk adjacent faces, favouring recent vertices and finishing small fans."""
    links = [set() for _ in range(1 + max(map(max, faces)))]
    for i, triangle in enumerate(faces):
        for v in triangle:
            links[v].add(i)
    # Valence falls only when the vertex is touched. A vertex which
    # leaves the cache retains just the bonus for closing a nearly full fan.
    bonus = [0] + [2 / i**0.5 for i in range(1, max(map(len, links)) + 1)]
    recent = [0.75] * 3 + [(1 - i / (size - 3)) ** 1.5 for i in range(size - 3)]
    score = [bonus[len(group)] for group in links]
    pending = set(range(len(faces)))
    output, cache = [], []
    next_start = 0
    while pending:
        choices = set()
        for v in cache:
            choices.update(links[v])
        if choices:
            best = -1
            for i in choices:
                a, b, c = faces[i]
                value = score[a] + score[b] + score[c]
                if value > best:
                    best, current = value, i
        else:
            while next_start not in pending:
                next_start += 1
            current = next_start
        pending.remove(current)
        face = faces[current]
        output.append(face)
        for v in set(face):
            links[v].remove(current)
            if v in cache:
                cache.remove(v)
            cache.insert(0, v)
        for j, v in enumerate(cache):
            score[v] = bonus[len(links[v])] + (recent[j] if j < size else 0)
        del cache[size:]
    return output


def optimise(doc, payload):
    """Only index accessors change. Preserve winding and all attribute streams."""
    data = bytearray(payload)
    seen = set()
    stats = []
    for mesh in doc["meshes"]:
        for part in mesh["primitives"]:
            index = part["indices"]
            if index in seen:
                continue
            seen.add(index)
            desc = doc["accessors"][index]
            view = doc["bufferViews"][desc["bufferView"]]
            assert part.get("mode", 4) == 4 and "byteStride" not in view
            start = 8 + view.get("byteOffset", 0) + desc.get("byteOffset", 0)
            fmt = {5121: "B", 5123: "H", 5125: "I"}[desc["componentType"]]
            width = {5121: 1, 5123: 2, 5125: 4}[desc["componentType"]]
            values = memoryview(data)[start : start + desc["count"] * width].cast(fmt)
            it = iter(values)
            faces = list(zip(it, it, it, strict=True))
            before = misses(faces)
            if before <= 1.05:
                continue
            best = min((faces, order(faces), order(faces, 24)), key=misses)
            assert Counter(best) == Counter(faces)
            for i, (a, b, c) in enumerate(best):
                values[3 * i], values[3 * i + 1], values[3 * i + 2] = a, b, c
            stats.append(
                (mesh["name"], len(faces), round(before, 3), round(misses(best), 3))
            )
    return data, stats

"""Merkle root of seal hashes."""
import hashlib

def merkle_root(hashes: list) -> str:
    if not hashes:
        return hashlib.sha256(b"").hexdigest()
    level = list(hashes)
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        next_level = []
        for i in range(0, len(level), 2):
            combined = level[i] + level[i + 1]
            next_level.append(hashlib.sha256(combined.encode("utf-8")).hexdigest())
        level = next_level
    return level[0]

def short_root(root: str) -> str:
    """Display as 9f3a…c21 (first 4, last 3)."""
    if len(root) <= 10:
        return root
    return f"{root[:4]}…{root[-3:]}"

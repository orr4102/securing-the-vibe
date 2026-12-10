"""Helpers shared by the dataset generators. Everything here is deterministic given the caller's random.Random."""
import hashlib
import math
from pathlib import Path

FIRST = ["Alex", "Amara", "Ben", "Carmen", "Chloe", "Dana", "Diego", "Elena", "Eli", "Fatima", "Grace", "Hank",
         "Imani", "Jack", "Jamal", "Kai", "Keiko", "Liam", "Lucia", "Maya", "Mateo", "Nadia", "Noah", "Olga",
         "Omar", "Priya", "Quinn", "Rosa", "Sam", "Sofia", "Tariq", "Uma", "Victor", "Wendy", "Xavier", "Yara",
         "Zane", "Anika", "Brian", "Cora", "Dmitri", "Esme", "Farid", "Gwen", "Hiro", "Ivy", "Jonah", "Kira",
         "Leo", "Mina", "Nate", "Opal", "Paul", "Rhea", "Seth", "Tess", "Ugo", "Vera", "Will", "Zoe"]
LAST = ["Abbott", "Alvarez", "Baker", "Bianchi", "Brooks", "Chen", "Cohen", "Cruz", "Dang", "Davis", "Dube",
        "Ellis", "Fischer", "Foster", "Garcia", "Gupta", "Hall", "Haddad", "Ito", "Jensen", "Johnson", "Kaplan",
        "Khan", "Kim", "Kowalski", "Lee", "Lopez", "Mbeki", "Meyer", "Moore", "Murphy", "Nakamura", "Nguyen",
        "Novak", "Okafor", "Olsen", "Ortiz", "Patel", "Perez", "Quinn", "Reyes", "Rossi", "Sato", "Schmidt",
        "Silva", "Singh", "Smith", "Tanaka", "Thomas", "Torres", "Tran", "Underwood", "Vargas", "Walker",
        "Watson", "Weber", "Wong", "Yamada", "Young", "Zhang"]


def poisson(rng, lam):
    """Knuth for small lam, normal approximation for large (exp(-lam) would underflow)."""
    if lam <= 0:
        return 0
    if lam > 40:
        return max(0, round(rng.gauss(lam, math.sqrt(lam))))
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def person_name(rng):
    return f"{rng.choice(FIRST)} {rng.choice(LAST)}"


def manifest(paths):
    """Print sha256 of each output so a regeneration can be checked byte-for-byte."""
    for p in paths:
        print(f"  {hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16]}  {p}")

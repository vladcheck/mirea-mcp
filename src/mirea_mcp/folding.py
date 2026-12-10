"""Shared name normalization for matching (#39).

One place where queries and names are compared: casefold plus
canonicalization of the Cyrillic «е» → «э» (discipline abbreviations in
СДО use «э» — ПЭПиС — while agents search with «е»). Applied to both
sides, query and name alike.
"""

_YE_E = str.maketrans("еэё", "ээе")


def fold(s: str) -> str:
    """casefold + canonicalize «е»→«э» and «ё»→«е»; length is preserved."""
    return s.casefold().translate(_YE_E)

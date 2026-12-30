"""Pure catalog filtering and selection for the included-world browser."""
import unicodedata


def search_key(value):
    return "".join(ch for ch in unicodedata.normalize("NFKD", value.casefold())
                   if not unicodedata.combining(ch))


def filter_worlds(rows, query, alphabetical=False):
    """Match all search words, independent of accents, case and word order."""
    words = search_key(query).split()
    result = [row for row in rows
              if all(word in search_key(row["name"]) for word in words)]
    if alphabetical:
        result.sort(key=lambda row: (search_key(row["name"]), row["file"]))
    return result


def selection_index(rows, filename):
    """Retain the same collection whenever it survives a filter/sort change."""
    if not rows:
        return None
    return next((i for i, row in enumerate(rows) if row["file"] == filename), 0)

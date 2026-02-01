from types import SimpleNamespace


def experience(*, dimensions=None):
    return SimpleNamespace(
        dimensions=dimensions or []
    )


def dimension(key):
    return SimpleNamespace(
        key=key
    )


def sensor_support_map(entries=None):
    """
    entries: iterable of (dimension_key, role)
    """
    return entries or []

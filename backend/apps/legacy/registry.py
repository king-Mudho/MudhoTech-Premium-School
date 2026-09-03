"""
The loaders, and the order they have to run in.

Order is not a preference here. `student_fees_deposite` points at
`student_fees_master`, which points at `student_session`, which points at
`students` and `classes` — and legacy enforces none of it, because there is not
one foreign key constraint in 177 tables. If the migration gets the order wrong
the references silently resolve to nothing and a school's fee history arrives
detached from its learners.

So dependencies are declared and the order is computed, rather than being a
hand-maintained list somebody edits and gets wrong.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable


class DependencyError(Exception):
    pass


@dataclass(frozen=True)
class Loader:
    name: str
    run: Callable
    depends_on: tuple[str, ...] = ()
    legacy_tables: tuple[str, ...] = ()
    description: str = ""


_REGISTRY: dict[str, Loader] = {}


def register(
    name: str,
    *,
    depends_on: tuple[str, ...] = (),
    legacy_tables: tuple[str, ...] = (),
    description: str = "",
):
    def decorator(fn):
        if name in _REGISTRY:
            raise DependencyError(f"Loader {name!r} is registered twice.")
        _REGISTRY[name] = Loader(
            name=name,
            run=fn,
            depends_on=depends_on,
            legacy_tables=legacy_tables,
            description=description or (fn.__doc__ or "").strip().splitlines()[0],
        )
        return fn

    return decorator


def all_loaders() -> dict[str, Loader]:
    from . import loaders  # noqa: F401  (registers them by import)

    return dict(_REGISTRY)


def resolve_order(names: list[str] | None = None) -> list[Loader]:
    """
    The loaders to run, in dependency order.

    Asking for one loader pulls in what it needs. `--only billing` runs
    reference, people, enrolment and billing, because billing without them
    would produce invoices attached to nothing.
    """
    registry = all_loaders()

    if names:
        unknown = sorted(set(names) - set(registry))
        if unknown:
            raise DependencyError(
                f"Unknown loader(s): {', '.join(unknown)}. "
                f"Available: {', '.join(sorted(registry))}"
            )
        wanted: set[str] = set()
        stack = list(names)
        while stack:
            current = stack.pop()
            if current in wanted:
                continue
            if current not in registry:
                raise DependencyError(
                    f"Loader {current!r} is required but not registered."
                )
            wanted.add(current)
            stack.extend(registry[current].depends_on)
        selected = {n: registry[n] for n in wanted}
    else:
        selected = registry

    ordered: list[Loader] = []
    done: set[str] = set()
    visiting: set[str] = set()

    def visit(name: str, trail: tuple[str, ...]):
        if name in done:
            return
        if name in visiting:
            cycle = " -> ".join(trail + (name,))
            raise DependencyError(f"Loaders depend on each other: {cycle}")
        visiting.add(name)
        for dependency in selected[name].depends_on:
            visit(dependency, trail + (name,))
        visiting.discard(name)
        done.add(name)
        ordered.append(selected[name])

    for name in sorted(selected):
        visit(name, ())
    return ordered

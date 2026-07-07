"""Registry of selectable databases.

This is the single source of truth for the frontend dropdown. Today it lists one
SQLite database; adding a Postgres/MySQL entry here (with its own
:class:`SqlEngine` adapter) is all it takes to extend the system — the rest of
the pipeline is engine-agnostic.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.config import Settings
from app.errors import DatabaseNotFoundError


@dataclass(frozen=True)
class DatabaseSpec:
    """Connection + display metadata for one selectable database."""

    name: str
    description: str
    engine: str  # "sqlite"
    path: Path


class DatabaseRegistry:
    """Resolves database names to their connection specs."""

    def __init__(self, specs: list[DatabaseSpec]) -> None:
        self._specs = {spec.name: spec for spec in specs}

    @classmethod
    def from_settings(cls, settings: Settings) -> DatabaseRegistry:
        return cls(
            [
                DatabaseSpec(
                    name="ecommerce",
                    description=(
                        "Full online-store dataset (~30 tables): catalog (categories, "
                        "brands, suppliers, products, variants, inventory), customers "
                        "and addresses, orders, payments, shipments, returns, reviews, "
                        "wishlists, carts, coupons, support tickets and loyalty."
                    ),
                    engine="sqlite",
                    path=settings.sqlite_path,
                )
            ]
        )

    def names(self) -> list[str]:
        return sorted(self._specs)

    def all(self) -> list[DatabaseSpec]:
        return [self._specs[name] for name in self.names()]

    def get(self, name: str) -> DatabaseSpec:
        try:
            return self._specs[name]
        except KeyError as exc:
            raise DatabaseNotFoundError(
                f"Unknown database: {name!r}",
                details={"available": self.names()},
            ) from exc

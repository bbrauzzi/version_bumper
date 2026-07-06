"""SemVer validation and bumping helpers."""

from __future__ import annotations

from typing import Literal

import semver

BumpPart = Literal["major", "minor", "patch"]


class VersionError(ValueError):
    """Raised when a version string is not valid SemVer."""


def validate(version: str) -> str:
    """Return ``version`` unchanged if it is valid SemVer, else raise."""
    try:
        semver.Version.parse(version)
    except ValueError as exc:
        raise VersionError(f"'{version}' is not a valid SemVer version") from exc
    return version


def bump(current: str | None, part: BumpPart) -> str:
    """Return ``current`` with the given ``part`` incremented."""
    if not current:
        raise VersionError("cannot bump a chart with no current version")
    try:
        parsed = semver.Version.parse(current)
    except ValueError as exc:
        raise VersionError(
            f"current version '{current}' is not valid SemVer; "
            "set an explicit version instead"
        ) from exc

    if part == "major":
        return str(parsed.bump_major())
    if part == "minor":
        return str(parsed.bump_minor())
    if part == "patch":
        return str(parsed.bump_patch())
    raise VersionError(f"unknown bump part: {part}")  # pragma: no cover

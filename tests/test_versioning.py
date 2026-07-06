import pytest

from version_bumper import versioning
from version_bumper.versioning import VersionError


@pytest.mark.parametrize(
    "current,part,expected",
    [
        ("1.2.3", "major", "2.0.0"),
        ("1.2.3", "minor", "1.3.0"),
        ("1.2.3", "patch", "1.2.4"),
    ],
)
def test_bump(current, part, expected):
    assert versioning.bump(current, part) == expected


def test_validate_ok():
    assert versioning.validate("0.1.0") == "0.1.0"


def test_validate_rejects_garbage():
    with pytest.raises(VersionError):
        versioning.validate("not-a-version")


def test_bump_rejects_non_semver():
    with pytest.raises(VersionError):
        versioning.bump(">=1.2.0", "patch")


def test_bump_requires_current():
    with pytest.raises(VersionError):
        versioning.bump(None, "patch")

import shutil
from pathlib import Path

import pytest

# Enable NiceGUI's in-process ``user`` fixture for the GUI page test, but only
# when NiceGUI is installed (the core test suite must still run without it).
try:
    import nicegui  # noqa: F401

    pytest_plugins = ("nicegui.testing.user_plugin",)
except ImportError:  # pragma: no cover - depends on whether [gui] is installed
    pass

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE = FIXTURES / "sample-project"


@pytest.fixture
def sample_project(tmp_path: Path) -> Path:
    """A throwaway copy of the sample project so tests can edit it freely."""
    dest = tmp_path / "sample-project"
    shutil.copytree(FIXTURE, dest)
    return dest


@pytest.fixture
def propagation_project(tmp_path: Path) -> Path:
    """Writable copy of the lib -> app -> umbrella dependency-chain fixture."""
    dest = tmp_path / "propagation"
    shutil.copytree(FIXTURES / "propagation", dest)
    return dest

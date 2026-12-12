import os
import sys
from datetime import datetime, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from storeops.pipeline import Copilot  # noqa: E402
from storeops.storage import Repository  # noqa: E402

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def copilot():
    return Copilot(Repository(), runbook_dir=os.path.join(ROOT, "data", "runbooks"))


@pytest.fixture
def now():
    return NOW

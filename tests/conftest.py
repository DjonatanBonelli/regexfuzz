import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from regexfuzz.harness import Harness  # noqa: E402


@pytest.fixture(scope="session")
def h():
    with Harness() as har:
        yield har

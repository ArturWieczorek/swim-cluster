"""The first test. It does almost nothing on purpose.

Its only job is to prove the test harness works: pytest can import our package
and run a test. Every chapter from here starts from a green suite.
"""

import swimcluster


def test_package_imports_and_has_a_version() -> None:
    assert swimcluster.__version__ == "0.2.0"

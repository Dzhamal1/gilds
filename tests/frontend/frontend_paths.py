"""Common Python UI test paths, independent of the working directory."""

import sys
from pathlib import Path

# Direct invocation and tests/run.py both enter the canonical runtime layout.
source = Path(__file__).resolve().parents[2] / "source"
if str(source) not in sys.path:
    sys.path.insert(0, str(source))

from layout import PROJECT_ROOT, FRONTEND_ROOT, web_file, configure_imports

configure_imports(include_tests=True)
TEST_FRONTEND = PROJECT_ROOT / "tests" / "frontend"

"""Job Search Kit dashboard: a local web page over the kit's records, tracker and run logs."""

from __future__ import annotations

import sys
from pathlib import Path

# jobkit lives in tools/ next to the framework's own scripts, which import it the same way.
_TOOLS = str(Path(__file__).resolve().parent.parent / "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

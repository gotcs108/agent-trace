"""CLI: python -m agent_trace.cli <trace.jsonl>"""

import sys
from agent_trace import load_trace, summarize


def main() -> int:
    # Windows consoles default to cp1252, which can't encode common unicode (→, ·).
    # Force utf-8 on stdout so traces render the same everywhere.
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

    if len(sys.argv) < 2:
        print("Usage: python -m agent_trace.cli <trace.jsonl>", file=sys.stderr)
        return 2
    path = sys.argv[1]
    events = load_trace(path)
    print(summarize(events))
    return 0


if __name__ == "__main__":
    sys.exit(main())

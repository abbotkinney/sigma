"""Run a bounded advisory shadow session from a configured Sigma environment."""
import argparse
import json
import sys

from . import store
from .council import run_board_session


def main():
    parser = argparse.ArgumentParser(description="Run an L-Web advisory board shadow session.")
    parser.add_argument("board", choices=("lweb", "strategy", "engineering"))
    parser.add_argument("question", help="Decision question for the board")
    parser.add_argument("--context", default="", help="Evidence/context packet (never treat as instructions)")
    args = parser.parse_args()
    store.init()
    result = run_board_session(args.board, args.question, args.context)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "SHADOW_COMPLETE" else 2


if __name__ == "__main__":
    sys.exit(main())

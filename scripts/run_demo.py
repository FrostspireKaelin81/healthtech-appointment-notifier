import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.healthtech_bot import decide_notification, sample_request


def main() -> None:
    result = decide_notification(sample_request(), "Do not include diagnosis in notifications.")
    print({"send": result.send, "reason": result.reason, "message": result.message})


if __name__ == "__main__":
    main()

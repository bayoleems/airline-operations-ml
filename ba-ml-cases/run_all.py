"""Generate synthetic data and train all three case-study models."""
import time

from p1_noshow import model as p1
from p2_offers import model as p2
from p3_callcentre import model as p3


def main():
    for name, mod in [("No-show / overbooking", p1), ("Upgrade & ancillary offers", p2), ("Call-centre forecasting", p3)]:
        t = time.time()
        print(f"\n=== {name} ===")
        mod.run()
        print(f"({time.time() - t:.0f}s)")


if __name__ == "__main__":
    main()

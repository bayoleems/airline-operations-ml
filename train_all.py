"""Generate the synthetic data and train all three models (about 2 minutes).

Run from the repository root:  python train_all.py
"""
import time

from call_centre import model as call_centre
from offers import model as offers
from overbooking import model as overbooking

PROJECTS = [
    ("Overbooking Optimiser", overbooking),
    ("Offer Recommender", offers),
    ("Call Centre Staffing Forecast", call_centre),
]


def main():
    for name, module in PROJECTS:
        start = time.time()
        print(f"\n=== {name} ===")
        module.run()
        print(f"({time.time() - start:.0f}s)")


if __name__ == "__main__":
    main()

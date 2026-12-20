"""Report why supervised model training is currently withheld."""

from __future__ import annotations

import argparse
import json


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Check training readiness. The current synthetic labels reproduce "
            "a deterministic geometry baseline and are not accepted as useful "
            "preference labels."
        )
    )
    parser.add_argument("--samples", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=2024)
    parser.add_argument("--epochs", type=int, default=1500)
    parser.add_argument("--learning-rate", type=float, default=0.05)
    args = parser.parse_args()

    print(
        json.dumps(
            {
                "training_status": "skipped_no_reviewed_labels",
                "model_updated": False,
                "requested_synthetic_samples": args.samples,
                "reason": (
                    "The available labels are generated from the same "
                    "deterministic normal-versus-rotated plot-count rule used "
                    "as the legacy baseline. They are not planner-reviewed "
                    "layout preferences and are unsuitable for supervised "
                    "training."
                ),
                "next_step": (
                    "Collect independently reviewed candidate rankings with "
                    "parcel context, user requirements, and verified applicable "
                    "constraints before fitting a learned model."
                ),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

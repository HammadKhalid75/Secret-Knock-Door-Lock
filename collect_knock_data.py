#!/usr/bin/env python3

import argparse
import time
from pathlib import Path

from knock_audio import capture, strongest_mono, write_wav


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("label", choices=["secret", "other"])
    parser.add_argument("count", type=int)

    parser.add_argument(
        "--timed",
        action="store_true",
        help="Start immediately instead of waiting for a loud sound",
    )

    parser.add_argument(
        "--threshold",
        type=float,
        default=0.02,
    )

    args = parser.parse_args()

    if args.count < 1:
        raise SystemExit("Count must be at least 1")

    directory = Path.home() / "knock-data" / args.label
    directory.mkdir(parents=True, exist_ok=True)

    print(f"Saving recordings to: {directory}")

    for index in range(args.count):
        print()
        print(f"Recording {index + 1} of {args.count}")

        if args.timed:
            input(
                "Press Enter, remain quiet, and record background sound..."
            )
        else:
            input(
                "Press Enter, then perform the sound when it says waiting..."
            )

        if not args.timed:
            print("Waiting for the first sound...")

        microphones = capture(
            trigger=not args.timed,
            threshold=args.threshold,
        )

        samples = strongest_mono(microphones)

        filename = f"{args.label}_{time.time_ns()}.wav"
        path = directory / filename

        write_wav(path, samples)
        print(f"Saved: {path}")

    print("Finished.")


if __name__ == "__main__":
    main()

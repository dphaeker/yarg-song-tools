"""One line for each song that finish.py wrote. A ! marks the doubtful ones, and why."""

import json

from finish import RESULTS


def doubts(result):
    if result["bars_agree"] < 0.8:
        yield f"bars {result['bars_agree']:.2f}"
    if (result["missed_time"] or 0) > 0.08:
        yield f"missed {result['missed_time']:.2f}"
    if result["stumbles"] > 8:
        yield f"stumbles {result['stumbles']}"
    if max(result["backbeat"], result["on3"]) < 0.6:
        yield f"backbeat {result['backbeat']:.2f}"
    if result["odd_bars"] > 6:
        yield f"odd bars {result['odd_bars']}"
    for name in ("kick_ms", "snare_ms"):
        if (result[name] or 0) > 35:
            yield f"{name} {result[name]}"


def main():
    with open(RESULTS) as file:
        results = json.load(file)
    for name, result in sorted(results.items()):
        if "error" in result:
            print("!!", name, result["error"][:80])
            continue
        found = list(doubts(result))
        triplets, swung = (100 * result[what] / result["beats"] for what in ("triplet_beats", "swung16_beats"))
        print(
            "! " if found else "  ",
            f"{name[:44]:44} {result['bpm']:4} BPM, {result['meter']} a bar, triplets {triplets:3.0f}%, swung {swung:3.0f}%,",
            ", ".join(f"{drum} {count}" for drum, count in result["drums"].items()),
            "| " + "; ".join(found) if found else "",
        )


if __name__ == "__main__":
    main()

import argparse
import copy
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping


SCRIPT_DIR = Path(__file__).resolve().parent
MAXIMUM_KEYS = {"killsLongest"}
UNIQUE_LIST_KEYS = {"patientsHealed"}


def _natural_sort_key(path: Path) -> list[Any]:
    return [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", path.name)]


def _add_numbers(first: int | float, second: int | float) -> int | float:
    if isinstance(first, int) and isinstance(second, int):
        return first + second
    return float(Decimal(str(first)) + Decimal(str(second)))


def _merge_values(existing: Any, incoming: Any, key: str = "") -> Any:
    if isinstance(existing, Mapping) and isinstance(incoming, Mapping):
        result = copy.deepcopy(dict(existing))
        for child_key, value in incoming.items():
            if child_key in result:
                result[child_key] = _merge_values(result[child_key], value, str(child_key))
            else:
                result[child_key] = copy.deepcopy(value)
        return result

    if isinstance(existing, list) and isinstance(incoming, list):
        result = copy.deepcopy(existing)
        for value in incoming:
            if key not in UNIQUE_LIST_KEYS or value not in result:
                result.append(copy.deepcopy(value))
        return result

    if isinstance(existing, bool) and isinstance(incoming, bool):
        return existing or incoming

    if (
        isinstance(existing, (int, float))
        and not isinstance(existing, bool)
        and isinstance(incoming, (int, float))
        and not isinstance(incoming, bool)
    ):
        if key in MAXIMUM_KEYS:
            return max(existing, incoming)
        return _add_numbers(existing, incoming)

    # Metadata such as the current player name and squad should come from the
    # latest log. Empty values do not overwrite useful metadata from an earlier one.
    if incoming is None or incoming == "":
        return copy.deepcopy(existing)
    return copy.deepcopy(incoming)


def _merge_metadata(existing: Mapping[str, Any], incoming: Mapping[str, Any]) -> Dict[str, Any]:
    result = copy.deepcopy(dict(existing))
    for key, value in incoming.items():
        if value is not None and value != "":
            result[key] = copy.deepcopy(value)
    return result


def merge_player(existing: Mapping[str, Any], incoming: Mapping[str, Any]) -> Dict[str, Any]:
    result = copy.deepcopy(dict(existing))
    for section, value in incoming.items():
        if section not in result:
            result[section] = copy.deepcopy(value)
        elif section == "meta":
            result[section] = _merge_metadata(result[section] or {}, value or {})
        else:
            result[section] = _merge_values(result[section], value, str(section))
    return result


def combine_stats(stats_documents: Iterable[Mapping[str, Any]]) -> Dict[str, Any]:
    combined: Dict[str, Any] = {}
    for document in stats_documents:
        for player_id, player in document.items():
            if player_id.startswith("_"):
                if not isinstance(player, Mapping):
                    raise ValueError(f"Top-level metadata {player_id!r} must be a JSON object")
                combined[player_id] = _merge_metadata(combined.get(player_id, {}), player)
                continue

            if not isinstance(player, Mapping):
                raise ValueError(f"Player {player_id!r} must be a JSON object")
            if player_id in combined:
                combined[player_id] = merge_player(combined[player_id], player)
            else:
                combined[player_id] = copy.deepcopy(dict(player))
    return combined


def load_stats_file(path: Path) -> Mapping[str, Any]:
    try:
        with path.open("r", encoding="utf-8-sig") as file:
            data = json.load(file)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Could not read {path}: {error}") from error
    if not isinstance(data, Mapping):
        raise ValueError(f"Could not combine {path}: the top-level JSON value must be an object")
    return data


def combine_event_files(input_dir: Path, output_path: Path) -> tuple[Dict[str, Any], list[Path]]:
    input_dir = input_dir.resolve()
    output_path = output_path.resolve()
    files = sorted(
        (path for path in input_dir.glob("*.json") if path.resolve() != output_path),
        key=_natural_sort_key,
    )
    if not files:
        raise ValueError(f"No JSON files found in {input_dir}")

    combined = combine_stats(load_stats_file(path) for path in files)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
    try:
        with temporary_path.open("w", encoding="utf-8") as file:
            json.dump(combined, file, indent=2, ensure_ascii=False)
            file.write("\n")
        temporary_path.replace(output_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()
    return combined, files


def _default_input_dir() -> Path:
    for name in ("events", "event"):
        path = SCRIPT_DIR / name
        if path.is_dir():
            return path
    return SCRIPT_DIR / "events"


def main() -> int:
    parser = argparse.ArgumentParser(description="Combine TAW event statistics for the debriefing script")
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=_default_input_dir(),
        help="folder containing event JSON files (default: debriefing/events or debriefing/event)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=SCRIPT_DIR / "input" / "combined.json",
        help="combined JSON path (default: debriefing/input/combined.json)",
    )
    args = parser.parse_args()

    try:
        combined, files = combine_event_files(args.input_dir, args.output)
    except ValueError as error:
        parser.error(str(error))

    player_count = sum(not key.startswith("_") for key in combined)
    print(f"Combined {len(files)} event files and {player_count} players into {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

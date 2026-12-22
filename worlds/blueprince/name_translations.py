import argparse
import csv
import re
from collections import Counter
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from pathlib import Path
from typing import Mapping


TABLE = "spoiler_free_names.csv"
FIELDS = ("kind", "original", "public")
KINDS = {"item", "location", "text", "pattern"}
PATTERNS = (
    "Locked Trunk - {name} - {number}",
    "First Draft - {name}",
    "First Pickup - {name}",
    "Floorplan - {name}",
    "Upgrade Disk - {name}",
    "Bookshop - {name}",
    "Gift Shop - {name}",
    "Gasline Valve - {name}",
    "Break {name} Wall",
    "Unlock Basement Door {name}",
    "{name} Mora Jai Box",
    "UPGRADE DISK {name}",
    "SANCTUM KEY {name}",
    "Trap Take Steps {number}",
    "Trap Lose Stars {number}",
    "Trap Set Steps {number}",
    "Alzara Fortune {number}",
    "Aries Court Mora Jai Box {number}",
    "Solve Tomb Puzzle {number}",
    "Drafting Strategy: Architectural Digest Vol. {number}",
    "VAULT KEY {number}",
    "MICROCHIP {number}",
    "CABINET KEY {number}",
    "{name} {number}",
    "{number} {name}",
)
PLACEHOLDER = re.compile(r"\{(name|number)\}")
NUMBER_NAMES = {"Allowance", "Gold", "Dice", "Gems", "Keys", "Steps", "Stars", "Permanent Dice",
                "Permanent Gems", "Permanent Keys", "Permanent Luck", "Permanent Steps"}
SUFFIX_NAMES = {"Classroom", "Room", "Bunk Room", "Red Letter", "Trophy"}
TEXT_ALIASES = {
    "Kennel": "The Kennel",
    "Lost And Found": "Lost & Found",
    "Vault Key 149": "VAULT KEY 149",
    "Vault Key 233": "VAULT KEY 233",
    "Vault Key 304": "VAULT KEY 304",
    "Vault Key 370": "VAULT KEY 370",
    "File Cabinet Key - Patio": "CABINET KEY 1",
    "File Cabinet Key - Laundry Room": "CABINET KEY 2",
    "File Cabinet Key - Tunnel Area Past Crates": "CABINET KEY 3",
    "Sanctum Key - Room 46": "SANCTUM KEY ANTECHAMBER",
    "Sanctum Key - Vault": "SANCTUM KEY VAULT",
    "Sanctum Key - Clock Tower": "SANCTUM KEY CLOCK TOWER",
    "Sanctum Key - Reservoir Bottom": "SANCTUM KEY RESERVOIR",
    "Sanctum Key - Throne Room": "SANCTUM KEY THRONE ROOM",
    "Sanctum Key - Safehouse": "SANCTUM KEY SAFEHOUSE",
    "Sanctum Key - Music Room": "SANCTUM KEY MUSIC ROOM",
    "Sanctum Key - Mechanarium": "SANCTUM KEY MECHANARIUM",
    "The History of Orindia (1st ed.)": "History of Orindia (1st ed.)",
    "ABANDONED MINE": "Abandoned Mine",
    "ARCHIVES": "Archives",
    "COMMISSARY": "Commissary",
    "FOUNDATION": "The Foundation",
    "FREEZER": "Freezer",
    "GARAGE": "Garage",
    "GREAT HALL": "Great Hall",
    "HER LADYSHIPS CHAMBER": "Her Ladyship's Chamber",
    "LOST AND FOUND": "Lost & Found",
    "MECHANARIUM": "Mechanarium",
    "MORNING ROOM": "Morning Room",
    "OFFICE": "Office",
    "TOMB": "Tomb",
    "TRADING POST DYNAMITE": "Trading Post Dynamite",
    "TRADING POST TRADE": "Trading Post Trade",
    "VAULT": "Vault",
    "ANTECHAMBER": "Antechamber",
    "CLOCK TOWER": "Clock Tower",
    "MUSIC ROOM": "Music Room",
    "RESERVOIR": "Reservoir Bottom",
    "SAFEHOUSE": "Safehouse",
    "THRONE ROOM": "Throne Room",
}


@dataclass(frozen=True)
class Match:
    pattern: str
    parts: dict[str, str]


def match_pattern(value: str) -> Match | None:
    for pattern in PATTERNS:
        regex = "".join(
            re.escape(part) if index % 2 == 0 else
            (r"(?P<number>\d+)" if part == "number" else r"(?P<name>.+?)")
            for index, part in enumerate(re.split(r"\{(name|number)\}", pattern))
        )
        match = re.fullmatch(regex, value)
        if match and (pattern != "{number} {name}" or match["name"] in NUMBER_NAMES) and (
            pattern != "{name} {number}" or match["name"] in SUFFIX_NAMES
        ):
            return Match(pattern, match.groupdict())
    return None


def validate_public(value: str) -> None:
    if value != value.strip() or any(character in value for character in "\r\n"):
        raise ValueError(f"Public names cannot have surrounding whitespace or newlines: {value!r}")


def read_table(path: str | Path | None = None) -> dict[tuple[str, str], str]:
    if path is None:
        source = files(__package__).joinpath(TABLE)
    else:
        source = Path(path)
    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != list(FIELDS):
            raise ValueError(f"{TABLE}: expected columns {FIELDS}, got {reader.fieldnames}")
        table = {}
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{TABLE}:{reader.line_num}: expected exactly {len(FIELDS)} columns")
            kind, original, public = (row[field] for field in FIELDS)
            key = kind, original
            if kind not in KINDS or not original or key in table:
                raise ValueError(f"{TABLE}:{reader.line_num}: invalid or duplicate key {key!r}")
            validate_public(public)
            if kind == "pattern":
                if original not in PATTERNS:
                    if public:
                        raise ValueError(f"{TABLE}:{reader.line_num}: obsolete template {original!r} has an edit")
                    continue
                if Counter(PLACEHOLDER.findall(original)) != Counter(
                    PLACEHOLDER.findall(public or original)
                ):
                    raise ValueError(f"{TABLE}:{reader.line_num}: template must retain each placeholder exactly once")
                if "{" in PLACEHOLDER.sub("", public) or "}" in PLACEHOLDER.sub("", public):
                    raise ValueError(f"{TABLE}:{reader.line_num}: unknown template placeholder in {public!r}")
            elif PLACEHOLDER.search(public):
                raise ValueError(f"{TABLE}:{reader.line_num}: only patterns can contain placeholders")
            table[key] = public
    return table


def discover_table(items: Mapping[str, int], locations: Mapping[str, int]) -> dict[tuple[str, str], str]:
    table: dict[tuple[str, str], str] = {}
    used_text: Counter[str] = Counter()

    def visit(value: str) -> None:
        matched = match_pattern(value)
        if not matched:
            return
        table["pattern", matched.pattern] = ""
        for key, part in matched.parts.items():
            if key == "name":
                part = TEXT_ALIASES.get(part, part)
                if part in items:
                    if match_pattern(part):
                        visit(part)
                    else:
                        table["item", part] = ""
                elif part in locations:
                    if match_pattern(part):
                        visit(part)
                    else:
                        table["location", part] = ""
                else:
                    used_text[part] += 1
                    visit(part)

    for kind, names in (("item", items), ("location", locations)):
        for name in names:
            if kind == "location" and name in items:
                continue
            matched = match_pattern(name)
            if matched:
                visit(name)
            else:
                table[kind, name] = ""

    for value in used_text:
        if value not in items and value not in locations and not match_pattern(value):
            table["text", value] = ""
    for key in list(table):
        if key[0] == "location" and key[1] in items:
            del table[key]
    return table


def write_table(path: str | Path, items: Mapping[str, int], locations: Mapping[str, int]) -> None:
    path = Path(path)
    existing = read_table(path) if path.exists() else {}
    discovered = discover_table(items, locations)
    existing = {key: value for key, value in existing.items() if value or key in discovered}
    for key in discovered:
        existing.setdefault(key, "")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        for (kind, original), public in sorted(existing.items(), key=lambda entry: (
            ("item", "location", "text", "pattern").index(entry[0][0]), entry[0][1]
        )):
            writer.writerow(dict(kind=kind, original=original, public=public))


class NameTranslations:
    def __init__(self, items: Mapping[str, int], locations: Mapping[str, int],
                 table: Mapping[tuple[str, str], str] | None = None):
        self.items = items
        self.locations = locations
        self.table = read_table() if table is None else table
        for (kind, name) in self.table:
            if kind == "item" and name not in items or kind == "location" and name not in locations:
                raise ValueError(f"Unknown translation {kind} name {name!r}")
        self.item_names = self._translate("item", items)
        self.location_names = self._translate("location", locations)

    def _translate(self, kind: str, names: Mapping[str, int]) -> dict[str, str]:
        translated = {}
        originals = set(names)
        ids = {}
        collisions = []
        for name, address in names.items():
            public = self.public(kind, name)
            if public in ids and ids[public] != address:
                collisions.append(f"{public!r}: {ids[public]} and {address}")
            if public in originals and public != name:
                collisions.append(f"{public!r} collides with another original name")
            ids[public] = address
            translated[name] = public
        if collisions:
            raise ValueError(f"Invalid public {kind} names: " + "; ".join(collisions))
        return translated

    def public(self, kind: str, name: str) -> str:
        if kind == "item" and name not in self.items or kind == "location" and name not in self.locations:
            return name
        if self.table.get((kind, name)):
            return self.table[kind, name]
        if kind == "location" and name in self.items and self.table.get(("item", name)):
            return self.table["item", name]
        if self.table.get(("text", name)):
            return self.table["text", name]
        matched = match_pattern(name)
        if matched and ("pattern", matched.pattern) in self.table:
            template = self.table["pattern", matched.pattern] or matched.pattern
            if kind == "location" and matched.pattern == "Upgrade Disk - {name}" and not self.table[
                "pattern", matched.pattern
            ]:
                item = self._upgrade_disk_item(matched.parts["name"])
                if item and (self.table.get(("item", item)) or self.table.get(("pattern", "UPGRADE DISK {name}"))):
                    return self.public("item", item)
            parts = {key: self._part(value) if key == "name" else value for key, value in matched.parts.items()}
            return template.format(**parts)
        if (kind, name) in self.table or ("text", name) in self.table or (
            kind == "location" and name in self.items and ("item", name) in self.table
        ):
            return name
        raise ValueError(f"Missing translation entry for {kind} {name!r}; run the table generator")

    def _upgrade_disk_item(self, name: str) -> str | None:
        name = TEXT_ALIASES.get(name, name)
        for item in self.items:
            match = match_pattern(item)
            if match and match.pattern == "UPGRADE DISK {name}":
                part = match.parts["name"]
                if TEXT_ALIASES.get(part, part) == name:
                    return item
        return None

    def _part(self, value: str) -> str:
        if value in TEXT_ALIASES:
            target = TEXT_ALIASES[value]
            translated = self._part(target)
            return translated if translated != target else value
        if ("text", value) in self.table:
            return self.table["text", value] or value
        if ("item", value) in self.table:
            return self.table["item", value] or self._pattern_part(value)
        if ("location", value) in self.table:
            return self.table["location", value] or self._pattern_part(value)
        if value in self.items:
            return self.public("item", value)
        if value in self.locations:
            return self.public("location", value)
        return self._pattern_part(value)

    def _pattern_part(self, value: str) -> str:
        matched = match_pattern(value)
        if matched and ("pattern", matched.pattern) in self.table:
            template = self.table["pattern", matched.pattern] or matched.pattern
            return template.format(**{
                key: self._part(part) if key == "name" else part for key, part in matched.parts.items()
            })
        return value

    def changed(self, kind: str) -> dict[str, str]:
        names = self.item_names if kind == "item" else self.location_names
        return {name: public for name, public in names.items() if name != public}


@cache
def get_translations() -> NameTranslations:
    from .items import ITEM_NAME_TO_ID
    from .locations import LOCATION_NAME_TO_ID
    return NameTranslations(ITEM_NAME_TO_ID, LOCATION_NAME_TO_ID)


def main() -> None:
    parser = argparse.ArgumentParser(description="Update the Blue Prince translation table without losing edits.")
    parser.add_argument("--write", required=True, type=Path)
    args = parser.parse_args()
    from worlds.blueprince.items import ITEM_NAME_TO_ID
    from worlds.blueprince.locations import LOCATION_NAME_TO_ID
    write_table(args.write, ITEM_NAME_TO_ID, LOCATION_NAME_TO_ID)


if __name__ == "__main__":
    main()

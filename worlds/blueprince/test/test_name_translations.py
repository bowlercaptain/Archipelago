import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from ..items import ITEM_NAME_TO_ID, BluePrinceItem
from ..locations import LOCATION_NAME_TO_ID, BluePrinceLocation
from ..name_translations import FIELDS, NameTranslations, get_translations, read_table, write_table
from ..world import BluePrinceWorld
from BaseClasses import ItemClassification, MultiWorld, Region


class TestNameTranslations(TestCase):
    def setUp(self):
        self.table = read_table()

    def test_table_covers_all_registered_names_without_duplicate_rows(self):
        translations = get_translations()
        self.assertEqual(len(translations.item_names), len(ITEM_NAME_TO_ID))
        self.assertEqual(len(translations.location_names), len(LOCATION_NAME_TO_ID))
        self.assertEqual(len(self.table), len(set(self.table)))
        self.assertLess(len(self.table), 400)
        self.assertEqual(len({key for key in self.table if key[0] == "location" and
                              key[1].startswith("Locked Trunk - ")}), 0)
        self.assertEqual(translations.item_names["Ballroom"], "Back and Forth")
        self.assertEqual(translations.item_names["Bedroom"], "Step Agnostic")
        self.assertEqual(translations.item_names["Billiard Room"], "Precise Game")
        self.assertEqual(translations.item_names["BROKEN LEVER"], "Snapped Stick")
        self.assertEqual(translations.item_names["LUNCH BOX"], "Midday Meal")
        self.assertEqual(translations.item_names["Lunch Box"], "Lunch Box")
        self.assertEqual(translations.location_names["Locked Trunk - Entrance Hall - 1"],
                         "Storage In The Beginning 1")
        self.assertEqual(translations.location_names["First Draft - Garage"], "Visit Side Job")

    def test_blank_public_entries_retain_original_strings(self):
        table = {("item", "Garage"): "", ("item", "2 Gold"): "", ("text", "Gold"): "",
                 ("pattern", "{number} {name}"): ""}
        translations = NameTranslations({"Garage": 1, "2 Gold": 2}, {"First Pickup - Garage": 3},
                                        {**table, ("pattern", "First Pickup - {name}"): ""})
        self.assertEqual(translations.item_names, {"Garage": "Garage", "2 Gold": "2 Gold"})
        self.assertEqual(translations.location_names, {"First Pickup - Garage": "First Pickup - Garage"})

    def test_shared_strings_and_templates_reach_items_locations_and_data_package(self):
        self.table["item", "Garage"] = "Workshop Annex"
        self.table["pattern", "UPGRADE DISK {name}"] = "Expansion {name}"
        self.table["pattern", "First Draft - {name}"] = "Discovered {name}"
        self.table["pattern", "Locked Trunk - {name} - {number}"] = "{name} Cache {number}"
        self.table["pattern", "First Pickup - {name}"] = "Found {name}"
        self.table["pattern", "{number} {name}"] = "{name} x{number}"
        self.table["text", "Gold"] = "Coins"
        self.table["item", "Entrance Hall"] = "Lobby"
        self.table["pattern", "Upgrade Disk - {name}"] = ""
        self.table["pattern", "VAULT KEY {number}"] = "Vault Key {number}"
        translations = NameTranslations(ITEM_NAME_TO_ID, LOCATION_NAME_TO_ID, self.table)
        self.assertEqual(translations.item_names["Garage"], "Workshop Annex")
        self.assertEqual(translations.item_names["UPGRADE DISK GARAGE"], "Expansion Workshop Annex")
        self.assertEqual(translations.item_names["2 Gold"], "Coins x2")
        self.assertEqual(translations.location_names["First Draft - Garage"], "Discovered Workshop Annex")
        self.assertEqual(translations.location_names["Locked Trunk - Entrance Hall - 1"], "Lobby Cache 1")
        self.assertEqual(translations.location_names["Locked Trunk - Entrance Hall - 100"], "Lobby Cache 100")
        self.assertEqual(translations.location_names["Upgrade Disk - Garage"], "Expansion Workshop Annex")
        self.assertEqual(translations.location_names["First Pickup - Vault Key 149"], "Found Vault Key 149")
        self.assertEqual(translations.public("item", "Victory"), "Victory")

    def test_explicit_overrides_and_aliases(self):
        self.table["item", "Cursed Coffers"] = "Cursed Cache"
        self.table["item", "The Kennel"] = "Hound House"
        self.table["item", "History of Orindia (1st ed.)"] = "Ancient Chronicle"
        self.table["item", "VAULT KEY 149"] = "Ancient Vault Key"
        self.table["location", "First Draft - Garage"] = "Special Draft"
        self.table["pattern", "Bookshop - {name}"] = "Bookshop - {name}"
        self.table["pattern", "Floorplan - {name}"] = "Floorplan - {name}"
        translations = NameTranslations(ITEM_NAME_TO_ID, LOCATION_NAME_TO_ID, self.table)
        self.assertEqual(translations.location_names["Cursed Coffers"], "Cursed Cache")
        self.assertEqual(translations.location_names["Floorplan - Kennel"], "Floorplan - Hound House")
        self.assertEqual(translations.location_names["Bookshop - The History of Orindia (1st ed.)"],
                         "Bookshop - Ancient Chronicle")
        self.assertEqual(translations.location_names["First Pickup - Vault Key 149"], "Acquire Ancient Vault Key")
        self.assertEqual(translations.location_names["First Draft - Garage"], "Special Draft")

    def test_invalid_names_and_templates_are_rejected(self):
        self.table["item", "Garage"] = "Vault"
        with self.assertRaisesRegex(ValueError, "collides"):
            NameTranslations(ITEM_NAME_TO_ID, LOCATION_NAME_TO_ID, self.table)
        self.table["item", "Garage"] = ""
        self.table["item", "Vault"] = ""
        self.table["pattern", "Locked Trunk - {name} - {number}"] = "Cache {name}"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "table.csv"
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(FIELDS)
                writer.writerows((kind, original, public) for (kind, original), public in self.table.items())
            with self.assertRaisesRegex(ValueError, "placeholder"):
                read_table(path)

    def test_generator_preserves_edits_and_adds_new_entries(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "table.csv"
            write_table(path, ITEM_NAME_TO_ID, LOCATION_NAME_TO_ID)
            rows = read_table(path)
            rows["item", "Garage"] = "Workshop Annex"
            rows["location", "First Draft - Garage"] = "Special Draft"
            rows["item", "An Obsolete Item"] = ""
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(FIELDS)
                writer.writerows((kind, original, public) for (kind, original), public in rows.items())
            write_table(path, {**ITEM_NAME_TO_ID, "New Item": 123456789}, LOCATION_NAME_TO_ID)
            regenerated = read_table(path)
            self.assertEqual(regenerated["item", "Garage"], "Workshop Annex")
            self.assertEqual(regenerated["location", "First Draft - Garage"], "Special Draft")
            self.assertIn(("item", "New Item"), regenerated)
            self.assertNotIn(("item", "An Obsolete Item"), regenerated)

    def test_public_data_package_keeps_ids_and_internal_names(self):
        package = BluePrinceWorld.get_data_package_data()
        self.assertEqual(package["item_name_to_id"]["Side Job"], ITEM_NAME_TO_ID["Garage"])
        self.assertEqual(package["location_name_to_id"]["Storage In The Beginning 1"],
                         LOCATION_NAME_TO_ID["Locked Trunk - Entrance Hall - 1"])
        self.assertEqual(package["item_name_to_id"]["Snapped Stick"], ITEM_NAME_TO_ID["BROKEN LEVER"])
        self.assertEqual(package["location_name_to_id"]["Visit Side Job"], LOCATION_NAME_TO_ID["First Draft - Garage"])
        self.assertEqual(set(package["item_name_groups"]["Everything"]), set(get_translations().item_names.values()))
        self.assertEqual(set(package["location_name_groups"]["Everywhere"]),
                         set(get_translations().location_names.values()))
        self.table["item", "Garage"] = "Workshop Annex"
        self.table["item", "Entrance Hall"] = "Lobby"
        self.table["pattern", "First Draft - {name}"] = ""
        self.table["pattern", "Locked Trunk - {name} - {number}"] = "Locked Trunk - {name} - {number}"
        translations = NameTranslations(ITEM_NAME_TO_ID, LOCATION_NAME_TO_ID, self.table)
        from unittest.mock import patch
        with patch("worlds.blueprince.world.get_translations", return_value=translations):
            package = BluePrinceWorld.get_data_package_data()
        self.assertEqual(package["item_name_to_id"]["Workshop Annex"], ITEM_NAME_TO_ID["Garage"])
        self.assertEqual(package["location_name_to_id"]["Locked Trunk - Lobby - 1"],
                         LOCATION_NAME_TO_ID["Locked Trunk - Entrance Hall - 1"])
        self.assertNotIn("Side Job", package["item_name_to_id"])
        self.assertNotIn("Storage In The Beginning 1", package["location_name_to_id"])

    def test_spoiler_and_hint_names_follow_translations(self):
        self.table["item", "Garage"] = "Workshop Annex"
        self.table["location", "First Draft - Garage"] = "Special Draft"
        translations = NameTranslations(ITEM_NAME_TO_ID, LOCATION_NAME_TO_ID, self.table)
        from unittest.mock import patch
        with patch("worlds.blueprince.items.get_translations", return_value=translations), \
             patch("worlds.blueprince.locations.get_translations", return_value=translations):
            multiworld = MultiWorld(1)
            region = Region("Garage", 1, multiworld)
            location = BluePrinceLocation(1, "First Draft - Garage", 1, region)
            item = BluePrinceItem("Garage", ItemClassification.progression, 1, 1)
            location.place_locked_item(item)
            self.assertEqual(item.name, "Garage")
            self.assertEqual(location.name, "First Draft - Garage")
            self.assertEqual(str(item), "Workshop Annex")
            self.assertEqual(str(location), "Special Draft")
            self.assertEqual(item.hint_text, "Workshop Annex")
            self.assertEqual(location.hint_text, "at Special Draft")

    def test_slot_data_only_exposes_changed_names_for_mod_compatibility(self):
        self.table["item", "Garage"] = "Workshop Annex"
        self.table["location", "First Draft - Garage"] = "Special Draft"
        translations = NameTranslations(ITEM_NAME_TO_ID, LOCATION_NAME_TO_ID, self.table)
        world = SimpleNamespace(
            options=SimpleNamespace(as_dict=lambda *args: {}),
            starting_rooms=[SimpleNamespace(name="Garage")],
            shop_item_prices={"First Pickup - Garage": 2},
            morajai_box_color_codes={},
            dares=set(),
            world_version="0.2.1",
        )
        from unittest.mock import patch
        with patch("worlds.blueprince.world.get_translations", return_value=translations):
            data = BluePrinceWorld.fill_slot_data(world)
        self.assertEqual(data["item_name_translations"]["Workshop Annex"], "Garage")
        self.assertEqual(data["location_name_translations"]["First Draft - Garage"], "Special Draft")
        self.assertNotIn("Vault", data["item_name_translations"])
        self.assertEqual(data["location_name_translations"]["First Draft - Vault"], "Visit Secure Storage")
        self.assertEqual(data["starting_rooms"], ["Garage"])
        self.assertEqual(data["shop_item_prices"], {"First Pickup - Garage": 2})

    def test_default_slot_data_initializes_optional_game_features(self):
        from unittest.mock import patch
        from ..options import BluePrinceOptions
        world = object.__new__(BluePrinceWorld)
        world.options = BluePrinceOptions(**{
            name: option.from_any(option.default) for name, option in BluePrinceOptions.type_hints.items()
        })
        with patch("worlds.blueprince.world.rules._get_cost_lookup", return_value={"Shop": 15}):
            world.generate_early()
        self.assertEqual(world.shop_item_prices, {"Shop": 15})
        self.assertEqual(world.morajai_box_color_codes, {})
        self.assertEqual(world.dares, set())

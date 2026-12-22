from collections.abc import Mapping
import sys
from typing import Any, List, Set, ClassVar
import warnings
from typing import Any, List, Set, ClassVar
import warnings

# Imports of base Archipelago modules must be absolute.
from BaseClasses import Item, Location
from NetUtils import GamesPackage
from worlds.AutoWorld import World

from Options import OptionError
from .constants import CAMPSITE, ITEMS_BY_GROUPS, LOCATIONS_BY_GROUPS
from .name_translations import get_translations
# Imports of your world's files must be relative.
from . import items, locations, regions, rules, web_world
from . import (
    options as blue_prince_options,
)  # rename due to a name conflict with World.options


class BluePrinceWorld(World):
    """
    Blue Prince is a puzzle-adventure Roguelite where the player takes on the role of
    Simon P Jones as he explores the Mt. Holly estate, bequeathed to him in the will
    of his great uncle, Herbert S. Sinclair. The only stipulation is that Simon must
    discover a hidden 46th room within the mansion thereon to secure his inheritance.
    """

    game = "Blue Prince"

    # Set the Web World
    web = web_world.BluePrinceWebWorld()

    topology_present = True

    # Set the Options
    options_dataclass = blue_prince_options.BluePrinceOptions
    options: blue_prince_options.BluePrinceOptions # type: ignore

    # Our world class must have a static location_name_to_id and item_name_to_id defined.
    # We define these in regions.py and items.py respectively, so we just set them here.
    location_name_to_id = locations.LOCATION_NAME_TO_ID
    item_name_to_id = items.ITEM_NAME_TO_ID

    # Technically, Simon starts in the Entrance Hall, but for lore reasons, Starting at The Campsite is also acceptable, and is not a "room"
    # We will have to rework this when we add dare mode
    origin_region_name = CAMPSITE

    starting_rooms : List  # populated in items.py if room_draft_sanity is on, otherwise remains empty and unused
    shop_item_prices : dict[str, int] # populated in rules.py based on CostRando option
    morajai_box_color_codes : dict[str, str] # populated in rules.py based on MoraJaiRando option

    item_name_groups = ITEMS_BY_GROUPS
    location_name_groups = LOCATIONS_BY_GROUPS

    # Dares for dares mode
    dares : Set[str]

    # "soft"/"glitched" location access fake item for UT
    glitches_item_name = "Does it never end?"

    @classmethod
    def get_data_package_data(cls) -> GamesPackage:
        from worlds.AutoWorld import data_package_checksum

        if "--write" in sys.argv:
            # The generator must load even when new names are not in the table yet.
            return super().get_data_package_data()
        translations = get_translations()
        package = super().get_data_package_data()
        package["item_name_to_id"] = {
            translations.item_names[name]: address for name, address in cls.item_name_to_id.items()
        }
        package["location_name_to_id"] = {
            translations.location_names[name]: address for name, address in cls.location_name_to_id.items()
        }
        package["item_name_groups"] = {
            group: sorted({translations.item_names.get(name, name) for name in members})
            for group, members in cls.item_name_groups.items()
        }
        package["location_name_groups"] = {
            group: sorted({translations.location_names.get(name, name) for name in members})
            for group, members in cls.location_name_groups.items()
        }
        package.pop("checksum")
        package["checksum"] = data_package_checksum(package)
        return package

    # This defines the map page file locations for ut
    # tracker_world: ClassVar[dict[str, Any]] = {
    #     "map_page_folder": "tracker",
    #     "map_page_maps": "maps/maps.json",
    #     "map_page_locations": "locations/the_grounds.json",
    #     "item_page_items": "items/items.json",
    #     "item_page_item_layouts": {
    #         "name": "Rooms",
    #         "items": "Rooms",
    #         "cols": 5
    #     }
    # }

    # validate settings early in the generation process
    def generate_early(self) -> None:
        self.shop_item_prices = rules._get_cost_lookup()
        self.morajai_box_color_codes = {}
        self.dares = set()
        if sum(self.options.filler_item_distribution.value.values()) == 0:
            raise OptionError("Filler item distribution cannot be empty or have 0 total weight.")

        if self.options.trap_percentage.value > 0 and sum(self.options.trap_type_distribution.value.values()) == 0:
            raise OptionError("Trap type distribution cannot be empty when trap percentage is greater than 0.")

        if self.options.item_logic_mode.value <= 1 and self.options.trophy_sanity == True:
            raise OptionError("Trophy Sanity requires at least complex item logic.")

        if self.options.goal_type > blue_prince_options.GoalType.option_room46 and not self.options.dev_testing:
            if self.options.goal_type > blue_prince_options.GoalType.option_sanctum:
                raise OptionError("Goals past sanctum solves are not implemented.")
            else:
                warnings.warn("Sanctums Solves is not fully implemented.")

    # # Our world class must have certain functions ("steps") that get called during generation.
    # # The main ones are: create_regions, set_rules, create_items.
    # # For better structure and readability, we put each of these in their own file.
    def create_regions(self) -> None:
        regions.create_and_connect_regions(self)
        locations.create_all_locations(self)

    def set_rules(self) -> None:
        rules.set_all_rules(self)

    def create_items(self) -> None:
        items.create_all_items(self)

    def create_item(self, name: str) -> items.BluePrinceItem:    
        return items.create_item_with_correct_classification(self, name)

    def get_filler_item_name(self) -> str:
        return items.get_random_filler_item_name(self)
    
    def fill_hook(self,
                  progitempool: List["Item"],
                  usefulitempool: List["Item"],
                  filleritempool: List["Item"],
                  fill_locations: List["Location"]) -> None:
        # Very experimental, probably breaks stuff with generation when another world is involved
        locations.force_special_location_conditions(self, progitempool, usefulitempool, filleritempool, fill_locations)

    # There may be data that the game client will need to modify the behavior of the game.
    # This is what slot_data exists for. Upon every client connection, the slot's slot_data is sent to the client.
    # slot_data is just a dictionary using basic types, that will be converted to json when sent to the client.
    def fill_slot_data(self) -> Mapping[str, Any]:
        # If you need access to the player's chosen options on the client side, there is a helper for that.
        slot_data = self.options.as_dict(
            "room_draft_sanity",
            "locked_trunks_common",
            "locked_trunks_rare",
            "locked_trunks_complex",
            "extra_trunk_chance",
            "standard_item_sanity",
            "workshop_sanity",
            "upgrade_disk_sanity",
            "key_sanity",
            "special_shop_sanity",
            "item_logic_mode",
            "filler_item_distribution",
            "trap_type_distribution",
            "trap_percentage",
            "death_link_type",
            "death_link_grace",
            "death_link_protection",
            "death_link_monk_exception",
            "max_queued_deathlinks",
            "goal_type",
            "goal_sanctum_solves",
            "start_inventory",
        )
        slot_data["starting_rooms"] = [room.name for room in self.starting_rooms]
        slot_data["shop_item_prices"] = self.shop_item_prices
        slot_data["mora_jai_box_color_codes"] = self.morajai_box_color_codes
        slot_data["dares"] = self.dares
        slot_data["world_version"] = self.world_version
        translations = get_translations()
        slot_data["item_name_translations"] = {
            public: name for name, public in translations.changed("item").items()
        }
        slot_data["location_name_translations"] = translations.changed("location")
        return slot_data

    # This is for Universal Tracker
    # Allows UT to get the world state without needing the player yaml
    # def interpret_slot_data(self, slot_data: dict[str, Any]):
        
    #     pass
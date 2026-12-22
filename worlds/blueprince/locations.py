from __future__ import annotations

from logging import debug
import warnings
from typing import TYPE_CHECKING, List, Optional
from rule_builder.rules import *

from BaseClasses import CollectionState, ItemClassification, Location, LocationProgressType, Region, Region
from worlds.blueprince import world
from Fill import FillError
from .rules import *

from .options import GoalType, ItemLogicMode

from . import items
from .constants import *

from .data_rooms import rooms, blue_rooms, core_rooms
from .data_items import armory_items
from .data_other_locations import locations, keys, floorplans, shop_items, trophies, sanctum_keys, aries_court_mora_jai_boxes, upgrade_disks, workshop_contraptions
from .items import BluePrinceItem
from .name_translations import get_translations

if TYPE_CHECKING:
    from .world import BluePrinceWorld

LOCATION_NAME_TO_ID = (
    {
        k: v[LOCATION_ID_KEY]
        for k, v in locations.items()
    }
    | {
        # Create First Draft locations for each room.
        f"{FIRST_DRAFT} {k}": v[ROOM_ITEM_ID_KEY] * ROOM_MULTIPLIER
        for k, v in rooms.items()
    }
    | {
        FIRST_DRAFT_BUNK_ROOM_2: rooms[BUNK_ROOM][ROOM_ITEM_ID_KEY] * ROOM_MULTIPLIER + 1
    }
    | {
        # Create 100 locked trunk check locations for each room that has the ability to have locked trunks
        f"Locked Trunk - {k} - {idx}": v[ROOM_ITEM_ID_KEY] * ROOM_MULTIPLIER + 10_000 + idx
        for k, v in rooms.items()
        for idx in range(1, 101)
        if v[ROOM_CHEST_SPOT_COUNT_KEY] > 0
    }
    | {
        # Add First Pickup as locations for armory items.
        f"First Pickup - {k}": v[ITEM_ID_KEY] * ROOM_MULTIPLIER
        for k, v in armory_items.items()
    }
)


class BluePrinceLocation(Location):
    game = "Blue Prince"

    @property
    def spoiler_name(self) -> str:
        return get_translations().public("location", self.name)

    @property
    def hint_text(self) -> str:
        return "at " + self.spoiler_name.replace("_", " ").replace("-", " ")

    def __repr__(self) -> str:
        if self.parent_region and self.parent_region.multiworld:
            multiworld = self.parent_region.multiworld
            if multiworld.players == 1:
                return self.spoiler_name
            return f"{self.spoiler_name} ({multiworld.get_player_name(self.player)})"
        return f"{self.spoiler_name} (Player {self.player})"

def get_location_names_with_ids(location_names: list[str]) -> dict[str, int | None]:
    return {location_name: LOCATION_NAME_TO_ID[location_name] for location_name in location_names}

def create_all_locations(world: BluePrinceWorld) -> None:
    create_regular_locations(world)
    create_events(world)

def create_regular_locations(world: BluePrinceWorld) -> None:

    locations_to_setup : dict[str, Rule] = {}

    armory = world.get_region(THE_ARMORY)
    # Ignoring chance to get Knight's Shield by digging with Jack Hammer for now.
    for k, v in armory_items.items():
        location_key = f"First Pickup - {k}"
        locs = get_location_names_with_ids([location_key])
        armory.add_locations(locs, BluePrinceLocation)
    
    for room_key, v in rooms.items():
        if world.options.goal_type.value < 2 and room_key in [ROOM_46, GIFT_SHOP, TREASURE_TROVE]:
            continue # Skip Rooms that are past or at the goal

        if world.options.goal_type.value < 1 and room_key in [ANTECHAMBER]:
            continue # Skip Rooms that are at the goal

        if world.options.trophy_sanity == False and room_key in [TROPHY_ROOM] and world.options.goal_type.value < 2:
            continue # Skip Trophy Room when trophy sanity is off and goal is before it

        room = world.get_region(room_key)

        # Add roo, first draft
        location_key = f"{FIRST_DRAFT} {room_key}"
        if not is_implemented(location_key, world):
            continue

        if room_key not in [ENTRANCE_HALL, BUNK_ROOM]:
            locs = get_location_names_with_ids([location_key])
            room.add_locations(locs, BluePrinceLocation)

        elif room_key == BUNK_ROOM:
            locs = get_location_names_with_ids([FIRST_DRAFT_BUNK_ROOM, FIRST_DRAFT_BUNK_ROOM_2])
            room.add_locations(locs, BluePrinceLocation)
        # Add Nth locked trunk open

        trunk_count = 0

        if room_key in world.options.trunks.value:
            trunk_count = world.options.trunks.value[room_key]

        elif ROOM_CHEST_SPOT_TYPE_KEY not in v:
            trunk_count = 0

        elif v[ROOM_CHEST_SPOT_TYPE_KEY] == ROOM_CHEST_SPOT_COMMON:
            trunk_count = world.options.locked_trunks_common

        elif v[ROOM_CHEST_SPOT_TYPE_KEY] == ROOM_CHEST_SPOT_RARE:
            trunk_count = world.options.locked_trunks_rare
            
        elif v[ROOM_CHEST_SPOT_TYPE_KEY] == ROOM_CHEST_SPOT_COMPLEX:
            trunk_count = world.options.locked_trunks_complex

        trunks = [f"Locked Trunk - {room_key} - {idx}" for idx in range(1, trunk_count + 1) if v[ROOM_CHEST_SPOT_COUNT_KEY] > 0]
        locs = get_location_names_with_ids(trunks)

        if room_key == THE_POOL and world.options.goal_type.value < 2:
            if THE_POOL in world.options.trunks.value and world.options.trunks.value[THE_POOL] > 0:
                warnings.warn("Cannot create \"Locked Trunks - The Pool\" due to current goal type; Skipping.")
            continue # Skip The Pool locked trunks when the goal is before Gift Shop
        elif room_key == PLANETARIUM and world.options.item_logic_mode < ItemLogicMode.option_complex:
            if PLANETARIUM in world.options.trunks.value and world.options.trunks.value[PLANETARIUM] > 0:
                warnings.warn("Cannot create \"Locked Trunks - Planetarium\" due to current item logic mode; Skipping.")
            continue # Skip Planetarium locked trunks when logic mode is not complex

        room.add_locations(locs, BluePrinceLocation)

        # These trunks require extra logic
        if room_key == ENTRANCE_HALL:
            for idx in range(1, trunk_count + 1):
                world.set_rule(world.get_location(f"Locked Trunk - Entrance Hall - {idx}"), lambda state: state.can_reach_region(OBSERVATORY, world.player) or state.can_reach_region(LABORATORY, world.player))

        elif room_key == THE_POOL:
            for idx in range(1, trunk_count + 1): 
                world.set_rule(world.get_location(f"Locked Trunk - The Pool - {idx}"), lambda state: state.can_reach_region(GIFT_SHOP, world.player))

        elif room_key == MECHANARIUM:
            for idx in range(1, trunk_count + 1):
                world.set_rule(world.get_location(f"Locked Trunk - Mechanarium - {idx}"), MechanariumDoorRule(3))

        elif room_key == PLANETARIUM:
            for idx in range(1, trunk_count + 1):
                world.set_rule(world.get_location(f"Locked Trunk - Planetarium - {idx}"), PlanetariumRule())

    for k, v in locations.items():

        if IMPLEMENTATION_STATUS in v and v[IMPLEMENTATION_STATUS] == NOT_IMPLEMENTED:
            continue

        if world.options.goal_type.value < 4 and k in ["Ascend The Throne", "Throne of the Blue Prince Mora Jai Box"]:
            continue

        if world.options.goal_type.value < 3 and (k in aries_court_mora_jai_boxes or k in ["First Pickup - KEY of Aries", "First Pickup - ROYAL SCEPTER"]):
            continue

        if world.options.goal_type.value < 2 and (k in sanctum_keys or 
            k in ["First Pickup - LUNCH BOX", 
                  "First Pickup - CURSED EFFIGY", 
                  CURSED_COFFERS, 
                  "First Pickup - CROWN", 
                  "Underpass Mora Jai Box", 
                  "Floorplan - Treasure Trove",
                  "Gift Shop - Mt. Holly Tee", 
                  "Gift Shop - Lunch Box", 
                  "Gift Shop - Swim Trunks", 
                  "Gift Shop - Swim Bird Plushie", 
                  "Gift Shop - Blue Tents", 
                  "Gift Shop - Cursed Coffers"]
            or k in [f"Solved {s}" for s in [
            ORINDA_ARIES_SANCTUM,
            FENN_ARIES_SANCTUM,
            ARCH_ARIES_SANCTUM,
            ERAJA_SANCTUM,
            CORARICA_SANCTUM,
            MORA_JAI_SANCTUM,
            VERRA_SANCTUM,
            NUANCE_SANCTUM,
        ]] or k in [f"{s} Mora Jai Box" for s in [
            ORINDA_ARIES_SANCTUM,
            FENN_ARIES_SANCTUM,
            ARCH_ARIES_SANCTUM,
            ERAJA_SANCTUM,
            CORARICA_SANCTUM,
            MORA_JAI_SANCTUM,
            VERRA_SANCTUM,
            NUANCE_SANCTUM,
        ]]):
            continue 

        if world.options.goal_type.value < 1 and (k in ["First Pickup - BASEMENT KEY", "Break Tunnel Wall"] or "Unlock Basement Door" in k):
            continue # Skip locations that are past or at the goal

        if world.options.trophy_sanity == False and (k in trophies or k in ["Gift Shop - Blue Tents"]):
            continue # Skip placing trophies when trophy sanity is off

        if world.options.item_logic_mode.value <= 1 and k == "Trophy of Wealth":
            continue # Trophy of Wealth is impractical on basic item logic

        if not is_implemented(k, world):
            continue

        if k in shop_items and world.options.special_shop_sanity == False and NONSANITY_LOCATION_KEY in v:
            # Place special shop items at their in-game locations when special shop sanity is off.
            reg = world.get_region(v[LOCATION_ROOM_KEY])
            loc = BluePrinceLocation(world.player, k, None, reg)
            loc.place_locked_item(BluePrinceItem(v[NONSANITY_LOCATION_KEY], ItemClassification.progression_skip_balancing, None, world.player))

            reg.locations.append(loc)

            locations_to_setup[k] = get_location_rule(k)
            continue

        if NONSANITY_LOCATION_KEY in v and world.options.room_draft_sanity == False and k in floorplans.keys():
            if v[NONSANITY_LOCATION_KEY] != STARTING_INVENTORY:
                # Place room items at their in-game locations when room draft sanity is off.
                reg = world.get_region(v[LOCATION_ROOM_KEY])
                loc = BluePrinceLocation(world.player, k, None, reg)
                loc.place_locked_item(BluePrinceItem(v[NONSANITY_LOCATION_KEY], ItemClassification.progression_skip_balancing, None, world.player))

                reg.locations.append(loc)

                locations_to_setup[k] = get_location_rule(k)
                continue
        if LOCATION_ITEM_KEY in v and world.options.key_sanity == False and k in keys.keys():
            if v[LOCATION_ITEM_KEY] != STARTING_INVENTORY:
                # Place keys at their in-game locations when key sanity is off.
                reg = world.get_region(v[LOCATION_ROOM_KEY])
                loc = BluePrinceLocation(world.player, k, None, reg)
                loc.place_locked_item(BluePrinceItem(v[LOCATION_ITEM_KEY], ItemClassification.progression_skip_balancing, None, world.player))

                reg.locations.append(loc)

                locations_to_setup[k] = get_location_rule(k)
                continue

        if k in upgrade_disks.keys() and world.options.upgrade_disk_sanity == False and LOCATION_ITEM_KEY in v:
            if v[LOCATION_ITEM_KEY] != STARTING_INVENTORY:
                # Place upgrade disks at their in-game locations when upgrade disk sanity is off.
                reg = world.get_region(v[LOCATION_ROOM_KEY])
                loc = BluePrinceLocation(world.player, k, None, reg)
                loc.place_locked_item(BluePrinceItem(v[LOCATION_ITEM_KEY], ItemClassification.progression_skip_balancing, None, world.player))

                reg.locations.append(loc)

                locations_to_setup[k] = get_location_rule(k)
                continue

        if k in workshop_contraptions.keys() and world.options.workshop_sanity == False and LOCATION_ITEM_KEY in v:
            if v[LOCATION_ITEM_KEY] != STARTING_INVENTORY:
                # Place workshop contraptions at their in-game locations when workshop sanity is off.
                reg = world.get_region(v[LOCATION_ROOM_KEY])
                loc = BluePrinceLocation(world.player, k, None, reg)
                loc.place_locked_item(BluePrinceItem(v[LOCATION_ITEM_KEY], ItemClassification.progression_skip_balancing, None, world.player))

                reg.locations.append(loc)

                locations_to_setup[k] = get_location_rule(k)
                continue

        if k == "Allowance Token - Outer Entrance Hall Vase" and world.options.enable_obscure_locations != 2:
            if world.options.enable_obscure_locations == 0: continue
            locs = get_location_names_with_ids(["Allowance Token - Outer Entrance Hall Vase"])
            world.get_region(v[LOCATION_ROOM_KEY]).add_locations(locs, BluePrinceLocation)
            locations_to_setup["Allowance Token - Outer Entrance Hall Vase"] = get_location_rule("Allowance Token - Outer Entrance Hall Vase")
            world.get_location("Allowance Token - Outer Entrance Hall Vase").progress_type = LocationProgressType.EXCLUDED
            continue

        if world.options.throne_room_prominence.value == 2 and k == f"Floorplan - {THRONE_ROOM}":
            reg = world.get_region(v[LOCATION_ROOM_KEY])
            loc = BluePrinceLocation(world.player, k, get_location_names_with_ids([k])[k], reg)
            loc.place_locked_item(world.create_item(THRONE_ROOM))

            reg.locations.append(loc)

            locations_to_setup[k] = get_location_rule(k)
            continue

        location_key = k
        locs = get_location_names_with_ids([location_key])
        world.get_region(v[LOCATION_ROOM_KEY]).add_locations(locs, BluePrinceLocation)
        locations_to_setup[location_key] = get_location_rule(location_key)

    for location_key, rule in locations_to_setup.items():
        world.set_rule(world.get_location(location_key), rule)

def force_special_location_conditions(world: BluePrinceWorld,
                                    progitempool: List["Item"],
                                    usefulitempool: List["Item"],
                                    filleritempool: List["Item"],
                                    fill_locations: List["Location"]) -> None:
    
    item = world.random.choice(progitempool + usefulitempool + filleritempool) # randomly choose which pool to grab from, weighted by the size of each pool

    if item in progitempool:
        if attempt_to_fill_multiple_locations_with_same_item(world, progitempool, fill_locations):
            return
    if item in usefulitempool:
        if attempt_to_fill_multiple_locations_with_same_item(world, usefulitempool, fill_locations):
            return
    if item in filleritempool:
        if attempt_to_fill_multiple_locations_with_same_item(world, filleritempool, fill_locations):
            return

    if attempt_to_fill_multiple_locations_with_same_item(world, progitempool, fill_locations):
        return
    if attempt_to_fill_multiple_locations_with_same_item(world, usefulitempool, fill_locations):
        return
    if attempt_to_fill_multiple_locations_with_same_item(world, filleritempool, fill_locations):
        return
    raise FillError("Could not satisfy special location conditions. This should be impossible.")

# Attempts to fill both First Draft - Bunk Room Locations with two items with the same name, if possible
def attempt_to_fill_multiple_locations_with_same_item(world: BluePrinceWorld, pool: List["Item"], locations: List["Location"]) -> bool:
    multi : List[str] = []
    
    for item in pool:
        if item.name in multi:
            continue
        if len([x for x in pool if x.name == item.name]) > 1:
            multi.append(item.name)

    if len(multi) == 0:
        return False

    loc1 = world.get_location(FIRST_DRAFT_BUNK_ROOM)
    loc2 = world.get_location(FIRST_DRAFT_BUNK_ROOM_2)

    l1_item : Item | None = None

    order = list(range(len(pool)))
    world.random.shuffle(order)

    for i in order:
        item = pool[i]
        if item.name not in multi:
            continue

        if l1_item is None:
            if loc1.can_fill(world.multiworld.state, item, check_access=False) and loc1.item is None:
                l1_item = item

        elif item.name == l1_item.name:
            if loc2.can_fill(world.multiworld.state, item, check_access=False) and loc2.item is None:
                loc1.place_locked_item(l1_item)
                loc2.place_locked_item(item)

                locations.remove(loc1)
                locations.remove(loc2)
                # Item equality compares name and player, so list.remove can remove an
                # unplaced duplicate instead of either object we just placed.
                pool[:] = [candidate for candidate in pool if candidate is not l1_item and candidate is not item]
                print("Placed an item in both First Draft - Bunk Room locations to satisfy the condition that they have the same item.")
                return True
            else:
                l1_item = None

    assert False, "Could not find a way to fill the First Draft - Bunk Room locations with the same item. This should be impossible."

def get_location_rule(location_key: str) -> Rule:
    location_data = locations[location_key]
    
    if LOCATION_RULE_SIMPLE_COMMON not in location_data:
        return True_()
    
    rule = location_data[LOCATION_RULE_SIMPLE_COMMON]

    if isinstance(rule, Rule): # Added this because pylance was showing an error
        return rule

    raise Exception(f"Invalid rule for location {location_key}: {rule}")

def create_events(world: BluePrinceWorld) -> None:

    campsite = world.get_region(CAMPSITE)  # For Sanctum Solves Victory.
    antechamber = world.get_region(ANTECHAMBER)
    room_46 = world.get_region(ROOM_46)
    throne_room = world.get_region(THRONE_ROOM)
    apple_orchard = world.get_region(APPLE_ORCHARD)

    apple_orchard.add_event(
        "Raise SD",
        "Raised Satellite Dish",
        CanReachLocation("Raise Satellite"),
        location_type=BluePrinceLocation,
        item_type=items.BluePrinceItem,
    )

    # Set Victory as entering antechamber
    if world.options.goal_type.value == GoalType.option_antechamber:
        antechamber.add_event(
            "Antechamber First Entering Victory",
            "Victory",
            location_type=BluePrinceLocation,
            item_type=items.BluePrinceItem,
        )

    # Set Victory as reaching room 46
    if world.options.goal_type.value == GoalType.option_room46:
        room_46.add_event(
            "Room 46 First Entering Victory",
            "Victory",
            location_type=BluePrinceLocation,
            item_type=items.BluePrinceItem,
        )

    # Set Victory as opening X Sanctums.
    if world.options.goal_type.value == GoalType.option_sanctum:
        # Generate the necessary events for the solve count.
        for region in [
            ORINDA_ARIES_SANCTUM,
            FENN_ARIES_SANCTUM,
            ARCH_ARIES_SANCTUM,
            ERAJA_SANCTUM,
            CORARICA_SANCTUM,
            MORA_JAI_SANCTUM,
            VERRA_SANCTUM,
            NUANCE_SANCTUM,
        ]:
            world.get_region(region).add_event(
                f"Solved {region}",
                "Sanctum Solve",
                location_type=BluePrinceLocation,
                item_type=items.BluePrinceItem,
            )

        # Add solve count victory condition.
        campsite.add_event(
            "Solved Sanctums",
            "Victory",
            rule=lambda state: state.has("Sanctum Solve", world.player, world.options.goal_sanctum_solves.value),
            location_type=BluePrinceLocation,
            item_type=items.BluePrinceItem,
        )

    # Set Victory as ascending to the throne
    if world.options.goal_type.value == GoalType.option_ascend:
        throne_room.add_event(
            "Ascend The Throne Victory",
            "Victory",
            lambda state: state.has("Ascend The Throne", world.player),
            location_type=BluePrinceLocation,
            item_type=items.BluePrinceItem,
        )
        throne_room.add_event(
            "Ascended The Throne",
            "Ascend The Throne",
            (CanReachItemLocation(CROWN) &
                CanReachItemLocation(ROYAL_SCEPTER) &
                CanReachItemLocation(CURSED_EFFIGY)),
            location_type=BluePrinceLocation,
            item_type=items.BluePrinceItem,
        )
    elif world.options.goal_type.value > GoalType.option_ascend:
        throne_room.add_event(
            "Ascended The Throne",
            "Ascend The Throne",
            (CanReachItemLocation(CROWN) &
                CanReachItemLocation(ROYAL_SCEPTER) &
                CanReachItemLocation(CURSED_EFFIGY)),
            location_type=BluePrinceLocation,
            item_type=items.BluePrinceItem,
        )
        throne_room.add_event(
            "Unseal Blue Doors",
            "Blue Door Access",
            HasFromList(*[x for x in blue_rooms if x not in core_rooms], count = 8),
            location_type=BluePrinceLocation,
            item_type=items.BluePrinceItem,
        )

    # Set Victory as opening one of the boxes at the end of the tunnel
    if world.options.goal_type.value == GoalType.option_tunnel:
        tunnel_end = world.get_region("Tunnel Area Past Blue Door")
        tunnel_end.add_event(
            "Open a Tunnel Parlor Box",
            "Victory",
            location_type=BluePrinceLocation,
            item_type=items.BluePrinceItem
        )

    # Set Victory as entering the atelier and reading the blue prints.
    if world.options.goal_type.value == GoalType.option_blueprints:
        atelier = world.get_region("The Atelier")
        atelier.add_event(
            "Read The Blue Prints",
            "Victory",
            location_type=BluePrinceLocation,
            item_type=items.BluePrinceItem,
        )

    # Set North Lever Access
    world.get_region("Inner Sanctum").add_event(
        "Inner Sanctum North Lever",
        "North Lever Access",
        location_type=BluePrinceLocation,
        item_type=items.BluePrinceItem,
    )
    world.get_region(THRONE_ROOM).add_event(
        "Throne Room North Lever",
        "North Lever Access",
        location_type=BluePrinceLocation,
        item_type=items.BluePrinceItem,
    )

    # Chess Piece Access Rules
    for k, v in rooms.items():
        if v[ROOM_CHESS_PIECE_KEY] == CHESS_PIECE_NONE:
            continue
        if world.options.goal_type.value < 2 and k in [TREASURE_TROVE]:
            continue # Skip Rooms that are past or at the goal

        world.get_region(k).add_event(
            f"Has {k} Chess Piece",
            f"Chess Piece {v[ROOM_CHESS_PIECE_KEY]}",
            location_type=BluePrinceLocation,
            item_type=items.BluePrinceItem,
        )
        

def is_implemented(location_name: str, world: BluePrinceWorld) -> bool:
    if world.options.dev_testing:
        return True
    if location_name in locations:
        if IMPLEMENTATION_STATUS not in locations[location_name]:
            return True
        return locations[location_name][IMPLEMENTATION_STATUS] == IMPLEMENTED
    
    if location_name.startswith(f"{FIRST_DRAFT} "):
        room_name = location_name.replace(f"{FIRST_DRAFT} ", "")
        if room_name in rooms:
            if LOCATION_IMPLEMENTATION_STATUS not in rooms[room_name]:
                return True
            return rooms[room_name][LOCATION_IMPLEMENTATION_STATUS] == IMPLEMENTED

    return True
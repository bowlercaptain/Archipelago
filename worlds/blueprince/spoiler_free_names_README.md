# Blue Prince name translation

**Spoilers:** the accompanying `spoiler_free_names.csv` contains the real
names of Blue Prince items and locations. Only share it with people who are
already familiar with the game.

The CSV is for an expert to edit; spreadsheet applications can open it. The
IDs are not in the table: they come from the existing APWorld definitions and
never change when names are edited.

| Column | Meaning |
| --- | --- |
| `kind` | `item`, `location`, `text`, or `pattern` |
| `original` | The existing spelling or template. Do not edit this column. |
| `public` | The replacement shown to other players. Leave it blank to keep the original. |

The table contains only unique strings and shared templates, not thousands of
individual checks. For example:

- `item,Garage,Workshop Annex` renames the room item and also updates its
  first-draft and trunk names when those templates are left blank.
- `pattern,Locked Trunk - {name} - {number},{name} Cache {number}` changes
  all numbered trunk checks. Keep each placeholder exactly once; it can move
  within the template. The number is kept, and each room uses its own name.
- `text,Gold,Coins` renames the shared word in `1 Gold`, `2 Gold`, and `5 Gold`.
- Add `location,First Draft - Garage,Special Draft` to override just that
  location; add an `item` row to override just one item in a pattern. These
  exact overrides take precedence over templates and shared strings.

Public names must be unique within items and within locations. They also cannot
collide with another original name of the same kind. The APWorld checks these
rules when it loads. Save the file as UTF-8 CSV and restart generation or the
server after editing.

`LUNCH BOX` and `Lunch Box` are separate registered items, so their public
names must differ: `Midday Meal` is the implemented in-game item and `Lunch
Box` keeps its original name for the separate, unimplemented Gift Shop item.

The APWorld publishes the translated names in its data package, including chat
and network hints; spoiler and in-world hint text also use the public names.
Game logic, numeric IDs, option values, and slot data such as shop prices keep
their original names. The mod uses the translation mapping in slot data to
convert names back for its existing game logic. The tracker is for the Blue
Prince player and may show real names. Blank translations preserve the original
behavior; custom names require compatible APWorld and mod versions. The
APWorld's data-package checksum changes when public names change.
For translated starting items in the generated spoiler log, use this APWorld
fork's host; a standalone `.apworld` on an unmodified host still publishes
translated network names and regular spoiler entries.

To refresh the table after adding items or locations, run from the APWorld
repository root:

```powershell
python -c "from worlds.blueprince.name_translations import main; main()" --write worlds/blueprince/spoiler_free_names.csv
```

This keeps existing edits and adds missing rows. An empty override for an
obsolete entry is removed; a nonempty edit is preserved for review and should
be removed if that item or location no longer exists.

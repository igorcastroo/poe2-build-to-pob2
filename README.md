# PoE2 Build to PoB2

![A passive-skill tree flowing into a PoB2 planner and import code](assets/poe2-build-to-pob2-hero.png)

**Mobalytics guides to one staged Path of Building 2 build.**

`poe2-build-to-pob2` imports PoE2 `.build` files or a public Mobalytics guide URL, then creates one PoB2 XML, import code, and JSON report. Every valid guide variant becomes a matching Tree Spec, Skill Set, and Item Set that you can select inside PoB2.

## What it does

- Imports multiple local `.build` files and orders campaign, interlude, endgame, high-investment, and mirror stages.
- Uses an embedded, valid **PoB2 code** from a guide directly when it covers the selected planner variant's active gems; otherwise imports every public **Mobalytics Build Planner Export** variant. The final code is copied automatically.
- Defaults to the newest bundled tree (currently 1_0) for local files and Mobalytics guides. Explicit version tags and CLI overrides still select the matching catalog.
- Preserves active gems, support gems, stage notes, weapon sets, socketed jewels, and matching quest-reward selections.
- Creates editable PoB2 equipment suggestions from Mobalytics bases, including their catalogued implicits, named uniques, and supplied modifier lines when the official PoB2 catalog can confirm the item base.
- Generates XML, a zlib + Base64 import code, and a report. XML/code round-trip and set references are validated before output.
- Offers Portuguese (Brazil) and English (US) interface text. Translation changes only the application interface, never imported build data.

The Windows interface is built with Tkinter; the source requires Python 3.10 or newer.

## Windows executable

Open `Build2PoB2.exe`. It is the ready-to-run Windows version and includes Python, Tkinter, the PoB2 0_5 and 1_0 catalogs, item bases, and unique-base references. Python is not required.

- Local files work offline. For empty jewel sockets in Maxroll exports, the converter requests the linked planner from maxroll.gg and matches the guide, profile, ascendancy and allocated socket. It sends only the planner URL. Disable this lookup in **Advanced** or use `--offline`. Existing jewel data takes priority.
- A Mobalytics guide URL needs internet access only while its public variants are downloaded.
- **Import guide** uses a published PoB2 code directly when it covers the selected variant's active gems; otherwise it imports, converts, and copies the PoB2 code in one action.
- **Save PoB2** additionally saves XML, code, and report to the location you choose; an existing selected output is replaced.
- The app starts in Portuguese (Brazil). Use the language selector at the top to change the visible interface to English (US).

Download the executable and ZIP package from the [latest release](https://github.com/igorcastroo/poe2-build-to-pob2/releases/latest).

## For developers: running the source version

1. Extract the ZIP to a folder.
2. Open **Abrir Conversor.bat**, or run `py converter.py --gui` from a terminal in that folder.
3. Add local `.build` files, or paste a public `https://mobalytics.gg/poe-2/builds/...` guide URL and select **Import guide**.
4. Review the stages and move them if necessary. The list order is the final PoB2 order.
5. Adding local files or importing a guide automatically copies the PoB2 code. After changing stages or options, select **Copy code** to regenerate it without saving.
6. Use **Save PoB2** when you also want saved `.xml`, `.txt`, and `.report.json` files.
7. In PoB2, select **Import/Export Build → Import from Code** and paste the copied code.

The GUI replaces output files after you select their destination. The CLI remains protective and refuses to overwrite an existing prefix. XML can also be placed in the PoB2 builds folder.

This development path requires Python with Tkinter. Install the runtime dependency before running the source version:

```powershell
python -m pip install -r requirements.txt
```

End users should download `Build2PoB2.exe` from the latest release.

## Mobalytics guide URL import

Paste a public PoE2 guide URL in the GUI and select **Import guide**. The app first looks for an embedded PoB2 code. If it decompresses and validates as `PathOfBuilding2` and contains the active gems listed in the selected planner variant, that original code is copied and can be saved without downloading or converting any `.build` file. Otherwise, the app calls Mobalytics' public **Build Planner Export** endpoint for each variant, then validates every returned `.build` before adding it to the list. No login, cookies, credentials, or Mobalytics account data are read or sent by the application.

Only successfully validated files are added. A malformed, empty, unavailable, or oversized variant is shown as rejected and never becomes an invented stage. The downloaded files live in a temporary application folder and are deleted when the program closes; the resulting XML, code, and report are saved only where you choose.

The public guide page can also state a selected **quest reward**. Those explicit selections are recorded in the temporary `.build` metadata and translated into PoB2's **Config → Quest Rewards** inputs only when the reward, area, act, and modifier text exactly match the selected PoB2 catalog. Rewards that do not match stay in the preserved source JSON and report; they are never guessed. The Mobalytics Build Planner export does not expose combat, enemy, DPS, or general Config settings, so those fields remain at PoB2 defaults for you to adjust.

Jewels selected in each guide variant are recorded with their passive-tree socket and imported into that stage's PoB2 tree. Known jewel modifier slugs use the official PoB2 modifier text with midpoint rolls; unknown modifiers remain identified in the conversion report instead of being guessed.

Tattooed Runes selected on each variant's equipment are imported into the matching PoB2 item sockets, including weapon swaps and repeated runes. The bundled `rune_names.json` maps Mobalytics item slugs to rune names supported by PoB2. An unknown rune or a rune whose equipment item cannot be created is retained in the source notes and listed under `unmapped_runes` in the report.

This integration depends on Mobalytics' public page and export format, so it can require maintenance if they change their site. The conversion after import remains local.

## CLI

Run the following commands from the extracted folder:

```powershell
python converter.py "C:\MyGuides\*.build" --class Monk -o "C:\MyGuides\GigaBonk"
python converter.py "Act 1.build" "Act 2.build" "Mirror Tier.build" --keep-order --class Monk -o result
python converter.py "C:\MyGuides" --map passives.json --class Monk -o result
python converter.py --validate result.txt
python converter.py --gui
```

Without `--keep-order`, ordering uses the **file name**: Act 1… → Interludes → Early → Mid → Late → High → Mirror. Unrecognized names appear afterward in natural order. Variants within the same phase are ordered by name. In the GUI, the final order shown in the list always wins.

Exit code `0` means success and `2` means failure. Corrupt, empty, wrong-version, or malformed files are skipped and listed in the report. If no valid build remains, no PoB is created. Blocking errors show diagnostics in the terminal; the Python API also exposes `ConversionError.report`.

## Passive map and versions

The **1_0** catalog uses PoB2 0.26.0 data with 5,422 passive nodes and 1,243 live gem entries. It maps alternate metadata IDs to the game IDs that PoB loads. Four old game IDs share Lua keys with later entries for the same effect. The catalog keeps these as aliases. Greentusk uses the Maxroll guide template alongside the PoB2 unique items.

To check complete 1.0 builds against the Windows PoB2 engine, use a trusted installation and the matching upstream source folder containing HeadlessWrapper.lua and _SimpleGraphic.def.lua. The checker runs in a temporary directory and requires every declared equipment slot to be filled. It checks item bases, socketed jewels, gem identities, variants, levels and quality after loading. It does not measure DPS or verify that every modifier is implemented.

```powershell
python tests/check_pob.py "C:\PoB2" "C:\PoB2-source\src" build.xml
```

The legacy catalog contains **4,914 passive IDs**, **967 gems**, classes, ascendancies, and inventory slots extracted from the public PoB2 repository for tree **0_5**. Game version **0.5.5** uses this tree identifier, but the presence of an ID in the map does not prove that balance values are identical across patches.

The map follows the PoB2 association: GGG internal `stringId` → numeric `skill`, equivalent to the passive hash used by PoB. Unknown IDs are **not matched by similar names**. In the CLI, unknown IDs stop conversion by default. `--allow-partial` omits them from active sets while retaining them in the notes and report. The Windows app enables partial conversion by default. Open **Advanced** to change this setting, select a passive map or specify the class.

`--map` accepts the formats below. The supplied map replaces the passive section entirely; there is no silent fallback to the bundled catalog.

```json
{"internal_id": 12345}
```

```json
[{"Id": "internal_id", "PassiveSkillsHash": 12345}]
```

```json
{"internal_id": {"PassiveSkillsHash": 12345}}
```

```json
{"tree_version": "0_5", "passives": {"internal_id": 12345}}
```

The IDs above only illustrate the structure; **they are not a usable game map**. Use actual IDs from the catalog or your `passives.json`. Negative, non-16-bit, fractional, Boolean, and conflicting mappings are rejected. Versionless maps are treated as belonging to the selected catalog version, which is the responsibility of the map provider.

To refresh all data from a PoB2 folder containing `TreeData/<version>/tree.json`, `Data/Gems.lua`, `Data/InventorySlots.lua`, `Data/Bases/`, and `Data/Uniques/`:

```powershell
python catalog_tools.py "C:\PoB2" --tree-version 0_5 -o current-catalog.json
python converter.py "C:\MyGuides\*.build" --catalog current-catalog.json --class Monk -o result
```

A clone of the official repository can be used as the source. The extractor **reads data without executing Lua**. If the upstream format changes or ambiguities exist, it stops. A catalog for another version must replace the entire catalog; changing only the `--tree-version` number is not sufficient.

## Preserved data

- One Tree Spec, Skill Set, and Item Set with the same title for every valid stage.
- Mapped passives, weapon sets 1/2, and per-node notes.
- Gems and supports matched by exact catalog IDs, including gem notes.
- Description, author, link, notes, intervals, and additional fields from the original JSON in the Notes section and report.
- Unique equipment resolved by exact catalog name; other equipment guidance in inventory-slot notes.

An official `.build` often carries **equipment guidance**, rather than complete items. Unique names
that exactly match the bundled PoB2 catalog now create equipped items with their base and modifier text.
The catalog contains 432 unambiguous unique templates from the same PoB2 commit as the other mappings.
The `Current` variant is selected when available, and modifier ranges use midpoint rolls (`{range:0.5}`).
These are catalog defaults, not the guide's actual rolls; this is recorded in the slot note and report.
Unknown or ambiguous names remain notes with `itemId=0`. An exact known base plus numbered modifiers still creates an editable rare suggestion item. Catalogued base implicits are emitted in PoB2's `Implicits: N` section with midpoint rolls when the guide does not supply a roll. Its base is repeated as the required rare name, and `Item Level: 1` is parser scaffolding. Ambiguous base names do not receive a guessed implicit.
For sources that provide actual PoB item text, an `inventory_slots` entry may use `raw_text` beginning
with `Rarity: ...`. This text takes precedence over the catalog and is copied literally. PoB2 remains
responsible for parsing the item's base and modifiers. Older custom catalogs without `uniques` keep
unique names as notes; regenerate them with `catalog_tools.py` to include the unique templates.

`level_interval` says when something is recommended for the character; it is **not a gem level**. When the input explicitly provides `level` and `quality`, they are preserved. PoB2 requires numeric XML fields even for support gems, so missing values use the minimum technical values `level=1` and `quality=0`; active gems with a missing level are flagged in the report for manual adjustment. The tool does not infer numbers from prose or equipment priorities.

The tool does not reconstruct DPS calculations, combat configuration, item modifiers described only in prose, attribute/mastery selections inferred from notes, tree links, or intervals as extra stages. The exception is an explicit Mobalytics quest-reward choice that exactly matches the bundled PoB2 catalog; it becomes a PoB2 Config input. Interval notes are preserved and each input file remains one stage. Inputs that do not follow the official JSON schema need a dedicated adapter.

## Validation and Giga Bonk reference

The implemented flow follows the established result: multiple `.build` files → one PoB2 → stage-specific sets → mapped internal IDs → XML → zlib → URL-safe Base64.

Automatic validation checks exact **XML → compression/code → decompressed XML** equality, set structure, and item references. Tests cover sorting, invalid files, unknown IDs, Unicode notes, weapon sets, gems, slots, versions, and overwrite protection.

```powershell
python -m unittest discover -s tests -v
```

**Validation limitation:** the original Giga Bonk `.build` files and final PoB were not available in the recovered attachments. Therefore, this project does not claim to reproduce its nine stages / 208 nodes or to have been imported interactively in PoB2. The XML was checked against PoB2's public loaders, and round-trip validation does not replace visual verification of the tree inside the application. The bundled examples are test data, not the Giga Bonk guide.

## Security and publishing

The repository intentionally ignores credentials, certificates, local `.build` files, generated XML/TXT/report files, and release binaries. Keep only synthetic examples under `examples/`. Publish `Build2PoB2.exe` and ZIP packages through GitHub Releases instead of committing them to the repository history.

## Sources

- [Official GGG `.build` schema](https://www.pathofexile.com/developer/docs/game#buildplanner)
- [PoB2 source code and data](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2)
- Snapshot used: `3887ae68a6a6b8bb7b41d1b61998f1aa184201e4`.
- XML fields were checked against `PassiveSpec.lua`, `SkillsTab.lua`, `ItemsTab.lua`, `TreeTab.lua`, `Build.lua`, and `GameVersions.lua` in that snapshot.

The catalog contains game data © Grinding Gear Games, derived from PoB2. See `THIRD_PARTY_LICENSES.md` for notices from the source project.

"""Extract JSON mappings from a local PoB2 source tree; never execute Lua."""
import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path


def extract_uniques(directory):
    """Read literal PoB unique templates without executing Lua."""
    uniques = {}
    ambiguous = set()
    for path in sorted(Path(directory).glob('*.lua')):
        lua = path.read_text(encoding='utf-8')
        lua = re.sub(r'--\[\[.*?\]\]', '', lua, flags=re.S)
        lua = re.sub(r'--[^\n]*', '', lua)
        for block in re.findall(r'\[\[(.*?)\]\]', lua, re.S):
            lines = block.strip().splitlines()
            if len(lines) < 2:
                raise ValueError(f'Incomplete unique in {path.name}')
            name = lines[0].strip()
            raw = 'Rarity: UNIQUE\n' + '\n'.join(lines)
            if name in ambiguous:
                continue
            if name in uniques and uniques[name] != raw:
                del uniques[name]
                ambiguous.add(name)
                continue  # A name alone cannot select between different bases.
            uniques[name] = raw
    return uniques


def _lua_string(value):
    """Decode the small escape subset used by generated PoB data strings."""
    escapes = {'n': '\n', 'r': '\r', 't': '\t', '"': '"', '\\': '\\'}

    def replace(match):
        escaped = match.group(1)
        if escaped not in escapes:
            raise ValueError(f'Unsupported Lua string escape: \\{escaped}')
        return escapes[escaped]

    return re.sub(r'\\(.)', replace, value)


def base_blocks(directory):
    """Newer installations key the base table by metadata path, not display name."""
    pattern = re.compile(r'itemBases\["((?:\\.|[^"\\])+)"\]\s*=\s*\{(.*?)\n\}', re.S)
    for path in sorted(Path(directory).glob('*.lua')):
        for key, block in pattern.findall(path.read_text(encoding='utf-8')):
            display = re.search(r'^\s*name\s*=\s*"((?:\\.|[^"\\])+)"', block, re.M)
            yield _lua_string(display[1] if display else key), block


def extract_base_implicits(directory):
    """Read unambiguous base implicits from generated PoB base data."""
    found, ambiguous = {}, set()
    implicit_pattern = re.compile(r'\n\s*implicit\s*=\s*"((?:\\.|[^"\\])*)"')
    for name, block in base_blocks(directory):
        match = implicit_pattern.search('\n' + block)
        if not match:
            continue
        implicit = _lua_string(match.group(1))
        if name in ambiguous:
            continue
        if name in found and found[name] != implicit:
            del found[name]
            ambiguous.add(name)
        else:
            found[name] = implicit
    return found


def extract_item_mods(directory):
    """Read generated modifier display lines without executing Lua."""
    found, ambiguous = {}, set()
    pattern = re.compile(
        r'^\s*\["((?:\\.|[^"\\])+)"\]\s*=\s*\{\s*type\s*=\s*"([^"\n]+)",\s*'
        r'affix\s*=\s*"((?:\\.|[^"\\])*)",\s*(.*?)\s*statOrder\s*=', re.M)
    for path in sorted(Path(directory).glob('Mod*.lua')):
        lua = path.read_text(encoding='utf-8')
        for raw_id, kind, raw_affix, display_part in pattern.findall(lua):
            lines = [_lua_string(value) for value in
                     re.findall(r'"((?:\\.|[^"\\])*)"', display_part)]
            if not lines:
                continue
            identifier = _lua_string(raw_id)
            value = {'type': kind, 'affix': _lua_string(raw_affix), 'lines': lines}
            if identifier in found and found[identifier] != value:
                ambiguous.add(identifier)
            else:
                found[identifier] = value
    return {identifier: value for identifier, value in found.items()
            if identifier not in ambiguous}


def read_tree(directory):
    tree_json = directory / 'tree.json'
    if tree_json.exists():
        return json.loads(tree_json.read_text(encoding='utf-8'))
    lua = (directory / 'tree.lua').read_text(encoding='utf-8')
    classes = []
    section = lua.split('\n\tclasses={\n', 1)[1].split('\n\t}', 1)[0]
    for block in re.findall(r'^\t\t\[\d+\]=\{(.*?)\n\t\t\}', section, re.M | re.S):
        cls = re.search(r'\n\t\t\tintegerId=(\d+),\s*name="([^"]+)"', block)
        if not cls:
            raise ValueError('Unknown PoB class format')
        asc = re.findall(r'internalId="([^"]+)",\s*name="([^"]+)"', block)
        classes.append({'integerId': int(cls[1]), 'name': cls[2],
                        'ascendancies': [{'internalId': key, 'name': name} for key, name in asc]})
    nodes = {}
    for key, block in re.findall(r'^\t\t\[(\d+)\]=\{(.*?)\n\t\t\}', lua, re.M | re.S):
        string_id = re.search(r'\n\t\t\tstringId="([^"]+)"', block)
        skill = re.search(r'\n\t\t\tskill=(\d+)', block)
        if string_id and skill:
            nodes[key] = {'stringId': string_id[1], 'skill': int(skill[1])}
    return {'classes': classes, 'nodes': nodes}


def base_renames(data, version, bases, previous_bases=None):
    """Only migrate removed names with a confirmed replacement."""
    aliases = {}
    renamed = data / f'RenamedBases_{version}.lua'
    if renamed.exists():
        aliases.update(re.findall(r'^\s*\["([^"]+)"\]\s*=\s*"([^"]+)"',
                                  renamed.read_text(encoding='utf-8'), re.M))
    if previous_bases:
        def by_id(directory):
            pairs = {}
            for path in Path(directory).glob('*.lua'):
                pairs.update(re.findall(r'itemBases\["([^"]+)"\]\s*=\s*\{\s*name\s*=\s*"([^"]+)"',
                                        path.read_text(encoding='utf-8')))
            return pairs
        current = by_id(data / 'Bases')
        candidates = {}
        for key, old in by_id(previous_bases).items():
            if key in current:
                candidates.setdefault(old, set()).add(current[key])
        for old, names in candidates.items():
            if len(names) == 1:
                aliases.setdefault(old, next(iter(names)))
    return {old: new for old, new in aliases.items() if old not in bases and new in bases}


def extract(source, version, previous_bases=None):
    source = Path(source)
    if (source / 'src').is_dir():
        source /= 'src'
    tree = read_tree(source / 'TreeData' / version)
    nodes = {}
    for node in tree['nodes'].values():
        if node.get('stringId') and 'skill' in node:
            key, value = node['stringId'], node['skill']
            if key in nodes and nodes[key] != value:
                raise ValueError(f'Ambiguous passive: {key}')
            nodes[key] = value
            if version == '1_0':
                nodes[f'node-{value}'] = value
    gems, gem_aliases, by_key = {}, {}, {}
    lua = (source / 'Data/Gems.lua').read_text(encoding='utf-8')
    for block in re.split(r'\n\t\["', lua)[1:]:
        def field(name):
            m = re.search(r'\n\t\t' + name + r' = "([^"\n]*)"', block)
            return m.group(1) if m else None
        game_id = field('gameId')
        if game_id:
            key = block.split('"', 1)[0]
            entry = {k: v for k, v in {'nameSpec': field('name'), 'variantId': field('variantId')}.items() if v}
            # PoB sanitises these generated placeholders when loading its data.
            entry['nameSpec'] = {'Spectre: {0}': 'Summon Spectre',
                                 'Companion: {0}': 'Tamed Companion'}.get(entry['nameSpec'], entry['nameSpec'])
            # Lua keeps the last entry for a repeated key. Older game IDs
            # are aliases only if the variant and effect are identical.
            effect = field('grantedEffectId')
            if key in by_key:
                old_id, old_effect = by_key[key]
                old = gems.pop(old_id)
                if old == entry and effect and old_effect == effect:
                    gem_aliases[old_id] = key
            by_key[key] = (game_id, effect)
            if game_id in gems and gems[game_id] != entry:
                raise ValueError(f'Ambiguous gem: {game_id}')
            gems[game_id] = entry
    gem_aliases = {old: by_key[key][0] for old, key in gem_aliases.items()}
    gem_aliases.update({key: game_id for key, (game_id, _) in by_key.items()})
    slots = {}
    lua = (source / 'Data/InventorySlots.lua').read_text(encoding='utf-8')
    for name, game_id, x in re.findall(r'\["([^"]+)"\] = \{ id = "([^"]+)", slot_x = (\d+)', lua):
        slots[f'{game_id}:{x}'] = name
    # Official Build Planner exports use Charm1:0..2, while some PoB2 data
    # snapshots expose those same slots as Flask1:2..4.
    for index in range(3):
        flask_slot = slots.get(f'Flask1:{index + 2}')
        if flask_slot:
            slots.setdefault(f'Charm1:{index}', flask_slot)
            if version == '1_0':
                slots.setdefault(f'Trinket1:{index + 2}', flask_slot)
    bases_directory = source / 'Data' / 'Bases'
    item_bases = {name for name, _ in base_blocks(bases_directory)}
    aliases = base_renames(source / 'Data', version, item_bases, previous_bases)
    base_implicits = extract_base_implicits(bases_directory)
    unique_bases, ambiguous_unique_bases = {}, set()
    for path in (source / 'Data' / 'Uniques').glob('*.lua'):
        text = path.read_text(encoding='utf-8')
        for name, base in re.findall(r'\[\[\r?\n([^\r\n]+)\r?\n([^\r\n]+)', text):
            if base not in item_bases:
                continue
            if name in unique_bases and unique_bases[name] != base:
                ambiguous_unique_bases.add(name)
                continue
            unique_bases[name] = base
    for name in ambiguous_unique_bases:
        unique_bases.pop(name, None)
    quest_rewards = []
    quest_lua = (source / 'Data/QuestRewards.lua').read_text(encoding='utf-8')
    for block in re.findall(r'\n\t\{\n(.*?)\n\t\},', quest_lua, re.S):
        def quest_field(name):
            match = re.search(r'\["' + re.escape(name) + r'"\] = "([^"\n]*)"', block)
            return match.group(1) if match else None
        row = {name: quest_field(name) for name in ('Description', 'Area', 'Info', 'Stat')}
        row = {name: value for name, value in row.items() if value is not None}
        options = re.search(r'\["Options"\] = \{(.*?)\n\t\t\},', block, re.S)
        if options:
            row['Options'] = [value.replace(r'\n', '\n').replace(r'\t', '\t')
                              for value in re.findall(r'"([^"\n]*)"', options.group(1))]
        if 'Description' not in row or 'Area' not in row or 'Info' not in row:
            raise ValueError('Quest reward extraction found an incomplete entry')
        row['useConfig'] = '["useConfig"] = false' not in block
        quest_rewards.append(row)
    classes = [{ 'name': c['name'], 'integerId': c['integerId'],
                 'ascendancies': [{ 'name': a['name'], 'internalId': a['internalId']} for a in c['ascendancies']]}
               for c in tree['classes']]
    if not nodes or not gems or not slots or not classes or not item_bases:
        raise ValueError('Catalog extraction produced an empty section')
    provenance = 'PathOfBuildingCommunity/PathOfBuilding-PoE2'
    if (source / 'manifest.xml').exists():
        number = ET.parse(source / 'manifest.xml').find('Version').get('number')
        provenance += f' v{number}'
    return {'tree_version': version, 'source': provenance,
            'base_aliases': aliases, 'gem_aliases': {k: v for k, v in gem_aliases.items() if k not in gems},
            'passives': nodes, 'gems': gems, 'slots': slots, 'classes': classes,
            'quest_rewards': quest_rewards, 'item_bases': sorted(item_bases),
            'base_implicits': base_implicits,
            'item_mods': extract_item_mods(source / 'Data'),
            'unique_bases': unique_bases,
            'uniques': extract_uniques(source / 'Data/Uniques')}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='Extrai mapa JSON dos dados locais do PoB2')
    p.add_argument('pob_directory')
    p.add_argument('--tree-version', required=True)
    p.add_argument('--previous-bases', help='Diretório Data/Bases da versão anterior')
    p.add_argument('-o', '--output', required=True)
    args = p.parse_args()
    Path(args.output).write_text(json.dumps(extract(args.pob_directory, args.tree_version, args.previous_bases), ensure_ascii=False, indent=2), encoding='utf-8')

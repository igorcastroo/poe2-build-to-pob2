"""Mobalytics/GGG .build -> one PoB2 XML and URL-safe zlib/Base64 code.

Python 3.10+, standard library only. Source data is kept verbatim in the report.
"""
import argparse
import base64
import glob
import hashlib
import json
import re
import sys
import zlib
from pathlib import Path
import xml.etree.ElementTree as ET
from maxroll import missing_jewels

def bundled_path(filename):
    """Locate a bundled resource when running from PyInstaller or source."""
    base = Path(getattr(sys, '_MEIPASS', Path(__file__).parent))
    return base / filename


CATALOGS = {
    path.stem.removeprefix('catalog-'): path
    for path in bundled_path('.').glob('catalog-*.json')
    if re.fullmatch(r'catalog-\d+_\d+', path.stem)
}
LATEST_VERSION = max(CATALOGS, key=lambda version: tuple(map(int, version.split('_'))))
DEFAULT_CATALOG = CATALOGS[LATEST_VERSION]
RUNE_NAMES = bundled_path('rune_names.json')
MAX_INPUT = 16 * 1024 * 1024


class ConversionError(ValueError):
    def __init__(self, message, report=None):
        super().__init__(message)
        self.report = report


def read_json(path):
    raw = Path(path).read_bytes()
    if len(raw) > MAX_INPUT:
        raise ValueError('Arquivo excede 16 MiB')
    return json.loads(raw.decode('utf-8-sig'))


def passive_map(data):
    if isinstance(data, dict) and 'passives' in data:
        data = data['passives']
    if isinstance(data, list):
        pairs = []
        for row in data:
            if not isinstance(row, dict) or 'Id' not in row or 'PassiveSkillsHash' not in row:
                raise ValueError('Mapa em lista exige Id e PassiveSkillsHash')
            pairs.append((row['Id'], row['PassiveSkillsHash']))
    elif isinstance(data, dict):
        pairs = list(data.items())
    else:
        raise ValueError('Formato de mapa JSON desconhecido')
    result = {}
    for key, value in pairs:
        if isinstance(value, dict):
            value = value.get('PassiveSkillsHash')
        if not isinstance(key, str) or not key or isinstance(value, bool) or not re.fullmatch(r'\d+', str(value)):
            raise ValueError(f'Mapeamento inválido: {key!r} -> {value!r}')
        number = int(value)
        if not 0 <= number < 65536:
            raise ValueError(f'Hash fora de 0..65535: {key}')
        if key in result and result[key] != number:
            raise ValueError(f'Mapeamento ambíguo: {key}')
        result[key] = number
    if not result:
        raise ValueError('Mapa de passivas vazio')
    return result


def stage_key(name):
    text = name.casefold()
    m = re.search(r'\b(?:act|ato)\s*(\d+)\b', text)
    if m:
        rank = int(m[1]) * 10
    elif re.search(r'\binterlud', text):
        m = re.search(r'interlud\w*\s*(\d+)', text)
        rank = 50 + (int(m[1]) if m else 0)
    else:
        rank = next((r for token, r in [('early', 100), ('mid', 110), ('late', 120),
                                      ('high', 130), ('mirror', 140)] if re.search(r'\b' + token + r'\b', text)), 1000)
    natural = tuple((0, int(s)) if s.isdigit() else (1, s) for s in re.split(r'(\d+)', text))
    return rank, natural


def entry(value):
    if isinstance(value, str) and value:
        return {'id': value}
    if isinstance(value, dict) and isinstance(value.get('id'), str) and value['id']:
        return value
    raise ValueError('Entrada precisa de id textual não vazio')


def validate_source(data):
    if not isinstance(data, dict):
        raise ValueError('A raiz precisa ser um objeto JSON')
    for key in ('name', 'description', 'notes', 'ascendancy', 'author', 'link', 'class', 'tree_version'):
        if key in data and not isinstance(data[key], str):
            raise ValueError(f'{key} precisa ser texto')
    for key in ('passives', 'skills', 'inventory_slots', 'jewels'):
        if key in data and not isinstance(data[key], list):
            raise ValueError(f'{key} precisa ser uma lista')
    metadata = data.get('poe2_build_to_pob2')
    if isinstance(metadata, dict) and 'jewels' in metadata and not isinstance(metadata['jewels'], list):
        raise ValueError('poe2_build_to_pob2.jewels precisa ser uma lista')
    if isinstance(metadata, dict) and 'runes' in metadata and not isinstance(metadata['runes'], list):
        raise ValueError('poe2_build_to_pob2.runes precisa ser uma lista')
    if not any(data.get(k) for k in ('passives', 'skills', 'inventory_slots', 'jewels',
                                     'description', 'notes')) and not source_jewels(data):
        raise ValueError('Build vazia ou sem conteúdo reconhecido')
    for p in data.get('passives', []):
        p = entry(p)
        if type(p.get('weapon_set', 0)) is not int or p.get('weapon_set', 0) not in (0, 1, 2, 3):
            raise ValueError('weapon_set precisa ser 0, 1, 2 ou 3')
    for skill in data.get('skills', []):
        skill = entry(skill)
        if not isinstance(skill.get('support_skills', []), list):
            raise ValueError('support_skills precisa ser uma lista')
        for support in skill.get('support_skills', []):
            entry(support)
    for item in data.get('inventory_slots', []):
        if not isinstance(item, dict) or not isinstance(item.get('inventory_id'), str):
            raise ValueError('Item precisa de inventory_id')
        for k in ('slot_x', 'slot_y'):
            if type(item.get(k, 0)) is not int or item.get(k, 0) < 0:
                raise ValueError(f'{k} inválido')
    for jewel in source_jewels(data):
        if not isinstance(jewel, dict) or type(jewel.get('node_id')) is not int \
                or not 0 <= jewel['node_id'] < 65536:
            raise ValueError('Jewel precisa de node_id entre 0 e 65535')
        slugs = jewel.get('modifier_slugs', [])
        if not isinstance(slugs, list) or not all(isinstance(value, str) and value for value in slugs):
            raise ValueError('modifier_slugs precisa ser uma lista de textos não vazios')
    for row in source_runes(data):
        if (not isinstance(row, dict) or not isinstance(row.get('inventory_id'), str)
                or not row['inventory_id'] or type(row.get('slot_x')) is not int
                or row['slot_x'] < 0 or not isinstance(row.get('rune_slugs'), list)
                or not row['rune_slugs'] or not all(isinstance(slug, str) and slug
                                                 for slug in row['rune_slugs'])):
            raise ValueError('Runa precisa de inventory_id, slot_x e rune_slugs validos')
    # Reject XML-invalid control characters anywhere, without silently deleting notes.
    def strings(obj):
        if isinstance(obj, str):
            if any(not (c in '\t\n\r' or 0x20 <= ord(c) <= 0xD7FF or 0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF) for c in obj):
                raise ValueError('Texto contém caracteres inválidos para XML 1.0')
        elif isinstance(obj, dict):
            for k, v in obj.items():
                strings(k)
                strings(v)
        elif isinstance(obj, list):
            for v in obj:
                strings(v)
    strings(data)


def _normal(value):
    """Compare public quest text without making a name-based stat guess."""
    return re.sub(r'[^a-z0-9]+', '', value.casefold())


def _same_area(left, right):
    return _normal(left).removeprefix('the') == _normal(right).removeprefix('the')


def _mobalytics_rewards(data):
    """Read the optional, locally-added Mobalytics guide metadata safely."""
    extra = data.get('poe2_build_to_pob2')
    rewards = extra.get('quest_rewards') if isinstance(extra, dict) else None
    if not isinstance(rewards, list):
        return []
    return [row for row in rewards if isinstance(row, dict)
            and isinstance(row.get('quest'), dict) and isinstance(row.get('reward'), dict)]


def source_jewels(data):
    """Read jewels from native or locally-added Mobalytics metadata."""
    jewels = data.get('jewels')
    extra = data.get('poe2_build_to_pob2')
    if jewels is None and isinstance(extra, dict):
        jewels = extra.get('jewels')
    return jewels if isinstance(jewels, list) else []


def source_runes(data):
    """Read optional Mobalytics equipment rune socket metadata."""
    extra = data.get('poe2_build_to_pob2')
    runes = extra.get('runes') if isinstance(extra, dict) else None
    return runes if isinstance(runes, list) else []


def item_with_runes(raw_text, names):
    """Add PoB2 augment sockets to an item while preserving existing item text."""
    lines = raw_text.splitlines()
    if any(line.startswith('Rune: ') for line in lines):
        return raw_text
    socket_index = next((i for i, line in enumerate(lines) if line.startswith('Sockets: ')), None)
    if socket_index is None:
        insertion = next((i + 1 for i, line in enumerate(lines) if line.startswith('Item Level: ')), None)
        if insertion is None:
            insertion = next((i for i, line in enumerate(lines) if line.startswith('Implicits: ')),
                             min(3, len(lines)))
        lines.insert(insertion, 'Sockets: ' + ' '.join('S' for _ in names))
        socket_index = insertion
    else:
        sockets = lines[socket_index].split(': ', 1)[1].split()
        if sum(socket == 'S' for socket in sockets) < len(names):
            sockets.extend('S' for _ in range(len(names) - sockets.count('S')))
            lines[socket_index] = 'Sockets: ' + ' '.join(sockets)
    lines[socket_index + 1:socket_index + 1] = [f'Rune: {name}' for name in names]
    return '\n'.join(lines) + ('\n' if raw_text.endswith('\n') else '')


def _reward_matches_pob(source, pob):
    quest, reward = source['quest'], source['reward']
    if not all(isinstance(quest.get(key), str) for key in ('slug', 'act', 'area', 'name')):
        return False
    if not all(isinstance(reward.get(key), str) for key in ('name', 'bakedDescription')):
        return False
    description = pob['Description']
    if description.startswith('Interlude'):
        number = description.rsplit(' ', 1)[-1]
        if not quest['slug'].casefold().startswith(f'p{number}-'):
            return False
    elif _normal(quest['act']) != _normal(description):
        return False
    if not _same_area(quest['area'], pob['Area']):
        return False
    names = [_normal(quest['name']), _normal(reward['name'])]
    info = _normal(pob['Info'])
    # The quest and reward labels may add titles (for example "... Shrine").
    if not any(name in info or info in name for name in names):
        return False
    modifiers = reward.get('modifiers')
    if not isinstance(modifiers, list) or not modifiers or not all(isinstance(value, str) for value in modifiers):
        return False
    actual = [_normal(value) for value in modifiers]
    if 'Stat' in pob:
        expected = [_normal(value) for value in pob['Stat'].splitlines() if value.strip()]
        return actual == expected
    for option in pob.get('Options', []):
        expected = [_normal(value) for value in option.splitlines() if value.strip()]
        if actual == expected:
            return option
    return False


def quest_config_inputs(stages, catalog, report):
    """Map explicit Mobalytics quest choices to the single PoB Config section."""
    reference = [row for row in catalog.get('quest_rewards', [])
                 if isinstance(row, dict) and row.get('useConfig')
                 and all(isinstance(row.get(key), str) for key in ('Description', 'Area', 'Info'))]
    per_stage, diagnostics = [], []
    for path, data in stages:
        selected, rejected = {}, []
        for source in _mobalytics_rewards(data):
            match = next((pob for pob in reference if _reward_matches_pob(source, pob)), None)
            label = f"{source['quest'].get('act', '?')}: {source['quest'].get('area', '?')}"
            if not match:
                rejected.append(label)
                continue
            name = 'quest' + match['Description'] + match['Area'] + match['Info']
            value = _reward_matches_pob(source, match)
            selected[name] = ('string', value) if isinstance(value, str) else ('boolean', 'true')
        if selected or rejected:
            diagnostics.append({'file': str(path), 'mapped': sorted(selected), 'not_mapped': rejected})
        per_stage.append(selected)
    nonempty = [values for values in per_stage if values]
    if nonempty and any(values != nonempty[0] for values in nonempty[1:]):
        raise ConversionError('Recompensas de missão conflitantes entre estágios; ajuste no PoB2 manualmente', report)
    report['quest_rewards'] = diagnostics
    return nonempty[0] if nonempty else {}


def resolve_class(data, catalog, fallback):
    class_name = data.get('class') or fallback
    asc = data.get('ascendancy', '')
    for cls in catalog['classes']:
        for i, a in enumerate(cls['ascendancies'], 1):
            if asc and asc in (a['internalId'], a['name']):
                if class_name and class_name.casefold() != cls['name'].casefold():
                    raise ValueError('Classe e ascendência incompatíveis')
                return cls, i, a
        if not asc and class_name and cls['name'].casefold() == class_name.casefold():
            return cls, 0, {'name': 'None', 'internalId': ''}
    raise ValueError(f'Classe/ascendência não identificada ({class_name!r}, {asc!r}); informe --class')


def guide_base_name(title):
    """Unwrap Maxroll display tags and attribute hints before exact matching."""
    while True:
        wrapper = re.fullmatch(r'<(?:b|m|s|i|rgb\([\d, ]+\))>\{(.+)\}', title)
        if not wrapper:
            break
        title = wrapper.group(1).strip()
    return re.sub(r'\s+\((?:Str|Dex|Int)(?:/(?:Str|Dex|Int))* Base\)$', '', title)


def suggestion_item_text(item, catalog):
    """Render Mobalytics equipment guidance as a safe, editable PoB2 item.

    A Build Planner export supplies a base/unique name and numbered modifier
    lines, rather than a complete PoB item copy. We only construct an item
    when its base is in the bundled PoB2 catalog. Unrolled priorities stay
    in the slot notes. PoB2 requires a rare name before the base, so the base is
    repeated as a technical name without adding a Mobalytics label.
    """
    unique = item.get('unique_name')
    if isinstance(unique, str) and unique.strip():
        return unique_item_text(unique.strip(), catalog)
    text = item.get('additional_text')
    if not isinstance(text, str):
        return None
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    base = guide_base_name(lines[0])
    base = catalog.get('base_aliases', {}).get(base, base)
    if base not in catalog.get('item_bases', ()):
        return None
    modifiers = []
    for line in lines[1:]:
        # Maxroll wraps numbered lists in <s>{...}. PoB treats a literal
        # '#' as a numeric substitution with no value and fails in applyRange.
        line = line.removeprefix('<s>{').removesuffix('}').strip()
        match = re.fullmatch(r'\d+\.\s+(.+)', line)
        if match and not any(char in line for char in '#{}<>'):
            modifiers.append(match.group(1))
    result = ['Rarity: RARE', base, base, '--------', 'Item Level: 1']
    implicit = catalog.get('base_implicits', {}).get(base)
    if implicit:
        implicit_lines = implicit.splitlines()
        result.extend(['--------', f'Implicits: {len(implicit_lines)}',
                       *(_midpoint_roll(line) for line in implicit_lines)])
    if modifiers:
        result.extend(['--------', *modifiers])
    return '\n'.join(result) + '\n'


def encode(xml):
    return base64.urlsafe_b64encode(zlib.compress(xml, 9)).decode('ascii')


def decode(code):
    code = ''.join(code.split())
    raw = base64.b64decode(code + '=' * (-len(code) % 4), altchars=b'-_', validate=True)
    d = zlib.decompressobj()
    xml = d.decompress(raw, MAX_INPUT + 1)
    if len(xml) > MAX_INPUT or not d.eof or d.unused_data or d.unconsumed_tail:
        raise ValueError('Código truncado, grande demais ou com dados extras')
    return xml


def validate_roundtrip(xml, code, expected_stages=None):
    if decode(code) != xml:
        raise ValueError('Round-trip não preservou o XML')
    root = ET.fromstring(xml)
    if root.tag != 'PathOfBuilding2':
        raise ValueError('Raiz XML inválida')
    specs, skills, items = [root.findall(p) for p in ('Tree/Spec', 'Skills/SkillSet', 'Items/ItemSet')]
    if not specs or len(specs) != len(skills) or len(specs) != len(items):
        raise ValueError('Quantidade de estágios inconsistente')
    if expected_stages is not None and len(specs) != expected_stages:
        raise ValueError('Quantidade de estágios inesperada')
    item_ids = {x.get('id') for x in root.findall('Items/Item')}
    if len(item_ids) != len(root.findall('Items/Item')):
        raise ValueError('IDs de item duplicados')
    config = root.find('Config')
    if config is None:
        raise ValueError('Config ausente')
    for item in config.findall('Input'):
        values = [key for key in ('boolean', 'string', 'number') if item.get(key) is not None]
        if not item.get('name') or len(values) != 1:
            raise ValueError('Input de Config inválido')
        if values == ['boolean'] and item.get('boolean') not in ('true', 'false'):
            raise ValueError('Boolean de Config inválido')
    for i, (tree, skill, item) in enumerate(zip(specs, skills, items), 1):
        if skill.get('id') != str(i) or item.get('id') != str(i):
            raise ValueError('IDs de conjuntos inconsistentes')
        if not tree.get('title') == skill.get('title') == item.get('title'):
            raise ValueError('Títulos de estágios inconsistentes')
        for slot in item.findall('Slot'):
            if slot.get('itemId') != '0' and slot.get('itemId') not in item_ids:
                raise ValueError('Referência a item inexistente')
        for socket in tree.findall('Sockets/Socket'):
            if not re.fullmatch(r'\d+', socket.get('nodeId', '')):
                raise ValueError('Socket de jewel sem nodeId válido')
            if socket.get('itemId') not in item_ids:
                raise ValueError('Socket de jewel referencia item inexistente')
    return root


def unique_item_text(name, catalog):
    """Use PoB's exact-name template, with explicit midpoint rolls."""
    raw = catalog.get('uniques', {}).get(name)
    if not raw:
        return None
    lines = raw.splitlines()
    variants = [line.removeprefix('Variant: ') for line in lines if line.startswith('Variant: ')]
    if 'Current' in variants and not any(line.startswith('Selected Variant:') for line in lines):
        lines.insert(3, f'Selected Variant: {variants.index("Current") + 1}')
    return '\n'.join(_midpoint_roll(line) for line in lines)


MOBALYTICS_JEWEL_BASES = {
    'emerald': 'Emerald',
    'jewel-fouruniquejewel12-heart-of-the-well': 'Diamond',
    'jewel-fouruniquejewel4-megalomaniac': 'Diamond',
    'jewel-fouruniquejewel18-megalomaniac': 'Diamond',
}

MOBALYTICS_SPECIAL_MODS = {
    'prefix-heart-of-the-well-20': '(5-10)% increased Stun Threshold',
    'prefix-heart-of-the-well-24': '(6-12)% increased Critical Damage Bonus',
    'prefix-heart-of-the-well-31': '(8-16)% increased Mana Cost Efficiency',
    'prefix-heart-of-the-well-55': 'Gain (7-13)% of Damage as Extra Chaos Damage',
    'prefix-heart-of-the-well-56': 'Gain (9-15)% of Damage as Extra Cold Damage',
    'prefix-heart-of-the-well-58': 'Gain (9-15)% of Damage as Extra Lightning Damage',
    'prefix-heart-of-the-well-70': 'Recover (1-2)% of maximum Mana on Kill',
}


def jewel_item_text(jewel, catalog):
    """Build PoB item text for an exported jewel and report unknown mod slugs."""
    raw = jewel.get('raw_text')
    if raw:
        return raw, []
    unique_name = jewel.get('unique_name')
    if isinstance(unique_name, str):
        known = unique_item_text(unique_name, catalog)
        if known:
            return known, []
    name = jewel.get('name')
    bases = set(catalog.get('item_bases', []))
    base = jewel.get('base')
    if not isinstance(base, str) or base not in bases:
        base = catalog.get('unique_bases', {}).get(unique_name)
    if not base and isinstance(name, str) and name in bases:
        base = name
    if not base:
        base = MOBALYTICS_JEWEL_BASES.get(jewel.get('jewel_slug'))
    if not base or base not in bases:
        return None, []
    modifiers = list(jewel.get('modifiers', []))
    unresolved = []
    for slug in jewel.get('modifier_slugs', []):
        mod = catalog.get('item_mods', {}).get(slug)
        if mod:
            modifiers.extend(mod['lines'])
        elif slug in MOBALYTICS_SPECIAL_MODS:
            modifiers.append(MOBALYTICS_SPECIAL_MODS[slug])
        else:
            unresolved.append(slug)
    rarity = 'UNIQUE' if unique_name else 'RARE'
    display_name = unique_name or ('Maxroll Jewel' if jewel.get('provider') == 'Maxroll' else 'Mobalytics Jewel')
    level = jewel.get('ilvl', 1)
    if type(level) is not int or not 1 <= level <= 100:
        level = 1
    lines = [f'Rarity: {rarity}', display_name, base, f'Item Level: {level}']
    lines.extend(_midpoint_roll(str(line)) for line in modifiers)
    return '\n'.join(lines), unresolved


def _midpoint_roll(line):
    """Ask PoB to use the midpoint for a catalog range with no supplied roll."""
    if (re.search(r'\(-?\d+(?:\.\d+)?--?\d+(?:\.\d+)?\)', line)
            and '{range:' not in line):
        return '{range:0.5}' + line
    return line


def convert(paths, catalog_path=None, map_path=None, tree_version=None,
            class_name=None, manual_order=False, allow_partial=False, title='Merged build', active_path=None,
            flatten_weapon_sets=False, fetch_jewels=True):
    candidates, skipped = [], []
    seen = set()
    for path in paths:
        path = Path(path).resolve()
        if path in seen:
            continue
        seen.add(path)
        try:
            data = read_json(path)
            validate_source(data)
            match = re.search(r'\[(\d+)\.(\d+)(?:\.\d+)?\]', path.stem)
            filename_version = '_'.join(match.groups()) if match else None
            declared = (data.get('tree_version') or '').replace('.', '_')
            candidates.append((path, data, declared, filename_version))
        except (OSError, ValueError, UnicodeError) as exc:
            skipped.append({'file': str(path), 'reason': str(exc)})

    if catalog_path is None:
        # Only explicit version information overrides the newest bundled tree.
        requested = tree_version or next((declared or filename_version
                                          for _, _, declared, filename_version in candidates
                                          if (declared or filename_version) in CATALOGS), None)
        catalog_path = CATALOGS.get(requested, DEFAULT_CATALOG)
    catalog = read_json(catalog_path)
    rune_names = catalog.get('runes') or read_json(RUNE_NAMES)
    version = tree_version or catalog['tree_version']
    if version != catalog['tree_version']:
        raise ConversionError('Versão da árvore difere do catálogo; gere um catálogo da versão desejada')
    mapping_data = read_json(map_path) if map_path else catalog
    if isinstance(mapping_data, dict) and mapping_data.get('tree_version', version) != version:
        raise ConversionError('Versão do mapa difere da árvore')
    mapping = passive_map(mapping_data)
    report = {'tree_version': version, 'catalog_source': catalog.get('source'),
              'catalog_commit': catalog.get('commit'), 'stages': [], 'skipped': skipped, 'warnings': []}
    stages = []
    for path, data, declared, filename_version in candidates:
        try:
            if declared and declared != version:
                raise ValueError('Versão explícita da build difere do catálogo')
            if filename_version and filename_version != version:
                raise ValueError('Versão no nome do arquivo difere do catálogo')
            stages.append((path, data))
        except ValueError as e:
            report['skipped'].append({'file': str(path), 'reason': str(e)})
    if not stages:
        raise ConversionError('Nenhuma build válida; nenhum PoB gerado', report)
    if not manual_order:
        stages.sort(key=lambda s: stage_key(s[0].stem))
    resolved = []
    try:
        # Ascendancy on later stages can identify the class of early stages.
        inferred = {resolve_class(d, catalog, class_name)[0]['name'] for _, d in stages if d.get('ascendancy') or d.get('class') or class_name}
        if len(inferred) > 1:
            raise ValueError('Arquivos de classes diferentes não podem formar uma única build')
        fallback = class_name or next(iter(inferred), None)
        resolved = [resolve_class(d, catalog, fallback) for _, d in stages]
    except ValueError as e:
        raise ConversionError(str(e), report) from e
    config_inputs = quest_config_inputs(stages, catalog, report)
    root = ET.Element('PathOfBuilding2')
    ET.SubElement(root, 'Build', {'targetVersion': '0_1', 'className': resolved[0][0]['name'],
                                'ascendClassName': resolved[0][2]['name'], 'viewMode': 'TREE'})
    tree = ET.SubElement(root, 'Tree', activeSpec='1')
    skills = ET.SubElement(root, 'Skills', activeSkillSet='1')
    items = ET.SubElement(root, 'Items', activeItemSet='1', useSecondWeaponSet='false')
    active_path = Path(active_path).resolve() if active_path else None
    active_index = 1
    notes = [title, 'Converted from .build files. Missing levels/quality remain unspecified; PoB applies its defaults.',
             'Inventory hints are notes, not rolled equipment. Original stage JSON follows for lossless reference.']
    titles = set()
    item_counter = 0
    unresolved = False
    development_gems = set()
    for index, ((path, data), (cls, asc_id, asc)) in enumerate(zip(stages, resolved), 1):
        if active_path and path == active_path:
            active_index = index
        stage_title = path.stem
        suffix = 1
        while stage_title in titles:
            suffix += 1
            stage_title = f'{path.stem} ({suffix})'
        titles.add(stage_title)
        stage = {'file': str(path), 'title': stage_title, 'source': data, 'unmapped_passives': [],
                 'unmapped_gems': [], 'unmapped_slots': [], 'unmapped_jewels': [],
                 'unmapped_runes': [], 'import_issues': [], 'warnings': []}
        report['stages'].append(stage)
        spec = ET.SubElement(tree, 'Spec', {'title': stage_title, 'treeVersion': version,
            'classId': str(cls['integerId']), 'classInternalId': str(cls['integerId']),
            'ascendClassId': str(asc_id), 'ascendancyInternalId': asc['internalId'],
            'secondaryAscendClassId': '0', 'masteryEffects': ''})
        # A Mobalytics export can include a passive once for the general tree
        # and again for one or both weapon sets.  Those are complementary
        # allocations in PoB2, not competing values for the same node.
        node_ids, weapons, node_notes = set(), {1: set(), 2: set(), 3: set()}, {}
        for p in data.get('passives', []):
            p = entry(p)
            node = mapping.get(p['id'])
            if node is None:
                stage['unmapped_passives'].append(p['id'])
                unresolved = True
                continue
            mode = p.get('weapon_set', 0)
            node_ids.add(node)
            if mode and not flatten_weapon_sets:
                weapons[mode].add(node)
            if p.get('additional_text'):
                node_notes.setdefault(node, []).append(str(p['additional_text']))
        spec.set('nodes', ','.join(map(str, sorted(node_ids))))
        if version != '0_5' and data.get('attribute_nodes'):
            by_attribute = {'str': [], 'dex': [], 'int': []}
            for row in data['attribute_nodes']:
                node = mapping.get(row.get('nodeSlug'))
                if node in node_ids and row.get('attribute') in by_attribute:
                    by_attribute[row['attribute']].append(str(node))
            ET.SubElement(ET.SubElement(spec, 'Overrides'), 'AttributeOverride',
                          {key + 'Nodes': ','.join(values) for key, values in by_attribute.items()})
        for mode, ids in weapons.items():
            if ids:
                ET.SubElement(spec, f'WeaponSet{mode}', nodes=','.join(map(str, sorted(ids))))
        if flatten_weapon_sets and any(entry(p).get('weapon_set', 0) for p in data.get('passives', [])):
            stage['warnings'].append('Weapon Set passives unified in the stage tree to match the Mobalytics guide view')
        if node_notes:
            n = ET.SubElement(spec, 'Notes')
            for node, texts in node_notes.items():
                ET.SubElement(n, 'Note', nodeId=str(node)).text = '\n'.join(texts)
        sockets = ET.SubElement(spec, 'Sockets')
        socket_nodes = set()
        jewels = source_jewels(data)
        stage['maxroll_jewels'] = []
        if fetch_jewels:
            empty = {mapping[entry(p)['id']] for p in data.get('passives', [])
                     if entry(p)['id'].startswith('jewel_slot') and entry(p)['id'] in mapping}
            empty.difference_update(j['node_id'] for j in jewels)
            try:
                stage['maxroll_jewels'] = missing_jewels(data, empty, catalog)
            except (ImportError, OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError):
                stage['warnings'].append('Maxroll: não foi possível recuperar as joias do guia.')
        for jewel in jewels + stage['maxroll_jewels']:
            node = jewel['node_id']
            label = jewel.get('name') or jewel.get('jewel_slug') or f'node {node}'
            if node in socket_nodes:
                raise ConversionError(f'{stage_title}: mais de uma jewel no socket {node}', report)
            socket_nodes.add(node)
            if node not in node_ids:
                stage['unmapped_jewels'].append({'node_id': node, 'jewel': label,
                                                  'reason': 'socket não alocado'})
                unresolved = True
                continue
            raw_text, unknown_mods = jewel_item_text(jewel, catalog)
            if not raw_text:
                stage['unmapped_jewels'].append({'node_id': node, 'jewel': label,
                                                  'reason': 'base da jewel desconhecida'})
                unresolved = True
                continue
            if not isinstance(raw_text, str) or not re.match(
                    r'^Rarity: (NORMAL|MAGIC|RARE|UNIQUE)\r?\n', raw_text, re.I):
                raise ConversionError(f'{stage_title}: raw_text de jewel inválido', report)
            item_counter += 1
            ET.SubElement(items, 'Item', id=str(item_counter)).text = raw_text
            ET.SubElement(sockets, 'Socket', nodeId=str(node), itemId=str(item_counter))
            if unknown_mods:
                stage['warnings'].append(
                    f'{label}: modificadores sem correspondência: {", ".join(unknown_mods)}')
        skillset = ET.SubElement(skills, 'SkillSet', id=str(index), title=stage_title)
        for raw in data.get('skills', []):
            skill = entry(raw)
            group = None
            for j, gem in enumerate([skill] + [entry(v) for v in skill.get('support_skills', [])]):
                gem_id = catalog.get('gem_aliases', {}).get(gem['id'], gem['id'])
                known = catalog['gems'].get(gem_id)
                if not known:
                    stage['unmapped_gems'].append(gem['id'])
                    stage['import_issues'].append({
                        'kind': 'support' if j else 'skill', 'id': gem['id'],
                        'skill': skill['id'], 'omitted_supports': [] if j else [
                            entry(v)['id'] for v in skill.get('support_skills', [])]})
                    unresolved = True
                    if j == 0:
                        break  # Never create a support-only group for an unknown main skill.
                    continue
                if group is None:
                    group = ET.SubElement(skillset, 'Skill', enabled='true', mainActiveSkill='1', label=known['nameSpec'])
                if gem_id in catalog.get('development_gem_ids', ()):
                    development_gems.add(known['nameSpec'])
                attrs = dict(known, gemId=gem_id, enabled='true', qualityId='Default')
                if gem.get('additional_text'):
                    attrs['note'] = str(gem['additional_text'])
                # .build's level_interval is character availability, NOT gem level.
                # PoB2 requires numeric level and quality attributes even for supports.
                # Mobalytics does not export them, so use minimum technical values.
                for field, low, high, default in (('level', 1, 40, 1), ('quality', 0, 100, 0)):
                    if field in gem:
                        val = gem[field]
                        if type(val) is not int or not low <= val <= high:
                            raise ConversionError(f'{stage_title}: {field} inválido em {gem["id"]}', report)
                    else:
                        val = default
                        if j == 0 and field == 'level':
                            stage['warnings'].append(f'{known["nameSpec"]}: nível não fornecido; definido como 1 para o XML do PoB2')
                    attrs[field] = str(val)
                ET.SubElement(group, 'Gem', attrs)
        itemset = ET.SubElement(items, 'ItemSet', id=str(index), title=stage_title, useSecondWeaponSet='false')
        slot_entries = {}
        runes_by_slot = {(row['inventory_id'], row['slot_x']): row['rune_slugs']
                         for row in source_runes(data)}
        attached_runes = set()
        for item in data.get('inventory_slots', []):
            key = f'{item["inventory_id"]}:{item.get("slot_x", 0)}'
            slot = catalog['slots'].get(key) if item.get('slot_y', 0) == 0 else None
            if not slot:
                stage['unmapped_slots'].append(key)
                stage['import_issues'].append({'kind': 'slot', 'id': key})
                unresolved = True
                continue
            rune_key = (item['inventory_id'], item.get('slot_x', 0))
            hint = '\n'.join(str(item[k]) for k in ('unique_name', 'additional_text') if item.get(k))
            if slot in slot_entries:
                previous = slot_entries[slot]
                if item.get('raw_text'):
                    raise ConversionError(f'{stage_title}: mais de um item no slot {slot}', report)
                previous.set('note', previous.get('note', '') + '\n' + hint)
                stage['warnings'].append(f'Sugestões alternativas de {slot} mantidas nas notas')
                continue
            slot_el = ET.SubElement(itemset, 'Slot', name=slot, itemId='0', note=hint)
            slot_entries[slot] = slot_el
            raw_text = item.get('raw_text')
            if not raw_text and isinstance(item.get('unique_name'), str):
                raw_text = unique_item_text(item['unique_name'], catalog)
                if raw_text:
                    stage['warnings'].append(f'{slot}: {item["unique_name"]} do catálogo PoB; rolls médios, não informados pela build')
                    slot_el.set('note', hint + '\nPoB catalog template; midpoint rolls, not supplied by the guide.')
            if not raw_text:
                raw_text = suggestion_item_text(item, catalog)
            if raw_text:
                if not isinstance(raw_text, str) or not re.match(r'^Rarity: (NORMAL|MAGIC|RARE|UNIQUE)\r?\n', raw_text, re.I):
                    raise ConversionError(f'{stage_title}: raw_text precisa ser texto de item PoB com Rarity', report)
                if rune_key in runes_by_slot:
                    attached_runes.add(rune_key)
                    names = []
                    for slug in runes_by_slot[rune_key]:
                        name = rune_names.get(slug)
                        if name:
                            names.append(name)
                        else:
                            stage['unmapped_runes'].append({'slot': slot, 'slug': slug,
                                                            'reason': 'runa desconhecida'})
                            stage['warnings'].append(f'{slot}: runa desconhecida: {slug}')
                    if names:
                        raw_text = item_with_runes(raw_text, names)
                item_counter += 1
                ET.SubElement(items, 'Item', id=str(item_counter)).text = raw_text
                slot_el.set('itemId', str(item_counter))
            else:
                stage['warnings'].append(f'{slot}: apenas sugestão; atributos não disponíveis')
        for key, slugs in runes_by_slot.items():
            if key not in attached_runes:
                for slug in slugs:
                    stage['unmapped_runes'].append({'slot': f'{key[0]}:{key[1]}', 'slug': slug,
                                                    'reason': 'item equipado indisponivel'})
                    stage['warnings'].append(f'{key[0]}: item indisponivel para a runa {slug}')
        for slot, element in slot_entries.items():
            if element.get('itemId') == '0':
                hint = element.get('note', '').strip().splitlines()
                stage['import_issues'].append({'kind': 'item', 'slot': slot,
                                               'id': guide_base_name(hint[0]) if hint else slot})
        stage['mapped_passives'] = len(node_ids)
        notes.extend(['', f'=== {stage_title} ===', json.dumps(data, ensure_ascii=False, indent=2)])
    tree.set('activeSpec', str(active_index))
    if development_gems:
        report['development_gems'] = sorted(development_gems)
        notes.append('These gems require PoB2 data newer than 0.25.0: ' + ', '.join(sorted(development_gems)))
    skills.set('activeSkillSet', str(active_index))
    items.set('activeItemSet', str(active_index))
    if report['skipped']:
        notes.extend(['', '=== Ignored files ===', json.dumps(report['skipped'], ensure_ascii=False, indent=2)])
    if unresolved:
        report['warnings'].append('Dados sem correspondência; consulte unmapped_* em cada estágio')
        if not allow_partial:
            raise ConversionError('Há IDs sem mapeamento. Corrija o mapa ou use --allow-partial explicitamente', report)
        notes.append('PARTIAL CONVERSION: unmapped IDs were omitted from active sets. See original JSON and report.')
    ET.SubElement(root, 'Notes').text = '\n'.join(notes)
    config = ET.SubElement(root, 'Config')
    for name, (kind, value) in sorted(config_inputs.items()):
        ET.SubElement(config, 'Input', name=name, **{kind: value})
    ET.indent(root)
    xml = ET.tostring(root, encoding='utf-8', xml_declaration=True)
    code = encode(xml)
    validate_roundtrip(xml, code, len(stages))
    report.update(roundtrip_ok=True, xml_sha256=hashlib.sha256(xml).hexdigest(), partial=unresolved)
    return xml, code, report


def write_outputs(prefix, xml, code, report, overwrite=False):
    prefix = Path(prefix)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    paths = [Path(str(prefix) + suffix) for suffix in ('.xml', '.txt', '.report.json')]
    if not overwrite:
        for path in paths:
            if path.exists():
                raise ConversionError(f'Saída já existe: {path}. Escolha outro nome')
    paths[0].write_bytes(xml)
    paths[1].write_text(code + '\n', encoding='ascii')
    paths[2].write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return paths

def main(argv=None):
    p = argparse.ArgumentParser(description='Vários .build -> um PoB2, sem dependências externas')
    p.add_argument('files', nargs='*', help='Arquivos, pastas ou padrões *.build')
    p.add_argument('-o', '--output', default='merged', help='Prefixo dos arquivos de saída')
    p.add_argument('--catalog')
    p.add_argument('--map', dest='map_path', help='Mapa JSON de passivas alternativo')
    p.add_argument('--tree-version', help='Deve coincidir com o catálogo, ex.: 0_5')
    p.add_argument('--class', dest='class_name', help='Classe para estágios sem ascendência, ex.: Monk')
    p.add_argument('--keep-order', action='store_true', help='Preservar ordem dos argumentos')
    p.add_argument('--allow-partial', action='store_true', help='Omitir IDs desconhecidos, mantendo relatório e notas')
    p.add_argument('--title', default='Merged build')
    p.add_argument('--gui', action='store_true')
    p.add_argument('--offline', action='store_true', help='Não consultar joias no Maxroll')
    p.add_argument('--validate', metavar='CODE_TXT', help='Validar código e estrutura XML, sem converter')
    args = p.parse_args(argv)
    if args.gui:
        from gui import launch
        launch(fetch_jewels=not args.offline)
        return 0
    try:
        if args.validate:
            code = Path(args.validate).read_text(encoding='ascii')
            validate_roundtrip(decode(code), code)
            print('Código, XML e referências de conjuntos válidos.')
            return 0
        paths = []
        for value in args.files:
            path = Path(value)
            paths.extend(sorted(path.glob('*.build')) if path.is_dir() else (glob.glob(value) or [value]))
        if not paths:
            p.error('Selecione arquivos .build ou use --gui')
        result = convert(paths, args.catalog, args.map_path, args.tree_version, args.class_name,
                         args.keep_order, args.allow_partial, args.title, fetch_jewels=not args.offline)
        for path in write_outputs(args.output, *result):
            print(path)
        print(f'{len(result[2]["stages"])} estágios; {len(result[2]["skipped"])} ignorados; round-trip OK.')
        return 0
    except (OSError, ValueError, KeyError, zlib.error) as e:
        print(f'Erro: {e}', file=sys.stderr)
        if isinstance(e, ConversionError) and e.report:
            # No output files on conversion failure; diagnostics remain available to CLI callers.
            print(json.dumps(e.report, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())

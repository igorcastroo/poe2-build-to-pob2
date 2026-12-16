"""Recover socketed jewels omitted by Maxroll's local game export."""
from functools import lru_cache
import json
import re


PLANNER = re.compile(r'https://maxroll\.gg/poe2/planner/([A-Za-z0-9_-]{4,64})/?')
BASES = {'JewelStr': 'Ruby', 'JewelDex': 'Emerald', 'JewelInt': 'Sapphire',
         'JewelDiamond': 'Diamond'}
ROLL = re.compile(r'\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)')


@lru_cache(maxsize=8)
def planner_profile(planner_id):
    from curl_cffi import requests
    try:
        response = requests.get('https://maxroll.gg/poe2/planner/' + planner_id,
                                timeout=8, allow_redirects=False)
    except requests.RequestsError as exc:
        raise ValueError('Maxroll indisponível') from exc
    if response.status_code != 200 or len(response.content) > 8 * 1024 * 1024:
        raise ValueError('Resposta inválida do Maxroll')
    payload = response.text.partition('"poe2-planner-by-id":')[2].lstrip()
    profile = json.JSONDecoder().raw_decode(payload)[0]['profile']
    if profile['id'] != planner_id or profile['game'] != 'poe2':
        raise ValueError('Guia incompatível')
    return profile['name'], json.loads(profile['data'])


def rolled_lines(lines, stats):
    # Multiple ranges may have a different order or scale in game data.
    # Keep those as catalog ranges instead of guessing which value goes where.
    if len(lines) == len(stats) == 1:
        value = next(iter(stats.values()))
        ranges = list(ROLL.finditer(lines[0]))
        if len(ranges) == 1 and type(value) in (int, float):
            low, high = map(float, ranges[0].groups())
            if low <= value <= high:
                return [ROLL.sub(str(value), lines[0])]
    return lines


def missing_jewels(data, nodes, catalog):
    match = PLANNER.fullmatch(data.get('link', ''))
    if not match or not nodes:
        return []
    name, planner = planner_profile(match[1])
    profiles = [p for p in planner['profiles']
                if data.get('name') == f"{name} - {p['name']}"
                and p.get('ascendancy') == data.get('ascendancy')]
    if len(profiles) != 1:
        raise ValueError('Perfil do Maxroll não identificado')
    tree = profiles[0]['passives']
    sockets = tree['variants'][tree['active']]['jewels']
    jewels = []
    for node in sorted(nodes):
        ref = sockets.get(str(node))
        if ref is None:
            continue
        item = planner['items'][str(ref)]
        if item['rarity'] == 'unique' and item.get('name') in catalog.get('uniques', {}):
            jewels.append({'node_id': node, 'unique_name': item['name']})
            continue
        base = BASES.get(item['base'].removeprefix('Metadata/Items/Jewels/'))
        if not base or item['rarity'] != 'rare':
            raise ValueError('Tipo de joia desconhecido')
        mods, unknown = [], []
        for slug, stats in item['mods']['explicit'].items():
            template = catalog.get('item_mods', {}).get(slug)
            if template:
                mods.extend(rolled_lines(template['lines'], stats))
            else:
                unknown.append(slug)
        level = item.get('ilvl')
        jewels.append({'node_id': node, 'base': base, 'modifiers': mods,
                       'modifier_slugs': unknown, 'provider': 'Maxroll',
                       'ilvl': level if type(level) is int and 1 <= level <= 100 else 1})
    return jewels

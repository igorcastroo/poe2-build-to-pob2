import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from converter import (convert, ConversionError, decode, encode, passive_map,
                       stage_key, validate_roundtrip, write_outputs, DEFAULT_CATALOG)
from catalog_tools import extract_base_implicits, extract_item_mods, extract_uniques


class ConverterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.catalog = json.loads(DEFAULT_CATALOG.read_text(encoding='utf-8'))
        self.passive = next(iter(self.catalog['passives']))
        self.gem = next(iter(self.catalog['gems']))

    def file(self, name, data):
        p = self.base / (name + '.build')
        p.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        return p

    def build(self, **kwargs):
        return dict(name='Test', ascendancy='Monk1', passives=[self.passive], **kwargs)

    def test_stages_and_roundtrip(self):
        files = [self.file(n, self.build(description='A & B <red>{ação}\nLinha 2')) for n in ['Mirror Tier', 'Act 2', 'Act 1']]
        xml, code, report = convert(files)
        root = validate_roundtrip(xml, code, 3)
        self.assertEqual(root.tag, 'PathOfBuilding2')
        self.assertEqual([s.get('title') for s in root.findall('Tree/Spec')], ['Act 1', 'Act 2', 'Mirror Tier'])
        self.assertIn('ação', root.find('Notes').text)
        self.assertEqual(decode(code.rstrip('=')), xml)
        self.assertTrue(report['roundtrip_ok'])

    def test_order(self):
        names = ['Mirror Tier', 'Late Endgame', 'High Budget', 'Mid Endgame', 'Interlude 3', 'Act 4', 'Early Endgame', 'Act 1', 'Interlude 1']
        self.assertEqual(sorted(names, key=stage_key), ['Act 1', 'Act 4', 'Interlude 1', 'Interlude 3', 'Early Endgame', 'Mid Endgame', 'Late Endgame', 'High Budget', 'Mirror Tier'])

    def test_manual_order_and_duplicate_inputs(self):
        a, b = [self.file(n, self.build()) for n in ['Act 2', 'Act 1']]
        _, _, report = convert([a, b, a], manual_order=True)
        self.assertEqual([s['title'] for s in report['stages']], ['Act 2', 'Act 1'])

    def test_active_path_selects_matching_stage_sets(self):
        act_1, act_2 = [self.file(name, self.build()) for name in ('Act 1', 'Act 2')]
        xml, code, _ = convert([act_1, act_2], active_path=act_2)
        root = validate_roundtrip(xml, code, 2)
        self.assertEqual(root.find('Tree').get('activeSpec'), '2')
        self.assertEqual(root.find('Skills').get('activeSkillSet'), '2')
        self.assertEqual(root.find('Items').get('activeItemSet'), '2')

    def test_empty_corrupt_and_bad_schema(self):
        good = self.file('Act 1', self.build())
        empty = self.file('Empty', {})
        bad = self.file('Wrong', {'passives': 'bad'})
        corrupt = self.base / 'corrupt.build'
        corrupt.write_text('{', encoding='utf-8')
        _, _, report = convert([good, empty, bad, corrupt])
        self.assertEqual(len(report['stages']), 1)
        self.assertEqual(len(report['skipped']), 3)
        with self.assertRaises(ConversionError):
            convert([empty, corrupt])

    def test_cyclone_renamed_weapon_and_modifiers(self):
        data = self.build(inventory_slots=[{'inventory_id': 'Weapon1', 'additional_text':
            'Keen Greatsword\n1. 40% increased Physical Damage\n2. Adds 1 to 4 Physical Damage'}])
        xml, code, report = convert([self.file('Cyclone', data)])
        root = validate_roundtrip(xml, code)
        slot = root.find('Items/ItemSet/Slot')
        self.assertEqual(slot.get('name'), 'Weapon 1')
        item = root.find(f"Items/Item[@id='{slot.get('itemId')}']")
        self.assertEqual(item.text.splitlines()[2], 'Arming Longsword')
        self.assertIn('40% increased Physical Damage\nAdds 1 to 4 Physical Damage', item.text)
        self.assertIn('Keen Greatsword', slot.get('note'))
        self.assertFalse(report['stages'][0]['import_issues'])

    def test_gem_metadata_keys_and_obsolete_game_ids_resolve_to_live_variants(self):
        prefix = 'Metadata/Items/Gems/'
        skill = {'id': prefix + 'SkillGemSwordEviscerate', 'level': 17, 'quality': 15,
                 'support_skills': [prefix + 'SkillGemRapidAttacksSupportTwo',
                                    {'id': prefix + 'SupportGemColdPenetration', 'level': 8, 'quality': 10}]}
        xml, code, _ = convert([self.file('Gems', self.build(skills=[skill]))])
        gems = validate_roundtrip(xml, code).findall('Skills/SkillSet/Skill/Gem')
        self.assertEqual([(g.get('gemId'), g.get('variantId')) for g in gems], [
            (prefix + 'SkillGemEviscerate', 'SwordEviscerate'),
            (prefix + 'SupportGemMartialTempoTwo', 'RapidAttacksSupportTwo'),
            (prefix + 'SupportGemElementalPenetration', 'ElementalPenetrationSupport')])
        self.assertEqual((gems[2].get('level'), gems[2].get('quality')), ('1', '10'))
        self.assertEqual((gems[0].get('level'), gems[0].get('quality')), ('17', '15'))

    def test_unknown_active_never_orphans_support_and_unknown_support_keeps_siblings(self):
        active = 'Metadata/Items/Gem/SkillGemExplosiveGrenade'
        support = 'Metadata/Items/Gems/SupportGemMobility'
        path = self.file('Grenade', self.build(skills=[
            {'id': 'UnknownSkill', 'support_skills': [support]},
            {'id': active, 'support_skills': ['UnknownSupport', support]}],
            inventory_slots=[{'inventory_id': 'Weapon1', 'additional_text': 'Unknown Crossbow'}]))
        with self.assertRaises(ConversionError):
            convert([path])
        xml, code, report = convert([path], allow_partial=True)
        groups = validate_roundtrip(xml, code).findall('Skills/SkillSet/Skill')
        self.assertEqual([[g.get('gemId') for g in group] for group in groups], [[active, support]])
        issues = report['stages'][0]['import_issues']
        self.assertEqual([row['kind'] for row in issues], ['skill', 'support', 'item'])
        self.assertEqual(issues[0]['omitted_supports'], [support])
        self.assertEqual(issues[1]['skill'], active)
        self.assertEqual(issues[2]['slot'], 'Weapon 1')

    def test_catalog_aliases_have_live_targets_and_do_not_shadow_current_ids(self):
        for aliases, live in [('gem_aliases', 'gems'), ('base_aliases', 'item_bases')]:
            keys = self.catalog[aliases]
            self.assertFalse(set(keys) & set(self.catalog[live]))
            self.assertFalse(set(keys.values()) - set(self.catalog[live]))

    def test_unmapped_is_strict(self):
        path = self.file('Act 1', {'passives': ['invented'], 'ascendancy': 'Monk1'})
        with self.assertRaises(ConversionError) as cm:
            convert([path])
        self.assertEqual(cm.exception.report['stages'][0]['unmapped_passives'], ['invented'])
        xml, code, report = convert([path], allow_partial=True)
        self.assertEqual(validate_roundtrip(xml, code).find('Tree/Spec').get('nodes'), '')
        self.assertTrue(report['partial'])

    def test_weapons_notes_and_gems(self):
        path = self.file('Act 1', {'ascendancy': 'Monk1',
            'passives': [{'id': self.passive, 'weapon_set': 2, 'additional_text': 'hello\nworld'}],
            'skills': [{'id': self.gem, 'level_interval': [20, 50], 'additional_text': 'gem note',
                        'support_skills': [self.gem]}]})
        xml, code, _ = convert([path])
        root = validate_roundtrip(xml, code)
        self.assertEqual(root.find('Tree/Spec/WeaponSet2').get('nodes'), str(self.catalog['passives'][self.passive]))
        self.assertEqual(root.find('Tree/Spec/Notes/Note').text, 'hello\nworld')
        gems = root.findall('Skills/SkillSet/Skill/Gem')
        self.assertEqual(len(gems), 2)
        self.assertEqual(gems[0].get('level'), '20')
        self.assertEqual(gems[0].get('quality'), '0')
        self.assertEqual(gems[0].get('qualityId'), 'Default')
        self.assertEqual(gems[1].get('level'), '1')
        self.assertEqual(gems[0].get('note'), 'gem note')

    def test_passive_can_be_general_and_in_both_weapon_sets(self):
        path = self.file('Act 1', {'ascendancy': 'Monk1', 'passives': [
            {'id': self.passive},
            {'id': self.passive, 'weapon_set': 1},
            {'id': self.passive, 'weapon_set': 2},
        ]})
        xml, code, _ = convert([path])
        root = validate_roundtrip(xml, code)
        node = str(self.catalog['passives'][self.passive])
        spec = root.find('Tree/Spec')
        self.assertEqual(spec.get('nodes'), node)
        self.assertEqual(spec.find('WeaponSet1').get('nodes'), node)
        self.assertEqual(spec.find('WeaponSet2').get('nodes'), node)

    def test_flatten_weapon_sets_keeps_all_nodes_in_the_main_tree(self):
        other = next(key for key, node in self.catalog['passives'].items()
                     if node != self.catalog['passives'][self.passive])
        path = self.file('Act 1', {'ascendancy': 'Monk1', 'passives': [
            {'id': self.passive}, {'id': other, 'weapon_set': 1},
        ]})
        xml, code, report = convert([path], flatten_weapon_sets=True)
        root = validate_roundtrip(xml, code)
        spec = root.find('Tree/Spec')
        expected = sorted((self.catalog['passives'][self.passive], self.catalog['passives'][other]))
        self.assertEqual(spec.get('nodes'), ','.join(map(str, expected)))
        self.assertIsNone(spec.find('WeaponSet1'))
        self.assertTrue(report['stages'][0]['warnings'])

    def test_inventory_hints_and_raw(self):
        raw = 'Rarity: NORMAL\nQuarterstaff\n'
        path = self.file('Act 1', self.build(inventory_slots=[
            {'inventory_id': 'Weapon1', 'raw_text': raw},
            {'inventory_id': 'Ring1', 'unique_name': 'Unknown Unique', 'additional_text': 'hint'},
            {'inventory_id': 'Flask1', 'slot_x': 1, 'additional_text': 'mana'}]))
        xml, code, report = convert([path])
        root = validate_roundtrip(xml, code)
        self.assertEqual(len(root.findall('Items/Item')), 1)
        self.assertEqual(root.find('Items/Item').text, raw)
        slots = {s.get('name'): s for s in root.findall('Items/ItemSet/Slot')}
        self.assertEqual(slots['Ring 1'].get('itemId'), '0')
        self.assertEqual(slots['Flask 2'].get('note'), 'mana')
        self.assertEqual(len(report['stages'][0]['warnings']), 2)

    def test_mobalytics_item_suggestions_create_editable_items(self):
        path = self.file('Act 1', self.build(inventory_slots=[
            {'inventory_id': 'Amulet1', 'additional_text': 'Gold Amulet\n1. +9% to all Elemental Resistances'},
            {'inventory_id': 'BodyArmour1', 'unique_name': 'Forgotten Warden'},
        ]))
        xml, code, _ = convert([path])
        root = validate_roundtrip(xml, code)
        items = root.findall('Items/Item')
        self.assertEqual(len(items), 2)
        self.assertIn('Rarity: RARE\nGold Amulet\nGold Amulet', items[0].text)
        self.assertIn('Implicits: 1\n{range:0.5}(12-20)% increased Rarity of Items found', items[0].text)
        self.assertIn('+9% to all Elemental Resistances', items[0].text)
        self.assertTrue(items[1].text.startswith('Rarity: UNIQUE\nForgotten Warden\nPrimal Markings\n'))
        self.assertIn('Spirit', items[1].text)
        self.assertTrue(all(slot.get('itemId') != '0' for slot in root.findall('Items/ItemSet/Slot')))

    def test_tattooed_runes_are_socketed_in_matching_equipment(self):
        data = self.build(inventory_slots=[
            {'inventory_id': 'BodyArmour1', 'additional_text': 'Dastard Armour'},
            {'inventory_id': 'Weapon2', 'raw_text': 'Rarity: NORMAL\nQuarterstaff\n'},
        ])
        data['poe2_build_to_pob2'] = {'runes': [
            {'inventory_id': 'BodyArmour1', 'slot_x': 0,
             'rune_slugs': ['soulcore-soulcorecrit', 'soulcore-soulcorecrit']},
            {'inventory_id': 'Weapon2', 'slot_x': 0,
             'rune_slugs': ['soulcore-runeenhanceperfect']},
        ]}
        xml, code, report = convert([self.file('Endgame', data)])
        root = validate_roundtrip(xml, code)
        items = {slot.get('name'): root.find(f'Items/Item[@id="{slot.get("itemId")}"]').text
                 for slot in root.findall('Items/ItemSet/Slot')}
        self.assertIn('Sockets: S S\nRune: Soul Core of Ticaba\nRune: Soul Core of Ticaba',
                      items['Body Armour'])
        self.assertIn('Sockets: S\nRune: Perfect Iron Rune', items['Weapon 1 Swap'])
        self.assertEqual(report['stages'][0]['unmapped_runes'], [])

    def test_unknown_tattooed_rune_is_reported(self):
        data = self.build(inventory_slots=[
            {'inventory_id': 'Boots1', 'additional_text': 'Vaal Greaves'}])
        data['poe2_build_to_pob2'] = {'runes': [
            {'inventory_id': 'Boots1', 'slot_x': 0,
             'rune_slugs': ['soulcore-not-in-catalog']}]}
        _, _, report = convert([self.file('Endgame', data)])
        self.assertEqual(report['stages'][0]['unmapped_runes'][0]['slug'],
                         'soulcore-not-in-catalog')

    def test_maxroll_recovers_only_the_missing_allocated_jewel(self):
        link = 'https://maxroll.gg/poe2/planner/test1234'
        data = {'name': 'Guide - Variant', 'link': link, 'ascendancy': 'Duelist1',
                'passives': ['jewel_slot1986']}
        path = self.file('Guide', data)
        tree = {'active': 0, 'variants': [{'jewels': {'11753': 132, '9999': 133}}]}
        planner = {'profiles': [{'name': 'Variant', 'ascendancy': 'Duelist1', 'passives': tree}],
                   'items': {'132': {'rarity': 'rare', 'ilvl': 100, 'base': 'Metadata/Items/Jewels/JewelStr',
                                     'mods': {'explicit': {'JewelArmour': {'armour': 18}}}}}}
        with patch('maxroll.planner_profile', return_value=('Guide', planner)) as fetch:
            xml, code, report = convert([path])
            fetch.assert_called_once_with('test1234')
            root = validate_roundtrip(xml, code)
            self.assertEqual(root.find('Tree/Spec/Sockets/Socket').attrib, {'nodeId': '11753', 'itemId': '1'})
            self.assertIn('Ruby\nItem Level: 100\n18% increased Armour', root.find('Items/Item').text)
            fetch.reset_mock()
            data['jewels'] = report['stages'][0]['maxroll_jewels']
            convert([self.file('Embedded', data)])
            convert([path], fetch_jewels=False)
            fetch.assert_not_called()
            fetch.side_effect = ValueError('offline')
            self.assertIn('Maxroll', convert([path])[2]['stages'][0]['warnings'][0])

    def test_maxroll_equipment_labels_and_weapon_sets(self):
        bases = {'Helm1': 'Imperial Greathelm', 'Gloves1': 'Massive Mitts',
                 'BodyArmour1': 'Warlord Cuirass', 'Boots1': 'Tasalian Greaves'}
        slots = [{'inventory_id': slot, 'additional_text':
                  '<rgb(200, 103, 110)>{<b>{<m>{' + base + ' (Str Base)}}}\n1. # to maximum Life'}
                 for slot, base in bases.items()]
        for hand in ('Weapon', 'Offhand'):
            slots.append({'inventory_id': hand + '1', 'additional_text': 'Greatsword (Str/Dex Base)'})
            slots.append({'inventory_id': hand + '2', 'unique_name': 'Greentusk'})
        path = self.file('Eviscerate', {'ascendancy': 'Duelist1', 'inventory_slots': slots})
        xml, code, _ = convert([path])
        root = validate_roundtrip(xml, code)
        items = {i.get('id'): i.text for i in root.findall('Items/Item')}
        equipped = {slot.get('name'): items[slot.get('itemId')] for slot in root.findall('Items/ItemSet/Slot')}
        self.assertEqual(len(items), 8)
        for slot, base in bases.items():
            self.assertEqual(equipped[self.catalog['slots'][slot + ':0']].splitlines()[2], base)
        for hand in ('Weapon 1', 'Weapon 2'):
            self.assertIn('\nGreatsword\n', equipped[hand])
            self.assertIn('Greentusk\nSanctuary Sword\nImplicits: 2', equipped[hand + ' Swap'])
        self.assertNotIn('#', ''.join(items.values()))

    def test_unrolled_stat_priorities_stay_in_notes(self):
        hint = ('Plate Belt\n<b>{<m>{Stat Priority}}\n<s>{1. +18 to Armour\n'
                '2. # to maximum Life\n3. #% to Fire Resistance\n4. +9% to Cold Resistance}')
        path = self.file('Eviscerate', self.build(inventory_slots=[
            {'inventory_id': 'Belt1', 'additional_text': hint}]))
        xml, code, _ = convert([path])
        root = validate_roundtrip(xml, code)
        item = root.find('Items/Item').text
        self.assertNotIn('#', item)
        self.assertIn('+18 to Armour\n+9% to Cold Resistance\n', item)
        self.assertEqual(root.find('Items/ItemSet/Slot').get('note'), hint)

    def test_prismatic_ring_includes_catalog_base_implicit(self):
        path = self.file('Act 1', self.build(inventory_slots=[
            {'inventory_id': 'Ring1', 'additional_text': 'Prismatic Ring'},
        ]))
        xml, code, _ = convert([path])
        item = validate_roundtrip(xml, code).find('Items/Item')
        self.assertIn('Implicits: 1\n{range:0.5}+(7-10)% to all Elemental Resistances', item.text)

    def test_unique_name_equips_complete_current_template(self):
        path = self.file('Interludes', self.build(inventory_slots=[
            {'inventory_id': 'Gloves1', 'unique_name': 'Lochtonial Caress'}]))
        xml, code, report = convert([path])
        root = validate_roundtrip(xml, code)
        item = root.find('Items/Item')
        self.assertIsNotNone(item)
        self.assertEqual(root.find('Items/ItemSet/Slot').get('itemId'), item.get('id'))
        for text in ('Rarity: UNIQUE\nLochtonial Caress\nTempered Mitts',
                     'Selected Variant: 2', '{variant:2}+(15-25) to Armour',
                     '{range:0.5}+(40-60) to maximum Life',
                     'Share Charges with Allies in your Presence'):
            self.assertIn(text, item.text)
        self.assertIn('rolls médios', report['stages'][0]['warnings'][0])

    def test_unique_raw_text_takes_precedence(self):
        raw = 'Rarity: UNIQUE\nLochtonial Caress\nTempered Mitts\n+43 to maximum Life'
        path = self.file('Interludes', self.build(inventory_slots=[
            {'inventory_id': 'Gloves1', 'unique_name': 'Lochtonial Caress', 'raw_text': raw}]))
        xml, code, _ = convert([path])
        self.assertEqual(validate_roundtrip(xml, code).find('Items/Item').text, raw)

    def test_unique_extraction_ignores_comments_and_ambiguous_names(self):
        (self.base / 'items.lua').write_text(
            '--[[\nDisabled\nBase\n]]\nreturn {[[\nKnown\nBase\n+(10-20) to maximum Life\n]],'
            '[[\nAmbiguous\nBase A\n]],[[\nAmbiguous\nBase B\n]]}', encoding='utf-8')
        self.assertEqual(extract_uniques(self.base),
                         {'Known': 'Rarity: UNIQUE\nKnown\nBase\n+(10-20) to maximum Life'})

    def test_installed_item_base_uses_display_name(self):
        (self.base / 'bases.lua').write_text(
            'itemBases["Metadata/Items/Test"] = {\n name = "Test Base",\n implicit = "+10 to Life",\n}\n',
            encoding='utf-8')
        self.assertEqual(extract_base_implicits(self.base), {'Test Base': '+10 to Life'})

    def test_base_implicit_extraction_ignores_ambiguous_names(self):
        (self.base / 'bases.lua').write_text(
            'itemBases["Known"] = {\n implicit = "+(7-10)% to all Elemental Resistances",\n}\n'
            'itemBases["Multiple"] = {\n implicit = "+1 Prefix\\n-1 Suffix",\n}\n'
            'itemBases["Ambiguous"] = {\n implicit = "+1 to Strength",\n}\n'
            'itemBases["Ambiguous"] = {\n implicit = "+1 to Dexterity",\n}\n', encoding='utf-8')
        self.assertEqual(extract_base_implicits(self.base), {
            'Known': '+(7-10)% to all Elemental Resistances',
            'Multiple': '+1 Prefix\n-1 Suffix',
        })

    def test_item_modifier_extraction(self):
        (self.base / 'ModJewel.lua').write_text(
            '["JewelEnergyShield"] = { type = "Prefix", affix = "Shimmering", '
            '"(10-20)% increased maximum Energy Shield", statOrder = { 1 } },\n',
            encoding='utf-8')
        self.assertEqual(extract_item_mods(self.base)['JewelEnergyShield'], {
            'type': 'Prefix', 'affix': 'Shimmering',
            'lines': ['(10-20)% increased maximum Energy Shield'],
        })

    def test_jewel_is_attached_to_its_tree_socket(self):
        passive = next(key for key in self.catalog['passives'] if key.startswith('jewel_slot'))
        node = self.catalog['passives'][passive]
        data = {'name': 'Test', 'ascendancy': 'Monk1', 'passives': [passive],
                'poe2_build_to_pob2': {'jewels': [{
                    'node_id': node, 'name': 'Sapphire', 'jewel_slug': 'jewel-jewelint',
                    'modifier_slugs': ['JewelEnergyShield'],
                }]}}
        xml, code, report = convert([self.file('Endgame', data)])
        root = validate_roundtrip(xml, code)
        socket = root.find('Tree/Spec/Sockets/Socket')
        item = root.find(f'Items/Item[@id="{socket.get("itemId")}"]')
        self.assertEqual(socket.get('nodeId'), str(node))
        self.assertIn('Rarity: RARE\nMobalytics Jewel\nSapphire', item.text)
        self.assertIn('{range:0.5}(12-18)% increased maximum Energy Shield', item.text)
        self.assertEqual(report['stages'][0]['unmapped_jewels'], [])

    def test_jewel_requires_an_allocated_socket(self):
        path = self.file('Endgame', self.build(jewels=[{
            'node_id': 32763, 'name': 'Sapphire', 'modifier_slugs': [],
        }]))
        with self.assertRaises(ConversionError) as raised:
            convert([path])
        self.assertEqual(raised.exception.report['stages'][0]['unmapped_jewels'][0]['node_id'], 32763)

    def test_heart_of_the_well_keeps_selected_mobalytics_modifiers(self):
        passive = next(key for key, node in self.catalog['passives'].items() if node == 21984)
        data = {'name': 'Test', 'ascendancy': 'Monk1', 'passives': [passive],
                'poe2_build_to_pob2': {'jewels': [{
                    'node_id': 21984,
                    'name': 'Heart of the Well',
                    'unique_name': 'Heart of the Well',
                    'jewel_slug': 'jewel-fouruniquejewel12-heart-of-the-well',
                    'modifier_slugs': [
                        'prefix-heart-of-the-well-55',
                        'prefix-heart-of-the-well-56',
                        'prefix-heart-of-the-well-70',
                        'prefix-heart-of-the-well-24',
                    ],
                }]}}
        xml, code, report = convert([self.file('Mid Endgame', data)])
        item = validate_roundtrip(xml, code).find('Items/Item')
        for line in (
                '{range:0.5}Gain (7-13)% of Damage as Extra Chaos Damage',
                '{range:0.5}Gain (9-15)% of Damage as Extra Cold Damage',
                '{range:0.5}Recover (1-2)% of maximum Mana on Kill',
                '{range:0.5}(6-12)% increased Critical Damage Bonus'):
            self.assertIn(line, item.text)
        self.assertFalse(any('Heart of the Well' in warning
                             for warning in report['stages'][0]['warnings']))

    def test_older_catalog_without_uniques_keeps_notes(self):
        self.catalog.pop('uniques', None)
        catalog = self.base / 'catalog.json'
        catalog.write_text(json.dumps(self.catalog), encoding='utf-8')
        path = self.file('Interludes', self.build(inventory_slots=[
            {'inventory_id': 'Gloves1', 'unique_name': 'Lochtonial Caress'}]))
        xml, code, _ = convert([path], catalog_path=catalog)
        self.assertEqual(validate_roundtrip(xml, code).find('Items/ItemSet/Slot').get('itemId'), '0')

    def test_map_formats_and_conflicts(self):
        self.assertEqual(passive_map([{'Id': 'a', 'PassiveSkillsHash': 12}]), {'a': 12})
        self.assertEqual(passive_map({'a': {'PassiveSkillsHash': '12'}}), {'a': 12})
        for data in ({'a': True}, {'a': -1}, {'a': 65536}, {'a': 1.5}, {},
                     [{'Id': 'a', 'PassiveSkillsHash': 1}, {'Id': 'a', 'PassiveSkillsHash': 2}]):
            with self.assertRaises(ValueError):
                passive_map(data)

    def test_no_class_guess_and_mixed_classes(self):
        a = self.file('Act 1', {'passives': [self.passive]})
        with self.assertRaises(ConversionError):
            convert([a])
        b = self.file('Act 2', self.build())
        self.assertEqual(len(convert([a, b])[2]['stages']), 2)
        c = self.file('Act 3', {'passives': [self.passive], 'ascendancy': 'Warrior1'})
        with self.assertRaises(ConversionError):
            convert([b, c])

    def test_unknown_gem_and_slot(self):
        path = self.file('Act 1', self.build(skills=['unknown'], inventory_slots=[{'inventory_id': 'unknown'}]))
        with self.assertRaises(ConversionError):
            convert([path])
        xml, code, report = convert([path], allow_partial=True)
        self.assertIsNone(validate_roundtrip(xml, code).find('Skills/SkillSet/Skill'))
        self.assertEqual(report['stages'][0]['unmapped_slots'], ['unknown:0'])

    def test_xml_control_and_bom(self):
        bad = self.file('Bad', self.build(description='bad\x01'))
        with self.assertRaises(ConversionError):
            convert([bad])
        good = self.file('Good', self.build())
        good.write_bytes(b'\xef\xbb\xbf' + good.read_bytes())
        self.assertTrue(convert([good])[2]['roundtrip_ok'])

    def test_invalid_code_and_no_overwrite(self):
        with self.assertRaises(ValueError):
            decode('not-a-code!')
        result = convert([self.file('Act 1', self.build())])
        with self.assertRaises(ValueError):
            validate_roundtrip(result[0] + b' ', result[1])
        paths = write_outputs(self.base / 'merged', *result)
        self.assertTrue(all(p.exists() for p in paths))
        with self.assertRaises(ConversionError):
            write_outputs(self.base / 'merged', *result)
        overwritten = write_outputs(self.base / 'merged', *result, overwrite=True)
        self.assertEqual(overwritten, paths)
        self.assertEqual(overwritten[0].read_bytes(), result[0])

    def test_local_duelist_export_with_three_sets_and_charms(self):
        path = self.file('Eviscerate', {
            'ascendancy': 'Duelist1',
            'passives': [
                {'id': 'AscendancyDuelist1Style1Choice1Small2'},
                {'id': 'projectiles18', 'weapon_set': 3},
                {'id': 'node-32764', 'weapon_set': 2},
            ],
            'inventory_slots': [{'inventory_id': 'Trinket1', 'slot_x': x}
                                for x in (2, 3, 4)],
        })
        xml, code, report = convert([path])
        root = validate_roundtrip(xml, code, 1)
        self.assertEqual(report['tree_version'], '1_0')
        self.assertFalse(report['partial'])
        self.assertEqual(root.find('Tree/Spec/WeaponSet3').get('nodes'), '59915')
        self.assertEqual(root.find('Tree/Spec/WeaponSet2').get('nodes'), '32764')
        self.assertEqual({s.get('name') for s in root.findall('Items/ItemSet/Slot')},
                         {'Charm 1', 'Charm 2', 'Charm 3'})

    def test_invalid_fourth_set_is_rejected(self):
        path = self.file('invalid', {'ascendancy': 'Duelist1',
                                    'passives': [{'id': 'projectiles18', 'weapon_set': 4}]})
        with self.assertRaises(ConversionError) as caught:
            convert([path])
        self.assertIn('weapon_set', caught.exception.report['skipped'][0]['reason'])

    def test_unversioned_monk_uses_latest_and_legacy_remains_selectable(self):
        path = self.file('Monk', {'ascendancy': 'Monk1', 'description': 'test'})
        self.assertEqual(convert([path])[2]['tree_version'], '1_0')
        self.assertEqual(convert([path], tree_version='0_5')[2]['tree_version'], '0_5')
        legacy = self.file('Monk [0.5.5]', {'ascendancy': 'Monk1', 'description': 'test'})
        self.assertEqual(convert([legacy])[2]['tree_version'], '0_5')

    def test_wrong_version(self):
        with self.assertRaises(ConversionError):
            convert([self.file('Act 1', self.build())], tree_version='0_4')

    def test_explicit_mobalytics_quest_reward_becomes_config_input(self):
        rewards = [
            {'quest': {'slug': 'g1-2-mappincarrioncrone', 'name': 'Beira of the Rotten Pack',
                       'act': 'Act 1', 'area': 'Clearfell'},
             'reward': {'slug': 'g1-2-carrioncroneslain', 'name': 'Beira of the Rotten Pack',
                        'bakedDescription': '+10% to Cold Resistance',
                        'modifiers': ['+10% to Cold Resistance']}},
            {'quest': {'slug': 'g2-6-mappinmedallion', 'name': 'Medallion',
                       'act': 'Act 2', 'area': 'Valley of the Titans'},
             'reward': {'slug': 'g2-6-fragmentaltarrightactive', 'name': 'Medallion',
                        'bakedDescription': '30% increased Charm Effect Duration, +1 Charm Slot',
                        'modifiers': ['30% increased Charm Effect Duration', '+1 Charm Slot']}},
        ]
        path = self.file('Act 2', self.build(poe2_build_to_pob2={'quest_rewards': rewards}))
        xml, code, report = convert([path])
        root = validate_roundtrip(xml, code)
        inputs = {node.get('name'): node for node in root.findall('Config/Input')}
        self.assertEqual(inputs['questAct 1ClearfellBeira'].get('boolean'), 'true')
        self.assertEqual(inputs['questAct 2Valley of the TitansMedallion'].get('string'),
                         '30% increased Charm Effect Duration\n\t+1 Charm Slot')
        self.assertEqual(report['quest_rewards'][0]['mapped'], sorted(inputs))


if __name__ == '__main__':
    unittest.main()

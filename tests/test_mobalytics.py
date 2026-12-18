import unittest
from unittest.mock import patch, Mock

from converter import encode
from mobalytics import (_guide_tree_version, MobalyticsImportError, _document_id, _guide_jewels, _guide_runes, _guide_quest_rewards,
                        _active_variant_id, _covers_variant_skills, _pob2_code, _preloaded_state, _variant_ids, _variant_names, validate_guide_url)


class MobalyticsTests(unittest.TestCase):
    @patch("mobalytics._client")
    def test_removed_guide_retries_profile_with_original_query(self, client):
        from mobalytics import import_guide
        query = "?weaponSet=set2&tab=activeVariantId%2C4"
        old = "https://mobalytics.gg/poe-2/builds/cyclone-worldcutter-duelist-league-starter" + query
        profile = "https://mobalytics.gg/poe-2/profile/fgkorbyn21/builds/1-0-cyclone-worldcutter-duelist-league-starter-full-guide-breakdown-wip" + query
        get = client.return_value.get
        get.side_effect = [Mock(status_code=404), Mock(status_code=503)]
        with self.assertRaisesRegex(MobalyticsImportError, "503"):
            import_guide(old, ".")
        self.assertEqual([call.args[0] for call in get.call_args_list], [old, validate_guide_url(profile)])

    def test_guide_tree_defaults_to_latest_unless_tagged(self):
        self.assertEqual(_guide_tree_version([]), '1_0')
        self.assertEqual(_guide_tree_version([{'groupSlug': 'patch', 'slug': '0-5-5'}]), '0_5')

    def test_url_must_be_public_poe2_guide(self):
        url = 'https://mobalytics.gg/poe-2/builds/example-guide?foo=bar'
        self.assertEqual(validate_guide_url(url), url)
        for value in ('http://mobalytics.gg/poe-2/builds/a',
                      'https://example.com/poe-2/builds/a',
                      'https://mobalytics.gg/poe-2/guides/a',
                      'https://user@mobalytics.gg/poe-2/builds/a'):
            with self.assertRaises(MobalyticsImportError):
                validate_guide_url(value)

    def test_embedded_state_extracts_document_and_variants(self):
        state = {
            'guide': {
                'id': 'b1330f58-4226-4cd8-b374-b9e48285681b',
                'type': 'builds',
                'data': {'buildVariants': {'values': [{'id': 'act-1'}, {'id': 'endgame'}]}},
            },
        }
        html = '<script>window.__PRELOADED_STATE__=' + __import__('json').dumps(state) + ';</script>'
        parsed = _preloaded_state(html)
        self.assertEqual(_document_id(parsed), state['guide']['id'])
        self.assertEqual(_variant_ids(parsed), ['act-1', 'endgame'])

    def test_bad_state_is_rejected(self):
        with self.assertRaises(MobalyticsImportError):
            _preloaded_state('<script>window.__PRELOADED_STATE__={bad};</script>')

    def test_variant_names_come_from_tabs(self):
        html = '<div data-key="act-1"><span>Act 1</span></div>'
        self.assertEqual(_variant_names(html, {'act-1'}), {'act-1': 'Act 1'})

    def test_active_variant_id_comes_from_mobalytics_query_value(self):
        identifier = '1cf48bc7-7deb-494a-ba1d-814fda0b75f4'
        url = 'https://mobalytics.gg/poe-2/builds/example?socket=activeVariantId%2C' + identifier
        self.assertEqual(_active_variant_id(url), identifier)
        for slug in ('default-variant', '7'):
            self.assertEqual(_active_variant_id(url.replace(identifier, slug)), slug)

    def test_quest_rewards_keep_only_explicit_valid_choices(self):
        state = {'questRewards': {'quests': [
            {'quest': {'slug': 'g1-2', 'name': 'Beira', 'act': 'Act 1', 'area': 'Clearfell'},
             'reward': {'slug': 'reward', 'name': 'Beira', 'bakedDescription': '+10% to Cold Resistance',
                        'modifiers': ['+10% to Cold Resistance']}},
            {'quest': {'slug': 'bad'}, 'reward': {}},
        ]}}
        self.assertEqual(_guide_quest_rewards(state), [{
            'quest': {'slug': 'g1-2', 'name': 'Beira', 'act': 'Act 1', 'area': 'Clearfell'},
            'reward': {'slug': 'reward', 'name': 'Beira', 'bakedDescription': '+10% to Cold Resistance',
                       'modifiers': ['+10% to Cold Resistance']},
        }])

    def test_jewels_are_grouped_by_variant_and_socket(self):
        state = {
            'widget': {'data': {'buildVariants': {'values': [
                {'id': 'endgame', 'passiveTree': {'jewels': [{
                    'nodeSlug': 'node-32763', 'jewelSlug': 'jewel-jewelint',
                    'isUnique': False,
                    'prefixSlugs': ['IncreasedEnergyShieldPercent1', ''],
                    'suffixSlugs': ['JewelCriticalDamage'],
                }]}}
            ]}}},
            'richText': {'groupId': 'jewels', 'id': 'jewel-jewelint', 'label': 'Sapphire'},
        }
        self.assertEqual(_guide_jewels(state), {'endgame': [{
            'node_id': 32763, 'jewel_slug': 'jewel-jewelint',
            'modifier_slugs': ['IncreasedEnergyShieldPercent1', 'JewelCriticalDamage'],
            'name': 'Sapphire',
        }]})

    def test_tattooed_runes_follow_variant_and_equipment_slot(self):
        state = {'buildVariants': {'values': [
            {'id': 'early', 'equipment': {'body': {'runes': [
                {'slug': 'soulcore-soulcorecrit'}, {'slug': 'soulcore-soulcorecrit'}]},
                'mainHand': {'set1': {'runes': None}, 'set2': {'runes': [
                    {'slug': 'soulcore-runeenhanceperfect'}]}}}},
            {'id': 'late', 'equipment': {'boots': {'runes': [
                {'slug': 'soulcore-runespecial9'}]}}},
        ]}}
        self.assertEqual(_guide_runes(state), {
            'early': [
                {'inventory_id': 'BodyArmour1', 'slot_x': 0,
                 'rune_slugs': ['soulcore-soulcorecrit', 'soulcore-soulcorecrit']},
                {'inventory_id': 'Weapon2', 'slot_x': 0,
                 'rune_slugs': ['soulcore-runeenhanceperfect']},
            ],
            'late': [{'inventory_id': 'Boots1', 'slot_x': 0,
                      'rune_slugs': ['soulcore-runespecial9']}],
        })

    def test_embedded_code_must_cover_the_selected_planner_skills(self):
        code = encode(b'<PathOfBuilding2><Skills activeSkillSet="1"><SkillSet id="1"><Skill>'
                      b'<Gem nameSpec="Parry"/></Skill></SkillSet></Skills></PathOfBuilding2>')
        variants = [{"id": key, "skillGems": {"gems": [{"activeSkill": {"name": name}}]}}
                    for key, name in [("endgame", "Cyclone"), ("other", "Parry")]]
        state = {"buildVariants": {"values": variants}}
        self.assertFalse(_covers_variant_skills(code, state, None))
        self.assertTrue(_covers_variant_skills(code, state, "other"))
        self.assertTrue(_covers_variant_skills(code, {}, None))

    def test_valid_embedded_pob2_code_is_detected_before_build_export(self):
        # Published codes use valid PoB2 XML but need not follow the converter's
        # stricter stage/set structure.
        xml = b'<PathOfBuilding2><Build className="Mercenary"/></PathOfBuilding2>'
        code = encode(xml)
        self.assertEqual(_pob2_code({'pobCode': code}, '<article>ignored</article>'), code)
        self.assertIsNone(_pob2_code({'pobCode': 'not-a-code'}, '<article>not-a-code</article>'))


if __name__ == '__main__':
    unittest.main()

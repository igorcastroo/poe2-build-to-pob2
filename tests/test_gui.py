import unittest
import tkinter as tk
from pathlib import Path
from unittest.mock import patch
from converter import decode

from gui import App, TEXT


class GuiLocalizationTests(unittest.TestCase):
    def test_languages_have_the_same_interface_keys(self):
        self.assertEqual(set(TEXT["pt-BR"]), set(TEXT["en-US"]))

    def test_english_only_translates_visible_copy(self):
        self.assertNotEqual(TEXT["pt-BR"]["generate"], TEXT["en-US"]["generate"])


class GuiWorkflowTests(unittest.TestCase):
    def setUp(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        self.addCleanup(root.destroy)
        self.app = App(root)
        self.addCleanup(self.app.import_temp.cleanup)

    def test_stage_controls_and_language(self):
        app = self.app
        self.assertFalse(app.tools.winfo_manager())
        self.assertTrue(app.save_button.instate(['disabled']))
        app.files = ['Act 1.build', 'Act 2.build']
        app.refresh(1)
        app.set_locale('en-US')
        self.assertEqual(app.selection(), [1])
        app.move(-1)
        self.assertEqual(app.files[0], 'Act 2.build')
        self.assertTrue(app.save_button.instate(['!disabled']))
        app.remove()
        app.remove()
        self.assertEqual(app.files, [])
        self.assertEqual(app.placeholder.winfo_manager(), 'place')

    def test_add_and_reorder_copy_without_save_dialog(self):
        app = self.app
        paths = [Path(app.import_temp.name) / f'Act {n}.build' for n in (1, 2)]
        for path in paths:
            path.write_text('{"ascendancy":"Monk1","description":"test"}', encoding='utf-8')
        with patch('gui.filedialog.askopenfilenames', return_value=list(map(str, paths))), \
                patch('gui.filedialog.asksaveasfilename') as save, \
                patch.object(app.root, 'clipboard_clear'), \
                patch.object(app.root, 'clipboard_append') as clipboard:
            app.add()
            original = app.code
            clipboard.assert_called_once_with(original)
            self.assertIn(b'PathOfBuilding2', decode(original))
            app.move(1)
            self.assertIsNone(app.code)
            self.assertEqual(app.copy_button.winfo_manager(), 'pack')
            app.copy_button.invoke()
            self.assertNotEqual(original, app.code)
            clipboard.assert_called_with(app.code)
            save.assert_not_called()

    def test_details_identify_missing_equipment_and_gems_in_both_languages(self):
        app = self.app
        report = {'stages': [{'title': 'Act 2', 'import_issues': [
            {'kind': 'item', 'slot': 'Weapon 1', 'id': 'Unknown Sword'},
            {'kind': 'skill', 'id': 'Metadata/SkillGemTest', 'omitted_supports': ['SupportGemTest']},
            {'kind': 'support', 'id': 'SupportGemOther', 'skill': 'Metadata/SkillGemCyclone'},
        ]}]}
        for language in TEXT:
            app.set_locale(language)
            details = app.import_issues(report)
            for value in ('Act 2', 'Weapon 1', 'Unknown Sword', 'SkillGemTest',
                          'SupportGemTest', 'SkillGemCyclone', 'SupportGemOther'):
                self.assertIn(value, details)

    def test_direct_code_and_settings(self):
        app = self.app
        app.direct_build = ('xml', 'code', {})
        app.code = 'code'
        app.refresh()
        self.assertEqual(app.empty_title.cget('text'), app.t['ready'])
        self.assertTrue(app.save_button.instate(['!disabled']))
        app.cls.set('Monk')
        self.assertEqual(app.code, 'code')
        app.direct_build = None
        app.partial.set(False)
        self.assertIsNone(app.code)
        self.assertFalse(app.copy_button.winfo_manager())


if __name__ == "__main__":
    unittest.main()

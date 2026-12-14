"""Small native Tk interface; all conversion runs locally."""
from pathlib import Path
import json
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
from converter import DEFAULT_CATALOG, ConversionError, bundled_path, convert, write_outputs, stage_key
from mobalytics import MobalyticsImportError, decode_pob2_code, import_guide

TEXT = {
    'pt-BR': {
        'title': 'PoE2 Build to PoB2', 'stages': 'Estágios', 'empty': 'Adicione arquivos .build ou importe um guia acima.',
        'ready': 'Guia com código PoB2 pronto para salvar.', 'details': 'Detalhes', 'saved': 'Arquivos salvos. Código copiado.',
        'review': 'Confira os avisos em Detalhes.',
        'add': 'Adicionar arquivos', 'remove': 'Remover', 'up': '↑ Subir', 'down': '↓ Descer', 'sort': 'Ordenar estágios',
        'url': 'Link do guia Mobalytics', 'import_url': 'Importar guia',
        'url_needed': 'Cole um link público do guia Mobalytics.', 'import_error': 'Não foi possível importar o guia',
        'imported': '{stages} estágios importados de:\n{guide}\nArquivos temporários válidos foram adicionados à lista.\n{jewels} jewel(s), {runes} runa(s) e {rewards} escolha(s) de recompensa foram registradas.',
        'import_rejected': '\n\n{count} variante(s) rejeitada(s):\n{details}',
        'direct_pob': '{guide} já possui um código PoB2 válido. Ele foi usado diretamente; nenhum .build foi baixado ou convertido.',
        'direct_saved': 'Código PoB2 original salvo sem conversão.\n{paths}',
        'mapping': 'Mapa alternativo (opcional)', 'class': 'Classe (se não identificada)', 'choose': 'Selecionar',
        'partial': 'Permitir conversão parcial: omitir IDs desconhecidos e registrar no relatório', 'generate': 'Salvar PoB2…', 'copy': 'Copiar código',
        'files_title': 'Selecionar arquivos', 'files_needed': 'Adicione pelo menos um arquivo .build.', 'save_title': 'Salvar PoB2', 'save_name': 'merged.xml',
        'built': '{stages} estágios gerados. Round-trip validado.\n{skipped} arquivos ignorados; {warnings} observações; parcial: {partial}.\n{paths}\nNo PoB2: Import/Export Build → Import from Code.',
        'error_title': 'Não foi possível converter', 'copied': 'Código copiado. Cole no PoB2 → Import/Export Build → Import from Code.',
        'all_files': 'Todos', 'build_files': 'PoE2 builds', 'json_files': 'JSON',
    },
    'en-US': {
        'title': 'PoE2 Build to PoB2', 'stages': 'Stages', 'empty': 'Add .build files or import a guide above.',
        'ready': 'Guide with a PoB2 code ready to save.', 'details': 'Details', 'saved': 'Files saved. Code copied.',
        'review': 'See Details for warnings.',
        'url': 'Mobalytics guide URL', 'import_url': 'Import guide',
        'url_needed': 'Paste a public Mobalytics guide URL.', 'import_error': 'Could not import guide',
        'imported': '{stages} stages imported from:\n{guide}\nValidated temporary files were added to the list.\n{jewels} jewel(s), {runes} rune(s), and {rewards} quest reward choice(s) were recorded.',
        'import_rejected': '\n\n{count} rejected variant(s):\n{details}',
        'direct_pob': '{guide} already has a valid PoB2 code. It was used directly; no .build files were downloaded or converted.',
        'direct_saved': 'Original PoB2 code saved without conversion.\n{paths}',
        'add': 'Add files', 'remove': 'Remove', 'up': '↑ Move up', 'down': '↓ Move down', 'sort': 'Sort stages',
        'mapping': 'Alternate map (optional)', 'class': 'Class (when not detected)', 'choose': 'Browse',
        'partial': 'Allow partial conversion: omit unknown IDs and record them in the report', 'generate': 'Save PoB2…', 'copy': 'Copy code',
        'files_title': 'Select files', 'files_needed': 'Add at least one .build file.', 'save_title': 'Save PoB2', 'save_name': 'merged.xml',
        'built': '{stages} stages created. Round-trip validated.\n{skipped} files skipped; {warnings} notes; partial: {partial}.\n{paths}\nIn PoB2: Import/Export Build → Import from Code.',
        'error_title': 'Could not convert', 'copied': 'Code copied. Paste it in PoB2 → Import/Export Build → Import from Code.',
        'all_files': 'All files', 'build_files': 'PoE2 builds', 'json_files': 'JSON',
    },
}

TEXT['pt-BR']['advanced'] = 'Avançado'
TEXT['en-US']['advanced'] = 'Advanced'
TEXT['pt-BR']['conversion'] = 'Conversão'
TEXT['en-US']['conversion'] = 'Conversion'
TEXT['pt-BR']['development_gems'] = '\nEstas habilidades exigem dados do PoB2 mais recentes que a versão 0.25.0: '
TEXT['en-US']['development_gems'] = '\nThese skills require PoB2 data newer than version 0.25.0: '


class App:
    def __init__(self, root):
        self.root = root
        try:
            root.iconbitmap(default=str(bundled_path('assets/app-icon.ico')))
        except tk.TclError:
            pass
        root.geometry('770x545'); root.minsize(630, 460)
        self.files, self.code, self.direct_build, self.active_file = [], None, None, None
        self.mobalytics_import = False
        self.import_temp = tempfile.TemporaryDirectory(prefix='poe2-build-to-pob2-')
        self.locale = tk.StringVar(value='pt-BR')
        self.catalog = tk.StringVar(value=str(DEFAULT_CATALOG))
        self.mapping, self.cls = tk.StringVar(), tk.StringVar()
        # Normal imports finish even when a guide contains a newer ID; every
        # omitted value remains listed in the generated report.
        self.partial = tk.BooleanVar(value=True)
        self.guide_url = tk.StringVar()
        self.classes = [c['name'] for c in json.loads(DEFAULT_CATALOG.read_text(encoding='utf-8'))['classes']]
        self.details = ''
        self.has_warnings = False
        self.notice = tk.StringVar()
        self.build()
        for variable in (self.mapping, self.cls, self.partial):
            variable.trace_add('write', lambda *_: self.invalidate() if not self.direct_build else None)

    @property
    def t(self): return TEXT[self.locale.get()]

    def build(self):
        for child in self.root.winfo_children(): child.destroy()
        self.root.title(self.t['title'])
        frame = ttk.Frame(self.root, padding=(20, 16))
        frame.pack(fill='both', expand=True)
        header = ttk.Frame(frame)
        header.pack(fill='x', pady=(0, 14))
        ttk.Label(header, text='PoE2 Build to PoB2', font=('Segoe UI', 17, 'bold')).pack(side='left')
        languages = {'Português': 'pt-BR', 'English': 'en-US'}
        language = ttk.Combobox(header, values=list(languages), width=11, state='readonly')
        language.current(list(languages.values()).index(self.locale.get()))
        language.pack(side='right')
        language.bind('<<ComboboxSelected>>', lambda _: self.set_locale(languages[language.get()]))

        tabs = ttk.Notebook(frame)
        tabs.pack(fill='both', expand=True)
        conversion = ttk.Frame(tabs, padding=14)
        options = ttk.Frame(tabs, padding=14)
        tabs.add(conversion, text=self.t['conversion'])
        tabs.add(options, text=self.t['advanced'])
        options.columnconfigure(1, weight=1)

        ttk.Label(conversion, text=self.t['url']).pack(anchor='w')
        guide = ttk.Frame(conversion)
        guide.pack(fill='x', pady=(4, 14))
        entry = ttk.Entry(guide, textvariable=self.guide_url)
        entry.pack(side='left', fill='x', expand=True)
        entry.bind('<Return>', lambda _: self.import_url())
        ttk.Button(guide, text=self.t['import_url'], command=self.import_url).pack(side='right', padx=(8, 0))
        heading = ttk.Frame(conversion)
        heading.pack(fill='x', pady=(0, 5))
        ttk.Label(heading, text=self.t['stages'], font=('Segoe UI', 11, 'bold')).pack(side='left')
        ttk.Button(heading, text=self.t['add'], command=self.add).pack(side='right')
        panel = ttk.Frame(conversion)
        panel.pack(fill='both', expand=True)
        self.listbox = tk.Listbox(panel, height=4, exportselection=False, activestyle='dotbox',
                                  borderwidth=1, relief='solid', highlightthickness=0, font=('Segoe UI', 10))
        scroll = ttk.Scrollbar(panel, command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.listbox.pack(side='left', fill='both', expand=True)
        self.placeholder = tk.Label(panel, background=self.listbox.cget('background'), foreground='#535963')
        self.listbox.bind('<<ListboxSelect>>', lambda _: self.update_actions())
        self.listbox.bind('<Delete>', lambda _: self.remove())
        buttons = ttk.Frame(conversion)
        buttons.pack(fill='x', pady=(6, 0))
        self.stage_buttons = {}
        for key, callback in [('up', lambda: self.move(-1)), ('down', lambda: self.move(1)),
                              ('sort', self.sort), ('remove', self.remove)]:
            button = ttk.Button(buttons, text=self.t[key], command=callback)
            button.pack(side='right' if key == 'remove' else 'left', padx=(0, 4))
            self.stage_buttons[key] = button

        ttk.Label(options, text=self.t['mapping']).grid(row=0, column=0, sticky='w', padx=(0, 12), pady=4)
        ttk.Entry(options, textvariable=self.mapping).grid(row=0, column=1, sticky='ew')
        ttk.Button(options, text=self.t['choose'], command=lambda: self.select_json(self.mapping)).grid(row=0, column=2, padx=(8, 0))
        ttk.Label(options, text=self.t['class']).grid(row=1, column=0, sticky='w', pady=4)
        ttk.Combobox(options, textvariable=self.cls, values=[''] + self.classes).grid(row=1, column=1, sticky='ew')
        ttk.Checkbutton(options, text=self.t['partial'], variable=self.partial).grid(row=2, column=0, columnspan=3, sticky='w', pady=(8, 0))
        bar = ttk.Frame(frame)
        bar.pack(fill='x', pady=(12, 0))
        self.save_button = ttk.Button(bar, text=self.t['generate'], command=self.generate)
        self.save_button.pack(side='right')
        self.copy_button = ttk.Button(bar, text=self.t['copy'], command=self.copy)
        self.copy_button.pack(side='right', padx=6)
        self.detail_button = ttk.Button(bar, text=self.t['details'], command=self.show_details)
        self.detail_button.pack(side='left')
        ttk.Label(frame, textvariable=self.notice, wraplength=560).pack(anchor='w', pady=(5, 0))
        self.refresh()

    def set_locale(self, locale):
        self.locale.set(locale)
        self.build()
        if self.code:
            self.set_notice('copied')

    def show_details(self):
        window = tk.Toplevel(self.root)
        window.title(self.t['details'])
        window.transient(self.root)
        body = ScrolledText(window, width=74, height=16, wrap='word', padx=12, pady=12)
        body.pack(fill='both', expand=True)
        body.insert('1.0', self.details)
        body.configure(state='disabled')
        window.bind('<Escape>', lambda _: window.destroy())

    def invalidate(self):
        self.code = None
        self.details = ''
        self.has_warnings = False
        self.notice.set('')
        self.update_actions()

    def update_actions(self):
        selected = self.listbox.curselection()
        count = len(self.files)
        states = {'up': selected and selected[0] > 0, 'down': selected and selected[0] < count - 1,
                  'sort': count > 1, 'remove': selected}
        for key, enabled in states.items():
            self.stage_buttons[key].state(['!disabled' if enabled else 'disabled'])
        self.save_button.state(['!disabled' if count or self.direct_build else 'disabled'])
        self.copy_button.state(['!disabled' if self.code else 'disabled'])
        if self.details:
            self.detail_button.pack(side='left')
        else:
            self.detail_button.pack_forget()

    def refresh(self, selected=None):
        self.listbox.delete(0, 'end')
        for i, path in enumerate(self.files, 1):
            self.listbox.insert('end', f'{i:02d}   {Path(path).name}')
        if selected is not None:
            self.listbox.selection_set(selected)
            self.listbox.see(selected)
        if self.files:
            self.placeholder.place_forget()
        else:
            self.placeholder.configure(text=self.t['ready' if self.direct_build else 'empty'])
            self.placeholder.place(relx=0.5, rely=0.5, anchor='center')
        self.update_actions()

    def add(self):
        paths = filedialog.askopenfilenames(filetypes=[(self.t['build_files'], '*.build'), (self.t['all_files'], '*.*')])
        if paths:
            self.direct_build = None
            self.active_file = None
            self.mobalytics_import = False
            self.files.extend(path for path in paths if path not in self.files); self.sort()

    def import_url(self):
        url = self.guide_url.get().strip()
        if not url:
            messagebox.showinfo(self.t['import_error'], self.t['url_needed']); return
        self.root.configure(cursor='watch'); self.root.update_idletasks()
        try:
            result = import_guide(url, self.import_temp.name)
            if result.pob_code:
                xml = decode_pob2_code(result.pob_code)
                self.files.clear()
                self.mobalytics_import = False
                self.direct_build = (xml, result.pob_code, {
                    'source': {'provider': 'Mobalytics', 'guide_url': url, 'mode': 'direct_pob2_code'},
                    'roundtrip_ok': True, 'stages': [],
                })
                self.refresh()
                self.show_import_code(result.pob_code, self.t['direct_pob'].format(guide=result.guide_name))
                return
            self.direct_build = None
            current_catalog = bundled_path('catalog-1_0.json')
            if self.catalog.get() in (str(DEFAULT_CATALOG), str(current_catalog)):
                self.catalog.set(str(current_catalog if result.tree_version == '1_0' else DEFAULT_CATALOG))
            self.mobalytics_import = result.tree_version != '1_0'
            self.files.extend(str(path) for path in result.files if str(path) not in self.files)
            self.active_file = str(result.active_file) if result.active_file else None
            self.sort()
            generated = convert(self.files, catalog_path=self.catalog.get(), map_path=self.mapping.get() or None,
                                class_name=self.cls.get() or None, manual_order=True,
                                allow_partial=self.partial.get(), active_path=self.active_file,
                                flatten_weapon_sets=self.mobalytics_import)
            message = self.t['imported'].format(stages=len(result.files), guide=result.guide_name,
                                                rewards=result.quest_rewards, jewels=result.jewels,
                                                runes=result.runes)
            if result.rejected:
                message += self.t['import_rejected'].format(count=len(result.rejected), details='\n'.join(result.rejected))
            if generated[2].get('development_gems'):
                message += self.t['development_gems'] + ', '.join(generated[2]['development_gems'])
            self.show_import_code(generated[1], message, warnings=result.rejected or self.report_warnings(generated[2]))
        except (MobalyticsImportError, OSError, ValueError) as e:
            messagebox.showerror(self.t['import_error'], str(e))
        finally:
            self.root.configure(cursor='')

    def remove(self):
        if not self.listbox.curselection():
            return
        self.invalidate()
        for i in reversed(self.listbox.curselection()):
            removed = self.files.pop(i)
            if removed == self.active_file:
                self.active_file = None
        self.refresh()

    def move(self, direction):
        selected = self.listbox.curselection()
        if selected and 0 <= selected[0] + direction < len(self.files):
            self.invalidate()
            i, j = selected[0], selected[0] + direction; self.files[i], self.files[j] = self.files[j], self.files[i]; self.refresh(j)

    def sort(self):
        self.invalidate()
        self.files.sort(key=lambda p: stage_key(Path(p).stem))
        self.refresh()

    def select_json(self, variable):
        path = filedialog.askopenfilename(filetypes=[(self.t['json_files'], '*.json')])
        if path: variable.set(path)

    def generate(self):
        if not self.files and not self.direct_build:
            messagebox.showinfo(self.t['files_title'], self.t['files_needed']); return
        try:
            result = self.direct_build or convert(self.files, catalog_path=self.catalog.get(), map_path=self.mapping.get() or None, class_name=self.cls.get() or None, manual_order=True, allow_partial=self.partial.get(), active_path=self.active_file, flatten_weapon_sets=self.mobalytics_import)
            destination = filedialog.asksaveasfilename(title=self.t['save_title'], defaultextension='.xml', initialfile=self.t['save_name'], filetypes=[('PoB2 XML', '*.xml')])
            if not destination: return
            paths = write_outputs(str(Path(destination).with_suffix('')), *result, overwrite=True)
            if self.direct_build:
                self.show_import_code(result[1], self.t['direct_saved'].format(paths='\n'.join(str(p) for p in paths)), saved=True)
                return
            report = result[2]
            message = self.t['built'].format(stages=len(report['stages']), skipped=len(report['skipped']), warnings=sum(len(s['warnings']) for s in report['stages']), partial=report['partial'], paths='\n'.join(str(p) for p in paths))
            if report.get('development_gems'):
                message += self.t['development_gems'] + ', '.join(report['development_gems'])
            self.show_import_code(result[1], message, saved=True, warnings=self.report_warnings(report))
        except (OSError, ValueError, KeyError) as e:
            details = str(e)
            if isinstance(e, ConversionError) and e.report: details += '\n' + json.dumps(e.report, ensure_ascii=False, indent=2)
            self.details = details
            self.update_actions()
            messagebox.showerror(self.t['error_title'], str(e))

    @staticmethod
    def report_warnings(report):
        return (report.get('partial') or report.get('skipped') or report.get('development_gems')
                or any(stage.get('warnings') for stage in report['stages']))

    def set_notice(self, key):
        message = self.t[key]
        if self.has_warnings:
            message += ' ' + self.t['review']
        self.notice.set(message)

    def show_import_code(self, code, message, *, saved=False, warnings=False):
        self.code = code
        self.details = message
        self.has_warnings = bool(warnings)
        self.copy()
        if saved:
            self.set_notice('saved')
        self.update_actions()

    def copy(self):
        if self.code:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.code)
            self.set_notice('copied')


def launch():
    root = tk.Tk(); App(root); root.mainloop()


if __name__ == '__main__': launch()

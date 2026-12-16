"""Small native Tk interface; all conversion runs locally."""
from pathlib import Path
import json
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
from converter import DEFAULT_CATALOG, LATEST_VERSION, ConversionError, bundled_path, convert, write_outputs, stage_key
from mobalytics import MobalyticsImportError, decode_pob2_code, import_guide

TEXT = {
    'pt-BR': {
        'title': 'PoE2 Build to PoB2', 'stages': 'Estágios', 'empty': 'Abra uma build local',
        'hint': 'Selecione um ou mais arquivos .build para criar os estágios.',
        'direct_hint': 'O código foi copiado. Adicionar arquivos inicia outra build.',
        'tree': 'Árvore padrão  ·  {version}',
        'ready': 'Guia com código PoB2 pronto para salvar.', 'details': 'Detalhes', 'saved': 'Arquivos salvos. Código copiado.',
        'review': 'Confira os avisos em Detalhes.',
        'add': 'Adicionar arquivos', 'remove': 'Remover', 'up': '↑ Subir', 'down': '↓ Descer', 'sort': 'Ordenar estágios',
        'url': 'Link do guia Mobalytics', 'import_url': 'Importar guia', 'loading': 'Importando…',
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
        'title': 'PoE2 Build to PoB2', 'stages': 'Stages', 'empty': 'Open a local build',
        'hint': 'Select one or more .build files to create stages.',
        'direct_hint': 'Code copied. Adding files starts a new build.',
        'tree': 'Default tree  ·  {version}',
        'ready': 'Guide with a PoB2 code ready to save.', 'details': 'Details', 'saved': 'Files saved. Code copied.',
        'review': 'See Details for warnings.',
        'url': 'Mobalytics guide URL', 'import_url': 'Import guide', 'loading': 'Importing…',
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
TEXT['pt-BR']['maxroll'] = 'Buscar joias ausentes no Maxroll pelo link da build'
TEXT['en-US']['maxroll'] = 'Fetch missing jewels from the Maxroll link in the build'
TEXT['pt-BR']['jewels'] = 'Joias recuperadas do Maxroll'
TEXT['en-US']['jewels'] = 'Jewels recovered from Maxroll'
TEXT['pt-BR']['missing'] = 'Não importado'
TEXT['en-US']['missing'] = 'Not imported'
TEXT['pt-BR']['kinds'] = {'skill': 'Habilidade', 'support': 'Suporte', 'slot': 'Espaço', 'item': 'Item'}
TEXT['en-US']['kinds'] = {'skill': 'Skill', 'support': 'Support', 'slot': 'Slot', 'item': 'Item'}
BG, PANEL, SURFACE, HOVER = '#101319', '#191e26', '#282f3b', '#384354'
LINE, INK, MUTED, GOLD = '#333b49', '#f5f4f1', '#b0bbca', '#efc17c'
FONT = ('Segoe UI', 10)
TEXT['pt-BR']['development_gems'] = '\nEstas habilidades exigem dados do PoB2 mais recentes que a versão 0.25.0: '
TEXT['en-US']['development_gems'] = '\nThese skills require PoB2 data newer than version 0.25.0: '


class App:
    def __init__(self, root):
        self.root = root
        try:
            root.iconbitmap(default=str(bundled_path('assets/app-icon.ico')))
        except tk.TclError:
            pass
        root.geometry('840x620')
        root.minsize(690, 546)
        self.style()
        self.logo = tk.PhotoImage(data=bundled_path('assets/app-icon.png').read_bytes(), format='png').subsample(22)
        self.files, self.code, self.direct_build, self.active_file = [], None, None, None
        self.mobalytics_import = False
        self.import_temp = tempfile.TemporaryDirectory(prefix='poe2-build-to-pob2-')
        self.locale = tk.StringVar(value='pt-BR')
        self.mapping, self.cls = tk.StringVar(), tk.StringVar()
        # Normal imports finish even when a guide contains a newer ID; every
        # omitted value remains listed in the generated report.
        self.partial = tk.BooleanVar(value=True)
        self.fetch_jewels = tk.BooleanVar(value=True)
        self.guide_url = tk.StringVar()
        self.classes = [c['name'] for c in json.loads(DEFAULT_CATALOG.read_text(encoding='utf-8'))['classes']]
        self.details = ''
        self.has_warnings = False
        self.notice = tk.StringVar()
        self.build()
        for variable in (self.mapping, self.cls, self.partial, self.fetch_jewels):
            variable.trace_add('write', lambda *_: self.invalidate() if not self.direct_build else None)

    @property
    def t(self): return TEXT[self.locale.get()]

    def style(self):
        style = ttk.Style(self.root)
        style.theme_use('clam')
        self.root.configure(bg=BG)
        self.root.option_add('*TCombobox*Listbox.background', PANEL)
        self.root.option_add('*TCombobox*Listbox.foreground', INK)
        self.root.option_add('*TCombobox*Listbox.selectBackground', HOVER)
        style.configure('.', background=BG, foreground=INK, font=FONT,
                        bordercolor=LINE, lightcolor=BG, darkcolor=BG, focuscolor=GOLD)
        style.configure('TLabel', background=BG)
        style.configure('Muted.TLabel', foreground=MUTED)
        style.configure('Heading.TLabel', font=('Segoe UI', 11, 'bold'))
        for name, normal, hover, fg in [
                ('TButton', SURFACE, HOVER, INK),
                ('Primary.TButton', GOLD, '#ffdb9b', '#221b11'),
                ('Quiet.TButton', BG, SURFACE, MUTED),
                ('Remove.TButton', BG, '#442932', '#ffaaa3')]:
            style.configure(name, background=normal, foreground=fg, relief='flat',
                            borderwidth=1, padding=(13, 8), anchor='center', width=0,
                            font=('Segoe UI', 10, 'bold'), focuscolor=fg)
            colors = [('disabled', BG if normal == BG else SURFACE), ('active', hover), ('!active', normal)]
            style.map(name, background=colors, bordercolor=colors, lightcolor=colors,
                      darkcolor=colors, foreground=[('disabled', '#85909f'), ('!disabled', fg)])
        for name in ('TEntry', 'TCombobox'):
            style.configure(name, fieldbackground=PANEL, padding=(10, 8), arrowcolor=MUTED,
                            insertcolor=INK, lightcolor=PANEL, darkcolor=PANEL)
            style.map(name, fieldbackground=[('readonly', PANEL)], foreground=[('readonly', INK)],
                      background=[('active', HOVER), ('!active', PANEL)],
                      bordercolor=[('focus', GOLD), ('!focus', LINE)],
                      lightcolor=[('!disabled', PANEL)], darkcolor=[('!disabled', PANEL)])
        style.configure('Treeview', rowheight=40, fieldbackground=PANEL, background=PANEL,
                        borderwidth=0, font=FONT, lightcolor=PANEL, darkcolor=PANEL)
        style.map('Treeview', background=[('selected', '#423729')], foreground=[('selected', '#ffdb9b')])
        style.configure('Vertical.TScrollbar', background=HOVER, troughcolor=PANEL, arrowcolor=MUTED)
        style.map('TCheckbutton', background=[('active', BG)], indicatorbackground=[('selected', GOLD)])
        style.configure('TCheckbutton', indicatorbackground=PANEL, indicatorforeground=BG)

    def build(self, selected=None):
        self.root.title(self.t['title'])
        frame = ttk.Frame(self.root, padding=(26, 20))
        frame.pack(fill='both', expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(4, weight=1)
        header = ttk.Frame(frame)
        header.grid(row=0, column=0, sticky='ew')
        ttk.Label(header, image=self.logo).pack(side='left', padx=(0, 12))
        brand = ttk.Frame(header)
        brand.pack(side='left')
        ttk.Label(brand, text='Build2PoB2', font=('Segoe UI', 17, 'bold')).pack(anchor='w')
        ttk.Label(brand, text='PoE2  →  Path of Building 2', style='Muted.TLabel').pack(anchor='w')
        languages = {'Português': 'pt-BR', 'English': 'en-US'}
        language = ttk.Combobox(header, values=list(languages), width=10, state='readonly', font=FONT)
        language.current(list(languages.values()).index(self.locale.get()))
        language.pack(side='right')
        language.bind('<<ComboboxSelected>>', lambda _: self.set_locale(languages[language.get()]))
        ttk.Button(header, text='⚙  ' + self.t['advanced'], style='Quiet.TButton',
                   command=self.options).pack(side='right', padx=10)
        tk.Frame(frame, height=1, bg=LINE).grid(row=1, column=0, sticky='ew', pady=18)

        guide = ttk.Frame(frame)
        guide.grid(row=2, column=0, sticky='ew')
        guide.columnconfigure(0, weight=1)
        ttk.Label(guide, text=self.t['url'], style='Heading.TLabel').grid(row=0, column=0, sticky='w', pady=(0, 7))
        entry = ttk.Entry(guide, textvariable=self.guide_url, font=FONT)
        entry.grid(row=1, column=0, sticky='nsew')
        entry.bind('<Return>', lambda _: self.import_url())
        hint = tk.Label(entry, text='https://mobalytics.gg/poe-2/builds/…', bg=PANEL, fg='#909cad', font=FONT)
        hint.bind('<Button-1>', lambda _: entry.focus_set())

        def update_hint(event=None):
            if self.guide_url.get() or self.root.focus_get() == entry:
                hint.place_forget()
            else:
                hint.place(x=10, rely=.5, anchor='w')

        entry.bind('<FocusIn>', update_hint)
        entry.bind('<FocusOut>', update_hint)
        update_hint()
        self.import_button = ttk.Button(guide, text=self.t['import_url'], command=self.import_url)
        self.import_button.grid(row=1, column=1, sticky='ns', padx=(10, 0))
        heading = ttk.Frame(frame, height=42)
        heading.grid(row=3, column=0, sticky='ew', pady=(14, 6))
        heading.pack_propagate(False)
        ttk.Label(heading, text=self.t['stages'], style='Heading.TLabel').pack(side='left')
        self.count = ttk.Label(heading, foreground=GOLD, font=('Segoe UI', 10, 'bold'))
        self.count.pack(side='left', padx=8)
        self.add_button = ttk.Button(heading, text='＋  ' + self.t['add'], command=self.add)

        panel = tk.Frame(frame, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        panel.grid(row=4, column=0, sticky='nsew')
        self.listbox = ttk.Treeview(panel, columns=('index', 'file'), show='', height=2, selectmode='browse')
        self.listbox.column('index', width=58, anchor='center', stretch=False)
        self.listbox.column('file', width=200)
        scroll = ttk.Scrollbar(panel, command=self.listbox.yview)

        def scroll_range(first, last):
            scroll.set(first, last)
            if float(first) > 0 or float(last) < 1:
                scroll.pack(side='right', fill='y', before=self.listbox)
            else:
                scroll.pack_forget()

        self.listbox.configure(yscrollcommand=scroll_range)
        self.listbox.pack(side='left', fill='both', expand=True)
        self.listbox.bind('<<TreeviewSelect>>', lambda _: self.update_actions())
        self.listbox.bind('<Delete>', lambda _: self.remove())
        self.placeholder = tk.Frame(panel, bg=PANEL)
        center = tk.Frame(self.placeholder, bg=PANEL)
        center.place(relx=.5, rely=.5, anchor='center')
        self.illustration(center)
        self.empty_title = tk.Label(center, bg=PANEL, fg=INK, font=('Segoe UI', 13, 'bold'))
        self.empty_title.pack(pady=(5, 2))
        self.hint = tk.Label(center, bg=PANEL, fg=MUTED, font=FONT)
        self.hint.pack()
        self.browse = ttk.Button(center, style='Primary.TButton', text='＋  ' + self.t['add'], command=self.add)
        self.browse.pack(pady=(15, 0))

        self.tools = ttk.Frame(frame)
        self.tools.grid(row=5, column=0, sticky='ew', pady=(6, 0))
        self.stage_buttons = {}
        for key, callback in [('up', lambda: self.move(-1)), ('down', lambda: self.move(1)),
                              ('sort', self.sort), ('remove', self.remove)]:
            button = ttk.Button(self.tools, text=self.t[key], command=callback,
                                style='Remove.TButton' if key == 'remove' else 'Quiet.TButton')
            button.pack(side='right' if key == 'remove' else 'left', padx=(0, 4))
            self.stage_buttons[key] = button

        bar = ttk.Frame(frame)
        bar.grid(row=6, column=0, sticky='ew', pady=(16, 0))
        self.save_button = ttk.Button(bar, text=self.t['generate'], style='Primary.TButton', command=self.generate)
        self.save_button.pack(side='right')
        self.copy_button = ttk.Button(bar, text=self.t['copy'], command=self.copy)
        self.detail_button = ttk.Button(bar, text=self.t['details'], command=self.show_details)
        self.status = ttk.Label(bar, style='Muted.TLabel', textvariable=self.notice, wraplength=310)
        self.status.pack(side='left', fill='x', expand=True)
        self.status.bind('<Configure>', lambda e: self.status.configure(wraplength=max(100, e.width-8)))
        self.refresh(selected)

    def illustration(self, parent):
        art = tk.Canvas(parent, width=252, height=68, bg=PANEL, highlightthickness=0)
        art.pack()
        for side in (-1, 1):
            points = [(126 + side*x, y) for x, y in [(25, 34), (55, 34), (74, 15), (100, 15), (118, 33)]]
            art.create_line(points, fill='#766348', width=2)
            art.create_line(points[1], (126 + side*75, 54), (126 + side*91, 54), fill='#554b3c')
            for (x, y), radius in zip(points[1:] + [(126 + side*91, 54)], (5, 3, 4, 2, 3)):
                art.create_oval(x-radius, y-radius, x+radius, y+radius, fill='#362e25', outline=GOLD)
        for radius, color in [(31, '#574b38'), (26, GOLD)]:
            art.create_oval(126-radius, 34-radius, 126+radius, 34+radius, outline=color, fill='#292720')
        art.create_polygon(113, 25, 123, 25, 126, 29, 139, 29, 139, 43, 113, 43,
                           fill='', outline=GOLD, width=2)
        art.create_line(114, 32, 138, 32, fill=GOLD, width=2)

    def options(self):
        window = tk.Toplevel(self.root, bg=BG)
        window.transient(self.root)
        window.title(self.t['advanced'])
        options = ttk.Frame(window, padding=22)
        options.pack(fill='both', expand=True)
        options.columnconfigure(0, weight=1)
        ttk.Label(options, text=self.t['mapping']).grid(row=0, column=0, sticky='w')
        ttk.Entry(options, textvariable=self.mapping, font=FONT).grid(row=1, column=0, sticky='ew', pady=6)
        ttk.Button(options, text=self.t['choose'], command=lambda: self.select_json(self.mapping, window)).grid(row=1, column=1, padx=(8, 0))
        ttk.Label(options, text=self.t['class']).grid(row=2, column=0, sticky='w', pady=(10, 0))
        ttk.Combobox(options, textvariable=self.cls, values=[''] + self.classes, font=FONT).grid(row=3, column=0, sticky='ew', pady=6)
        ttk.Checkbutton(options, text=self.t['partial'], variable=self.partial).grid(row=4, column=0, columnspan=2, sticky='w', pady=12)
        ttk.Checkbutton(options, text=self.t['maxroll'], variable=self.fetch_jewels).grid(row=5, column=0, columnspan=2, sticky='w', pady=(0, 12))
        ttk.Button(options, text='OK', style='Primary.TButton', command=window.destroy).grid(row=6, column=1, sticky='e')
        window.bind('<Escape>', lambda _: window.destroy())
        window.grab_set()

    def set_locale(self, locale):
        selected = self.selection()
        for child in self.root.winfo_children():
            child.destroy()
        self.notice.set("")
        self.locale.set(locale)
        self.build(selected[0] if selected else None)
        if self.code:
            self.set_notice('copied')

    def show_details(self):
        window = tk.Toplevel(self.root)
        window.title(self.t['details'])
        window.transient(self.root)
        body = ScrolledText(window, bg=PANEL, fg=INK, font=FONT, relief='flat', width=74, height=16, wrap='word', padx=12, pady=12)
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
        selected = self.selection()
        count = len(self.files)
        states = {'up': selected and selected[0] > 0, 'down': selected and selected[0] < count - 1,
                  'sort': count > 1, 'remove': selected}
        for key, enabled in states.items():
            self.stage_buttons[key].state(['!disabled' if enabled else 'disabled'])
        self.save_button.state(['!disabled' if count or self.direct_build else 'disabled'])
        for button, visible in [(self.copy_button, self.code or count), (self.detail_button, self.details)]:
            if visible:
                button.pack(side='right', padx=(0, 8))
            else:
                button.pack_forget()
        if not self.notice.get():
            self.notice.set(self.t['tree'].format(version=LATEST_VERSION.replace('_', '.')))

    def selection(self):
        return [int(item) for item in self.listbox.selection()]

    def refresh(self, selected=None):
        self.listbox.delete(*self.listbox.get_children())
        for i, path in enumerate(self.files):
            self.listbox.insert('', 'end', iid=str(i), values=(f'{i+1:02d}', Path(path).name))
        self.count.configure(text=str(len(self.files)) if self.files else '')
        if self.files:
            self.tools.grid()
            self.add_button.pack(side='right')
            self.placeholder.place_forget()
            item = str(selected if selected is not None else 0)
            self.listbox.selection_set(item)
            self.listbox.focus(item)
            self.listbox.see(item)
        else:
            self.tools.grid_remove()
            self.add_button.pack_forget()
            self.empty_title.configure(text=self.t['ready' if self.direct_build else 'empty'])
            self.hint.configure(text=self.t['direct_hint' if self.direct_build else 'hint'])
            self.placeholder.place(x=0, y=0, relwidth=1, relheight=1)
        self.update_actions()

    def add(self):
        paths = filedialog.askopenfilenames(filetypes=[(self.t['build_files'], '*.build'), (self.t['all_files'], '*.*')])
        if paths:
            self.direct_build = None
            self.active_file = None
            self.mobalytics_import = False
            self.files.extend(path for path in paths if path not in self.files)
            self.sort()
            self.generate(save=False)

    def import_url(self):
        url = self.guide_url.get().strip()
        if not url:
            messagebox.showinfo(self.t['import_error'], self.t['url_needed']); return
        self.import_button.configure(text=self.t['loading'])
        self.import_button.state(['disabled'])
        self.root.configure(cursor='watch')
        self.root.update_idletasks()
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
            self.mobalytics_import = result.tree_version == '0_5'
            self.files.extend(str(path) for path in result.files if str(path) not in self.files)
            self.active_file = str(result.active_file) if result.active_file else None
            self.sort()
            generated = convert(self.files, map_path=self.mapping.get() or None,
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
            self.show_import_code(generated[1], message + self.import_issues(generated[2]),
                                  warnings=result.rejected or self.report_warnings(generated[2]))
        except (MobalyticsImportError, OSError, ValueError) as e:
            messagebox.showerror(self.t['import_error'], str(e))
        finally:
            self.import_button.configure(text=self.t['import_url'])
            self.import_button.state(['!disabled'])
            self.root.configure(cursor='')

    def remove(self):
        if not self.selection():
            return
        self.invalidate()
        for i in reversed(self.selection()):
            removed = self.files.pop(i)
            if removed == self.active_file:
                self.active_file = None
        self.refresh()

    def move(self, direction):
        selected = self.selection()
        if selected and 0 <= selected[0] + direction < len(self.files):
            self.invalidate()
            i, j = selected[0], selected[0] + direction; self.files[i], self.files[j] = self.files[j], self.files[i]; self.refresh(j)

    def sort(self):
        self.invalidate()
        self.files.sort(key=lambda p: stage_key(Path(p).stem))
        self.refresh()

    def select_json(self, variable, parent):
        path = filedialog.askopenfilename(parent=parent, filetypes=[(self.t['json_files'], '*.json')])
        if path: variable.set(path)

    def generate(self, *, save=True):
        if not self.files and not self.direct_build:
            messagebox.showinfo(self.t['files_title'], self.t['files_needed']); return
        try:
            result = self.direct_build or convert(self.files, map_path=self.mapping.get() or None,
                class_name=self.cls.get() or None, manual_order=True, allow_partial=self.partial.get(),
                active_path=self.active_file, flatten_weapon_sets=self.mobalytics_import,
                fetch_jewels=self.fetch_jewels.get())
            paths = []
            if save:
                destination = filedialog.asksaveasfilename(title=self.t['save_title'], defaultextension='.xml', initialfile=self.t['save_name'], filetypes=[('PoB2 XML', '*.xml')])
                if not destination: return
                paths = write_outputs(str(Path(destination).with_suffix('')), *result, overwrite=True)
            if self.direct_build:
                self.show_import_code(result[1], self.t['direct_saved'].format(paths='\n'.join(str(p) for p in paths)), saved=save)
                return
            report = result[2]
            message = self.t['built'].format(stages=len(report['stages']), skipped=len(report['skipped']), warnings=sum(len(s['warnings']) for s in report['stages']), partial=report['partial'], paths='\n'.join(str(p) for p in paths))
            for stage in report['stages']:
                if stage.get('maxroll_jewels'):
                    message += f"\n{self.t['jewels']}: {len(stage['maxroll_jewels'])}"
                message += ''.join('\n' + w for w in stage['warnings'] if w.startswith('Maxroll:'))
            if report.get('development_gems'):
                message += self.t['development_gems'] + ', '.join(report['development_gems'])
            self.show_import_code(result[1], message + self.import_issues(report),
                                  saved=save, warnings=self.report_warnings(report))
        except (OSError, ValueError, KeyError) as e:
            details = str(e)
            if isinstance(e, ConversionError) and e.report: details += '\n' + json.dumps(e.report, ensure_ascii=False, indent=2)
            self.details = details
            self.update_actions()
            messagebox.showerror(self.t['error_title'], str(e))

    def import_issues(self, report):
        lines = []
        for stage in report['stages']:
            for issue in stage.get('import_issues', []):
                kind = self.t['kinds'][issue['kind']]
                context = issue.get('slot') or (issue.get('skill') if issue['kind'] == 'support' else None)
                if context:
                    kind += ' (' + context.split('/')[-1] + ')'
                ids = [issue['id'], *issue.get('omitted_supports', [])]
                names = ', '.join(value.split('/')[-1] for value in ids)
                lines.append(f"{stage['title']} · {kind} · {names}")
        return '\n\n' + self.t['missing'] + '\n' + '\n'.join(lines) if lines else ''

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
        self.copy_code()
        self.set_notice('saved' if saved else 'copied')
        self.update_actions()

    def copy_code(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.code)

    def copy(self):
        if not self.code and self.files:
            self.generate(save=False)
        elif self.code:
            self.copy_code()
            self.set_notice('copied')


def launch(*, fetch_jewels=True):
    root = tk.Tk()
    app = App(root)
    app.fetch_jewels.set(fetch_jewels)
    root.mainloop()


if __name__ == '__main__': launch()

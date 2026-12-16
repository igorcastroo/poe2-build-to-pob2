"""Check converter output inside a disposable copy of PoB2 (Windows, LuaJIT)."""
import argparse
import ctypes as ct
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def stage_runtime(pob, helpers, folder):
    # Never initialise the user's settings or open their Builds directory.
    for name in ('Modules', 'Classes', 'Data', 'lua', 'TreeData'):
        for file in (pob / name).rglob('*.lua'):
            dest = folder / file.relative_to(pob)
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(file, dest)
    for name in ('Launch.lua', 'GameVersions.lua', 'manifest.xml'):
        shutil.copyfile(pob / name, folder / name)
    shutil.copyfile(helpers / '_SimpleGraphic.def.lua', folder / '_SimpleGraphic.def.lua')
    wrapper = (helpers / 'HeadlessWrapper.lua').read_text(encoding='utf-8')
    wrapper = wrapper.replace('dofile("_SimpleGraphic.def.lua")', '''
dofile("_SimpleGraphic.def.lua")
GetScriptPath = function() return "." end
GetRuntimePath = GetScriptPath
ConPrintf = function() end
''').replace('runCallback("OnInit")', '''
__mainObject__.CheckForUpdate = function() end
runCallback("OnInit")
''').replace('io.read("*l")', 'error(__mainObject__.promptMsg)')
    (folder / 'head.lua').write_text(wrapper, encoding='utf-8')


def verify(pob, files):
    lib = ct.CDLL(str(pob / 'lua51.dll'))
    lib.luaL_newstate.restype = ct.c_void_p
    lib.lua_tolstring.restype = ct.c_char_p
    state = ct.c_void_p(lib.luaL_newstate())
    lib.luaL_openlibs(state)

    def run(code):
        chunk = code.encode('utf-8')
        if lib.luaL_loadbuffer(state, chunk, ct.c_size_t(len(chunk)), b'check') or lib.lua_pcall(state, 0, 0, 0):
            raise RuntimeError(lib.lua_tolstring(state, -1, None).decode('utf-8', 'replace'))

    def put(key, value):
        lib.lua_pushlstring(state, value, ct.c_size_t(len(value)))
        lib.lua_setfield(state, -10002, key)

    try:
        put(b'runtime', pob.as_posix().encode())
        run("""arg={}
package.path='./lua/?.lua;./lua/?/init.lua;./?.lua'
package.cpath=runtime..'/?.dll'
dofile('head.lua')
assert(build, 'PoB startup failed')
""")
        run((ROOT / 'tests/verify_import.lua').read_text(encoding='utf-8'))
        catalog = json.loads((ROOT / 'catalog-1_0.json').read_text(encoding='utf-8'))
        put(b'gemsJSON', json.dumps(catalog['gems']).encode())
        run('verifyCatalog(gemsJSON)')
        for file in files:
            print(file.name, flush=True)
            put(b'testXML', file.read_bytes())
            run('verifyImport(testXML)')
    finally:
        lib.lua_close(state)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pob', type=Path)
    parser.add_argument('helpers', type=Path, help='PoB2 source src directory with HeadlessWrapper.lua and _SimpleGraphic.def.lua')
    parser.add_argument('xml', nargs='+', type=Path)
    args = parser.parse_args()
    pob = args.pob.resolve()
    files = [file.resolve() for file in args.xml]
    cwd = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp, os.add_dll_directory(str(pob)):
        stage_runtime(pob, args.helpers, Path(tmp))
        try:
            os.chdir(tmp)
            verify(pob, files)
        finally:
            os.chdir(cwd)

# Project instructions

- Whenever code is changed or pushed, rebuild the Windows executable with `Build2PoB2.spec`.
- After a successful build, copy the current `Build2PoB2.exe` to `C:\Users\igor_\OneDrive\Projetos Programacao\BIN\Build2PoB2.exe`, replacing the previous executable.
- Verify that the copied executable has the same SHA-256 hash as the newly built artifact.
- When publishing a GitHub release, upload the same executable and its `Build2PoB2-Windows.zip` package.

## Import verification

- Test each supplied guide URL and local file separately. Preserve query parameters and check the selected variant and weapon set.
- For conversion changes, compare the source with the build loaded in a disposable copy of the installed PoB2 version. Check passive nodes, equipment slots, jewels, skills and gem levels. A successful XML round trip can still leave slots empty.
- Report import, conversion and PoB2 runtime results separately, including any checks that could not run.

## Architecture

- When refactoring, keep Mobalytics parsing separate from PoB2 conversion and GUI logic. Prefer passing normalized stages to the GUI over exposing provider-specific data.

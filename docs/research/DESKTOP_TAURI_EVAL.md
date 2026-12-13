# Desktop shell evaluation (Tauri vs none)

**Status:** PROPOSED. No desktop app in-tree.

## Product question

Does Meridian need offline map caching, local graph files, and OS
integration beyond the browser? If not, keep web-only.

## Candidates

| Option | Pros | Cons |
| --- | --- | --- |
| **None (CURRENT)** | One deployable; lowest maintenance | No native offline shell |
| **Tauri** | Small RSS vs Electron; Rust host can reuse `meridian-geo` | Packaging/signing; security surface of webview |
| **Electron** | Familiar web tooling | High memory; not preferred per project rules |
| **Qt/C++** | Strong desktop GIS tradition | New UI stack; conflicts with “C++ only when measured” |

## Gate

Do not scaffold a desktop app until product accepts an offline requirement
and a memory/startup budget. Prefer Tauri over Electron if that gate opens.

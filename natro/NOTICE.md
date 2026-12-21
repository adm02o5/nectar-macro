# Natro Macro paths for Nectar Macro

Copyright © Natro Team and the respective path contributors. GNU General Public License version 3. See [LICENSE.md](LICENSE.md).

Source: [NatroTeam/NatroMacro, commit 094f9c7b97e27f05e23f04beebecb7396bff5fd9](https://github.com/NatroTeam/NatroMacro/tree/094f9c7b97e27f05e23f04beebecb7396bff5fd9/paths).
The 91 original path files in `paths/` retain their authors' comments. No upstream binaries are used.

Nectar Macro modifications, 2026-12-21: converted the paths to a declarative catalog in `routes.json`. The Python adapter uses reversed hive numbering, Nectar's movement speed estimate, guarded interaction prompts, a separate approach to the red cannon and visual hive search. The conversion does not reproduce Natro's real-time haste detection. The adapted route pack is distributed under GPL-3.0. This is an independent adaptation, not an official Natro release.

From the project root, run `python natro_convert.py` to regenerate the catalog and `python -m unittest test_natro_routes` to verify it. No AutoHotkey interpreter is needed. For distribution of a combined derivative, retain the copyright notices, document modifications, supply GPLv3 and provide the corresponding source under GPLv3, including the converter, adapter and build instructions.

# skilldriftbaran - catch a skill whose description updated but whose files did not

**A skill sync can half-finish: the new description shows in the UI while the old files stay on disk. This pins every file with SHA-256 in a manifest, records a round marker only when a sync completes, reports any drift between the manifest and the disk, and compares the VS Code cache against the desktop app copy.**

```bash
skilldrift check ./skills/my-skill
skilldrift compare ~/.vscode/extensions/cache/my-skill ~/Library/Application\ Support/my-skill
skilldrift snapshot ./skills/my-skill
```

Python 3.8+ standard library only.

## The problem it solves

"Restart it and see" is not a diagnosis. When a skill's metadata has been updated but its payload has not, the only visible symptom is a stale answer. The manifest makes the intended state explicit, the round marker proves the sync finished, and the hash comparison names the exact files that did not.

## What you get

- **`snapshot DIR`** - writes `manifest.json` (`name`, `version`, `round`, and `sha256`+`size` for every file) and, **only at the end**, `.last-complete-round`. A crash before the marker leaves an obviously incomplete round.
- **`check DIR`** -
  - `MISSING`: the manifest expects a file that is gone;
  - `DRIFT`: the file on disk has a different SHA-256 (the core bug: a new description, old files);
  - `EXTRA`: a file on disk that the manifest does not know (a leftover from an older version);
  - `INCOMPLETE`: the manifest round is newer than the round marker, or the marker is absent;
  - `INVALID` / `MISSING` manifest.
  Exit 1 on any ERROR.
- **`compare LEFT RIGHT`** - file-level diff between two copies (the extension cache and the desktop app): `ONLY_IN_LEFT`, `ONLY_IN_RIGHT`, `DIFFERENT`, `SAME`. Exit 1 when anything differs.
- **`--json`** on both, and noise is skipped (`.git`, `.skill-cache`, `node_modules`, hidden files, symlinks).

## Proof from this build

**12/12 unit tests pass** (`pytest tests -q`): the SHA-256 known vector, the file walk skipping noise, a snapshot that then checks clean, drift after an edit, missing and extra files, an incomplete round (marker older or absent), an invalid and a missing manifest, the tree comparison (`SAME`/`DIFFERENT`/`ONLY_IN_*`), and the CLI exit codes for `check`, `compare` and `snapshot`.

## Requirements

Python 3.8+. Nothing else.

## Honest scope

- It detects drift, it does not re-sync the skill: you reinstall or re-run the sync after reading the report.
- The manifest format is this tool's own (`{"files": {path: {sha256, size}}}`).
- The round comparison is timestamp-based: a clock that jumps backwards can confuse it.
- `compare` hashes files; it does not compare directories' metadata or permissions.
- Hidden files are skipped by design - a malicious hidden file is out of this tool's view.
- No network access at all.

---

# العربية - skilldriftbaran

**مزامنة المهارات قد تنتهي نصفَWay: الوصف الجديد يظهر في الواجهة بينما الملفات القديمة تبقى على القرص. هذه الأداة تثبّت كل ملف ببصمة SHA-256 في manifest، وتكتب علامة الجولة فقط عند اكتمال المزامنة، وتُظهر أي انحراف بين الـmanifest والقرص، وتقارن كاش VS Code بنسخة تطبيق سطح المكتب.**

- **`snapshot`**: يكتب `manifest.json` (الاسم والإصدار والجولة وبصمة كل ملف وحجمه)، ثم `.last-complete-round` في النهاية فقط.
- **`check`**: `MISSING` ملف مطلوب غائب · `DRIFT` بصمة مختلفة (الخلل الأساسي) · `EXTRA` ملف زائد من إصدار قديم · `INCOMPLETE` الجولة لم تكتمل · `INVALID`/`MISSING` مانيفست. خروج 1 عند أي خطأ.
- **`compare`**: `ONLY_IN_LEFT` · `ONLY_IN_RIGHT` · `DIFFERENT` · `SAME`، وخروج 1 عند أي اختلاف.
- **`--json`**، مع تخطي `.git` و`node_modules` والملفات المخفية والروابط الرمزية.
- **12/12 اختباراً ناجحاً** · Python 3.8+ والمكتبة المعيارية فقط.
- **النطاق بصدق:** يكشف الانحراف ولا يعيد المزامنة؛ والصيغة خاصة بالأداة؛ ومقارنة الجولة زمنية؛ ولا يقارن الصلاحيات؛ والملفات المخفية خارج نطاقه؛ بلا أي شبكة.

---

**License:** MIT © 2026 Baran Avisat - free to use, modify and redistribute with the copyright notice kept.

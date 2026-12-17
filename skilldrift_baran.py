#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""skilldrift_baran.py - catch a skill whose description updated but whose files did not.

    skilldrift check ./skills/my-skill
    skilldrift compare ~/.vscode/extensions/cache/skill ~/Library/.../my-skill
    skilldrift snapshot ./skills/my-skill

Python 3.8+ standard library only.
"""
import argparse
import hashlib
import json
import os
import sys
import time

VERSION = "1.0.0"
MANIFEST = "manifest.json"
ROUND_MARKER = ".last-complete-round"
SKIP_DIRS = {".git", ".skill-cache", "__pycache__", "node_modules", ".next"}
SKIP_FILES = {MANIFEST, ROUND_MARKER, ".DS_Store"}


# ------------------------------------------------------------------- helpers
def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def scan_files(root, skip_dirs=None, skip_files=None):
    """Every regular file under root (sorted, relative, symlinks and noise skipped)."""
    skip_dirs = SKIP_DIRS if skip_dirs is None else skip_dirs
    skip_files = SKIP_FILES if skip_files is None else skip_files
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(name for name in dirnames
                            if name not in skip_dirs and not name.startswith(".git"))
        for name in sorted(filenames):
            if name in skip_files or name.startswith("."):
                continue
            full = os.path.join(dirpath, name)
            if os.path.islink(full) or not os.path.isfile(full):
                continue
            found.append(os.path.relpath(full, root).replace(os.sep, "/"))
    return sorted(found)


def finding(name, status, detail):
    return {"file": name, "status": status, "detail": detail}


# ------------------------------------------------------------------ manifest
def load_manifest(path):
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("manifest must be a JSON object")
    if not isinstance(data.get("files"), dict):
        raise ValueError("manifest has no files map")
    return data


def expected_hash(entry):
    if isinstance(entry, dict):
        return entry.get("sha256") or entry.get("hash")
    return entry if isinstance(entry, str) else None


def snapshot(root, name=None, manifest_name=MANIFEST):
    """Pin the current files, then (only at the end) mark the round complete."""
    files = {}
    for relative in scan_files(root):
        path = os.path.join(root, relative)
        files[relative] = {"sha256": sha256_file(path), "size": os.path.getsize(path)}
    round_id = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    manifest = {"name": name or os.path.basename(os.path.abspath(root)),
                "version": 1, "round": round_id, "files": files}
    with open(os.path.join(root, manifest_name), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    with open(os.path.join(root, ROUND_MARKER), "w", encoding="utf-8") as fh:
        fh.write(round_id + "\n")
    return manifest


# --------------------------------------------------------------------- check
def check_skill(root, manifest_name=MANIFEST):
    """Every drift between the manifest, the disk and the round marker."""
    path = os.path.join(root, manifest_name)
    if not os.path.isfile(path):
        return [finding(manifest_name, "ERROR", "MISSING: no manifest to compare against")]
    try:
        manifest = load_manifest(path)
    except (OSError, ValueError) as error:
        return [finding(manifest_name, "ERROR", "INVALID: %s" % error)]

    findings = []
    files = manifest["files"]
    on_disk = set(scan_files(root))
    for name in sorted(files):
        full = os.path.join(root, name)
        if not os.path.isfile(full):
            findings.append(finding(name, "ERROR", "MISSING: expected by the manifest"))
            continue
        expected = expected_hash(files[name])
        actual = sha256_file(full)
        if expected and actual != expected:
            findings.append(finding(
                name, "ERROR",
                "DRIFT: on disk %s != manifest %s" % (actual[:12], str(expected)[:12])))
    for name in sorted(on_disk - set(files)):
        findings.append(finding(name, "WARN", "EXTRA: on disk but not in the manifest"))

    manifest_round = str(manifest.get("round") or "")
    marker_path = os.path.join(root, ROUND_MARKER)
    if manifest_round:
        if not os.path.isfile(marker_path):
            findings.append(finding(ROUND_MARKER, "ERROR",
                                    "INCOMPLETE: the round marker is missing"))
        else:
            with open(marker_path, "r", encoding="utf-8", errors="ignore") as fh:
                marker = fh.read().strip()
            if marker < manifest_round:
                findings.append(finding(
                    ROUND_MARKER, "ERROR",
                    "INCOMPLETE: manifest round %s is newer than the marker %s"
                    % (manifest_round, marker or "-")))
    return findings


def compare_trees(left, right):
    """File-level diff between two copies (VS Code cache vs desktop app)."""
    left_files = set(scan_files(left))
    right_files = set(scan_files(right))
    rows = []
    for name in sorted(left_files | right_files):
        if name not in right_files:
            rows.append({"file": name, "status": "ONLY_IN_LEFT"})
        elif name not in left_files:
            rows.append({"file": name, "status": "ONLY_IN_RIGHT"})
        elif sha256_file(os.path.join(left, name)) != sha256_file(os.path.join(right, name)):
            rows.append({"file": name, "status": "DIFFERENT"})
        else:
            rows.append({"file": name, "status": "SAME"})
    return rows


# ---------------------------------------------------------------------- CLI
def render(findings):
    lines = ["SkillDriftBaran %s - skill sync integrity" % VERSION, "=" * 56]
    if not findings:
        lines.append("No drift. The manifest, the files and the round marker agree.")
        return "\n".join(lines)
    for item in findings:
        lines.append("[%-5s] %-28s %s" % (item["status"], item["file"][:28], item["detail"]))
    errors = sum(1 for item in findings if item["status"] == "ERROR")
    lines.append("")
    lines.append("%d error(s), %d warning(s)" % (
        errors, len(findings) - errors))
    return "\n".join(lines)


def cmd_check(args):
    findings = check_skill(args.directory, args.manifest)
    if args.json:
        print(json.dumps({"findings": findings}, ensure_ascii=False, indent=2))
    else:
        print(render(findings))
    return 1 if any(item["status"] == "ERROR" for item in findings) else 0


def cmd_compare(args):
    rows = compare_trees(args.left, args.right)
    if args.json:
        print(json.dumps({"rows": rows}, ensure_ascii=False, indent=2))
    else:
        for row in rows:
            print("[%-12s] %s" % (row["status"], row["file"]))
        differing = sum(1 for row in rows if row["status"] != "SAME")
        print("%d file(s), %d differing" % (len(rows), differing))
    return 1 if any(row["status"] != "SAME" for row in rows) else 0


def cmd_snapshot(args):
    manifest = snapshot(args.directory, name=args.name, manifest_name=args.manifest)
    print("pinned %d file(s) at round %s" % (len(manifest["files"]), manifest["round"]))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="skilldrift",
        description="Catch a skill whose description updated but whose files did not.")
    parser.add_argument("--version", action="version", version="SkillDriftBaran " + VERSION)
    sub = parser.add_subparsers(dest="command")

    check = sub.add_parser("check", help="manifest vs disk vs round marker")
    check.add_argument("directory")
    check.add_argument("--manifest", default=MANIFEST)
    check.add_argument("--json", action="store_true")

    compare = sub.add_parser("compare", help="two copies of a skill (cache vs app)")
    compare.add_argument("left")
    compare.add_argument("right")
    compare.add_argument("--json", action="store_true")

    snap = sub.add_parser("snapshot", help="pin the current files and close the round")
    snap.add_argument("directory")
    snap.add_argument("--name", default=None)
    snap.add_argument("--manifest", default=MANIFEST)

    args = parser.parse_args(argv)
    if args.command == "check":
        return cmd_check(args)
    if args.command == "compare":
        return cmd_compare(args)
    if args.command == "snapshot":
        return cmd_snapshot(args)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())

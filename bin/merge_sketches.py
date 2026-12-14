#!/usr/bin/env python3
"""Merge somalier sketches into one registry directory.

Sketches arrive staged in numbered directories (prior1/, prior2/, fresh1/, ...)
so that same-named files from different datasets never collide on staging.
The sample name is the file name without ".somalier". Two sketches under one
name are the same sample: identical bytes merge silently, differing bytes are
a conflict.

Conflict policy:
  fresh vs fresh   always an error; there is no way to say which one is right
  fresh vs prior   --on-conflict error (default) stops; replace keeps fresh

Subjects: the manifest records the subject of each sample, so a later identity
QC run can tell a sample that matches its own subject from one that matches a
different subject. A subject comes from the concordance.samples.tsv of each new
dataset (rows that were in that run's samplesheet) or from the previous
registry's manifest. The same sample under two subjects is a conflict handled
like a differing sketch.
"""
import argparse
import csv
import glob
import hashlib
import json
import os
import shutil
import sys

SUFFIX = ".somalier"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sample_name(path):
    return os.path.basename(path)[: -len(SUFFIX)]


def collect(pattern):
    return sorted(glob.glob(pattern))


MANIFEST = "registry_manifest.tsv"
SAMPLES_TABLE = "concordance.samples.tsv"


def read_prior_subjects(meta_files):
    """sample -> subject from earlier registry manifests; blank when they predate subjects."""
    subjects = {}
    for path in meta_files:
        if os.path.basename(path) != MANIFEST:
            continue
        with open(path, newline="") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                name = (row.get("sample") or "").strip()
                if name:
                    subjects[name] = (row.get("subject") or "").strip()
    return subjects


def read_fresh_subjects(meta_files):
    """sample -> subject from identity QC sample tables, plus a list of conflicts.

    Only rows that were in the run's samplesheet carry a subject worth keeping;
    a registry row in that table holds none.
    """
    subjects, errors = {}, []
    for path in meta_files:
        if os.path.basename(path) != SAMPLES_TABLE:
            continue
        with open(path, newline="") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                name = (row.get("sample_id") or "").strip()
                subject = (row.get("subject") or "").strip()
                if not name or not subject:
                    continue
                if (row.get("in_samplesheet") or "yes").strip() != "yes":
                    continue
                if name in subjects and subjects[name] != subject:
                    errors.append(f"{name}: listed under two subjects in the new datasets")
                subjects.setdefault(name, subject)
    return subjects, errors


def resolve_subjects(chosen, prior_subjects, fresh_subjects, on_conflict):
    """Return (sample -> subject, errors). Fresh wins only when the sample came from fresh."""
    resolved, errors = {}, []
    for name, (_path, source) in chosen.items():
        old = prior_subjects.get(name, "")
        new = fresh_subjects.get(name, "")
        if old and new and old != new:
            if on_conflict == "replace":
                resolved[name] = new
            else:
                errors.append(
                    f"{name}: already in the previous registry under a different subject "
                    "(rerun with on_conflict=replace to keep the new subject)")
                resolved[name] = old
        elif source == "prior":
            resolved[name] = old or new
        else:
            resolved[name] = new or old
    return resolved, errors


def merge(prior_files, fresh_files, on_conflict):
    """Return (chosen, stats, errors). chosen maps name -> (path, source)."""
    chosen = {}
    errors = []
    stats = {"prior": 0, "fresh": len(fresh_files), "added": 0,
             "unchanged": 0, "replaced": 0}

    for path in prior_files:
        name = sample_name(path)
        if os.path.getsize(path) == 0:
            errors.append(f"{name}: empty sketch in the previous registry")
            continue
        if name in chosen:
            if sha256(path) != sha256(chosen[name][0]):
                errors.append(f"{name}: differing sketches within the previous registry")
            continue
        chosen[name] = (path, "prior")
        stats["prior"] += 1

    fresh_seen = {}
    for path in fresh_files:
        name = sample_name(path)
        if os.path.getsize(path) == 0:
            errors.append(f"{name}: empty sketch in the new datasets")
            continue
        digest = sha256(path)
        if name in fresh_seen:
            if digest != fresh_seen[name]:
                errors.append(f"{name}: differing sketches in the new datasets")
            continue
        fresh_seen[name] = digest

        if name not in chosen:
            chosen[name] = (path, "fresh")
            stats["added"] += 1
        elif sha256(chosen[name][0]) == digest:
            stats["unchanged"] += 1
        elif on_conflict == "replace":
            chosen[name] = (path, "replaced")
            stats["replaced"] += 1
        else:
            errors.append(
                f"{name}: already in the previous registry with different content "
                "(rerun with on_conflict=replace to keep the new sketch)"
            )
    return chosen, stats, errors


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--prior-glob", default="prior*/*" + SUFFIX)
    ap.add_argument("--fresh-glob", default="fresh*/*" + SUFFIX)
    ap.add_argument("--meta-glob", default="meta*/*")
    ap.add_argument("--on-conflict", choices=["error", "replace"], default="error")
    ap.add_argument("--outdir", default="registry")
    ap.add_argument("--manifest", default="registry_manifest.tsv")
    ap.add_argument("--summary", default="merge_summary.json")
    args = ap.parse_args()

    prior = collect(args.prior_glob)
    fresh = collect(args.fresh_glob)
    if not prior and not fresh:
        sys.exit("No sketches found in the previous registry or the new datasets.")

    chosen, stats, errors = merge(prior, fresh, args.on_conflict)
    meta = collect(args.meta_glob)
    fresh_subjects, subject_errors = read_fresh_subjects(meta)
    errors += subject_errors
    subjects, subject_conflicts = resolve_subjects(
        chosen, read_prior_subjects(meta), fresh_subjects, args.on_conflict)
    errors += subject_conflicts
    if errors:
        shown = errors[:20]
        more = f"\n... and {len(errors) - len(shown)} more" if len(errors) > len(shown) else ""
        sys.exit("Registry merge refused:\n" + "\n".join(shown) + more)

    os.makedirs(args.outdir, exist_ok=True)
    with open(args.manifest, "w") as manifest:
        manifest.write("sample\tsubject\tsha256\tbytes\tsource\n")
        for name in sorted(chosen):
            path, source = chosen[name]
            shutil.copyfile(path, os.path.join(args.outdir, name + SUFFIX))
            manifest.write(f"{name}\t{subjects[name]}\t{sha256(path)}\t{os.path.getsize(path)}\t{source}\n")

    stats["total"] = len(chosen)
    stats["without_subject"] = sum(1 for name in chosen if not subjects[name])
    with open(args.summary, "w") as fh:
        json.dump(stats, fh, indent=2)
        fh.write("\n")
    print(f"registry: {stats['total']} sketches "
          f"({stats['added']} added, {stats['unchanged']} unchanged, {stats['replaced']} replaced)")
    if stats["without_subject"]:
        print(f"WARNING: {stats['without_subject']} sketches have no subject; a run that "
              "matches them cannot tell a repeat of the same subject from a duplicate",
              file=sys.stderr)


if __name__ == "__main__":
    main()

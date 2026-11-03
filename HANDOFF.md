# HANDOFF (max 40 lines; history goes to docs/LOG.md)

Milestone: M0.6 Timeline + recorder time (owner-approved 2026-11-03). M1 next, not started.
Branch: ccr-151f37d3-rpa3fl. Commit per slice. Push only on owner approval.

## Slices
- s6a record schema 2, Kodak name parser, compute_time, migrate: done
- s6b clock-check + recompute + change log: done
- s6c Timeline (import/migrate/clock-check update it; --rebuild): done

## Decisions (owner-confirmed, copy literally)
- One Record per SHA-256. Each import adds an Import occurrence to sources[].
- Record id = "rec-" + first 16 hex of SHA-256. Collision fails loudly.
- records/YYYY/MM uses import month; partition_basis = "imported_at"; files never move.
- Repeat import with same (relative path, size, mtime, hash) adds nothing. Any difference adds an occurrence.
- Occurrence fields: device, source_filename, source_relative_path, file_mtime_raw, size_bytes, imported_at. No absolute source path.
- 2026-11-03 grilling Q1-Q20 (see GLOSSARY.md, docs/adr/0001):
  - Recorded time = start from Kodak name DDMMYYYYHHMMSS; file mtime = End time, never Recorded time.
  - Offset: Clock check offset inside its window; else carried from latest earlier check (unverified); else Helsinki rule (assumed).
  - Clock check in Archive root devices/<device>.json; default window = last time change before check .. next change.
  - Conflicting valid names: earliest occurrence wins, conflict flag, warning only.
  - Timeline: ~/voice-archive-timeline, copies, YYYY-MM-DD/HH-MM-SS.ext, undated/, -2 suffix, mtime = Recorded time.
  - Timeline is never backed up or synced; rebuild refuses unknown files; incremental update leaves them alone.
  - migrate is explicit; v1 Records are readable but import refuses to extend them.

## Open gaps
- Real archive: migrated (32 Records, schema 2) and Timeline built 2026-11-03. Clock check kodak-vrc550 +02:00 on 2026-11-03: 32 Records clock-checked, times unchanged.
- 2026-11-03: verify ok (32 records, 0 problems). Timeline: 32 copies hash-match Records, names match Recorded time.
- Gate left: owner listens to the Timeline once. Then M1 (needs approval).
- 75 tests pass. Mutation check: 67 mutants, 0 unexpected survivors.
- Windows lock (msvcrt) and Windows paths untested.
- Expected mutation survivor: removing fsync in store.py.

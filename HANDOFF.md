# HANDOFF (max 40 lines; history goes to docs/LOG.md)

Milestone: M0 only (see docs/02_IMPLEMENTATION_PLAN.md).
Branch: ccr-151f37d3-rpa3fl. Commit per slice. Push only on owner approval.

## Slices
- s0 handoff+project config: done
- s1 skeleton + init: done
- s2 hash-copy-verify import (atomic): done
- s3 sidecar + time provenance: done
- s4 list + verify: done
- s5 tests hardening + mutation check + README: done

## Decisions (owner-confirmed, copy literally)
- One Record per SHA-256. Each import adds an Import occurrence to sources[].
- Record id = "rec-" + first 16 hex of SHA-256. Collision fails loudly.
- records/YYYY/MM uses import month; partition_basis = "imported_at"; files never move.
- Repeat import with same (relative path, size, mtime, hash) adds nothing. Any difference adds an occurrence.
- Occurrence fields: device, source_filename, source_relative_path, file_mtime_raw, size_bytes, imported_at. No absolute source path.

## Open gaps
- M0 code complete. 38 tests pass. Mutation check: 28 mutants, 0 unexpected survivors.
- Expected survivor: removing fsync in store.py (tests cannot see it).
- Windows lock (msvcrt) and Windows paths untested.
- Waiting for owner: review M0, then approve M1 (backup). Nothing pushed after s5 until approved.

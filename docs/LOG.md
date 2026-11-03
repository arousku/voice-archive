# Log

- 2026-11-01: Grilling session settled lessons and domain terms. GLOSSARY.md, AGENTS.md rules and record example updated (commit e78d74b). M0 started.
- 2026-11-01: M0 implemented in slices s0-s5 (commits on ccr-151f37d3-rpa3fl). 38 unittest tests, mutation script scripts/mutation_check.py (28 mutants). Three gaps found by mutants and closed: corrupt stored original, CLI exit codes for verify and import.
- 2026-11-03: Owner tested M0 on 32 real Kodak MP3 files (verify ok). Grilling Q1-Q20 settled Timeline and recorder time (ADR 0001). M0.6 slices s6a-s6c committed. 75 tests, 67 mutants. Owner noted the scope grew past a sorted folder; clock-check kept by owner choice.

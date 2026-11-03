# Device clock offset, not time-zone rules

Kodak file names carry a local start time with no zone, and the recorder does not follow summer/winter time. We convert names with the UTC offset stored in the device's Clock check (e.g. `+02:00` on 2026-11-02), not with `Europe/Helsinki` rules, because zone rules would shift every recording by one hour whenever the clock was not reset after a time change. Outside every check's window, a recording carries the offset of the latest earlier check of its device (`carried-offset`, still `unverified`), because the clock keeps that offset until someone resets it. With no earlier check, the Helsinki offset for that date is used (`assumed-offset`).

## Consequences

- A Clock check is irreplaceable user data and lives in the Archive root, not the State root.
- At each summer/winter time change the tool warns that the stored offset may be stale; trust ends at the next change unless a new check is made.

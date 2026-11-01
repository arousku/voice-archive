# 06 — Optional remote-capture and notification roadmap (NOT in initial build)

## User-owned assets

- Samsung Galaxy S24; user wants nearly one-action capture and no Samsung/Google speech uploads.
- Existing UpCloud VPS serving domains, potentially suitable for encrypted temporary inbox.
- Ubiquiti EdgeRouter (exact model unverified), desktop on **MediaTek MT7921 Wi-Fi**, Intel I219-V Ethernet disconnected.
- Windows supports S3 sleep. MT7921 listed `wake_from_S3_supported` / `wake_programmable`, but `WakeOnMagicPacket: Unsupported`, not `wake_armed`, and `powercfg /deviceenableawake` failed. **Do not claim working WoWLAN.**

## Candidate transport, when justified

1. On S24, double-press native Samsung Voice Recorder start action *if it behaves as expected on the user's One UI*. Check file location and disable Samsung cloud Voice Recorder backups/sync. The basic app may remain Samsung's own app; test privacy controls; don't assume all system collection can be excluded.
2. Phone folder sends audio over trusted LAN whenever PC reachable, or over internet via **client-side-encrypted** ciphertext to UpCloud when away. Options to *test*, not assume: Syncthing-Fork/desktop and an encrypted untrusted intermediate device (feature has beta caveats); alternate explicit client-side encryption with keys only on phone/PC. Avoid storing audio plaintext on VPS.
3. UpCloud maintains TTL-limited inbox with quota, authentication, least privilege, distinct storage area not served by web vhosts, per-object IDs, ack only after home PC verified storage + separate archive backup. Delete relay copy only under explicit retention policy; phone remains source until confirmed.
4. Home PC processes via same importer/ASR/tasks code as Kodak (no second AI backend). No cloud AI by default.
5. **Optional wake:** start with Windows scheduled S3 wake timer spike, *not* remote WoWLAN. Conventional Ethernet WoL if a real Ethernet connection later exists. Direct internet-facing WoL port forward is not endorsed. Router or LAN helper would require authenticated signaling.
6. **Urgent reminder delivery is a separate end-to-end product:** result must reach S24 and be registered as a reliable local alarm/notification with explicit scheduler acknowledgement. `uploaded`, `PC processed`, `sent push`, and `scheduled` are different states. No guarantee if PC off, transfer delayed, DND/permissions, etc.

## Security checklist for the later spike

- Can each app access the selected file folder? Can it sync over mobile data after screen-off given Android background restrictions?
- Are recordings encrypted on a *trusted endpoint* before reaching VPS, including filenames/metadata policy? Key recovery design?
- Relay authentication, rate limits, expiry, quota, audit minimization, file integrity and at-least-once delivery with dedupe.
- End-to-end test from S24 recording → PC canonical import/backup → candidate → phone acceptance and alarm registration. Confirm failures are visible; do not silently drop urgent tasks.
- Determine whether operational convenience is worth extra threat surface and long-term maintenance. This feature can be abandoned without affecting Kodak archive.

# Family privacy and consent in Voice Archive

**Workstream B · #58 · 23 December 2026 · preparation for 5 January 2027**

A person might agree to have a conversation recorded and still object to searchable text, another listener, two model requests or recovery years later. The software records the owner's choices about processing. It cannot establish what each affected person agreed to.

**Recommendation for the review.** Start with three decisions. Which situations should stay out of capture or processing altogether? When is sending text and matching Name list notes acceptable? Who can respond if someone objects or the owner cannot act? Keep actual names, objections, Record IDs and any recovery details private. These are proposals for discussion. The pilot, retention and sharing policy remain unchanged.

## What the controls cover

The [data-flow audit](privacy-data-flows-2026-12-23.md) distinguishes three separate actions.

- **Restrict future processing.** Marking a Record local before a run excludes it from both Privatemode chats and clears retry marks. The audit found limitations with HTTP proxies and changes during a run. A local model label alone cannot establish that text stayed on the PC.
- **Limit visibility.** Dismissing an Item can hide it in a view. A Correction adds a version. The Original, earlier text, reading pages and prior Snapshots may still reveal what the person said. A later model request uses the machine Transcription.
- **Remove material.** The app has no general erasure operation. [ADR 0002](../adr/0002-audio-removed-only-after-verified-transcript.md) describes future removal of eligible audio after a Verified transcript and a remote Snapshot containing both. It preserves Records and text, and excludes Kept audio. [ADR 0003](../adr/0003-slim-restic-backup-to-pcloud.md) defers Snapshot pruning. No one should promise complete removal on the strength of a local change.

## Fictional situations to decide together

Each case identifies a current safeguard, the remaining risk and three choices for the owner. None describes a real family.

### 1. A child changes their mind

A child sings a made-up song for a parent, then years later asks for it to disappear. Local Transcription keeps the audio away from speech providers. The child's words can still become searchable Items, appear in a later model request and survive in encrypted Snapshots. A guardian's earlier choice may conflict with the child's current wishes.

- **Consent** — How should a child be asked in language they understand, and when should that choice be revisited as they grow?
- **Access** — Should anyone beyond the child and owner hear it, even within the household? Who handles disagreement between guardians?
- **Removal** — Who can restrict further use promptly, inventory copies and explain what remains while a request is considered?

### 2. A visitor speaks in the background

A visitor discusses a private appointment while the owner records a shopping idea. The owner selects the import folder and starts processing separately. A short side conversation can be missed during review. A quiet voice may be absent from the Transcription yet audible when the whole Original plays.

- **Consent** — What notice or agreement should precede capture in a shared room? When should capture be avoided entirely?
- **Access** — Who may listen privately to assess an unexpected voice before any further use? Should a mixed clip be withheld as a whole?
- **Removal** — How can a visitor object without being given access to everyone else's speech? Who checks the recorder, Timeline and Snapshots as well as the Record?

### 3. A person who never spoke is disclosed to a provider

Someone records “Rosemary grows here.” The fictional Name list contains Rose and a private relationship note. The audit reproduced this prefix match. Only matching entries are included, but the wrong match can expose someone absent. An eligible Todo pass can send the same note again. Attestation and a send log cannot establish consent or recall a request.

- **Consent** — Is permission for household use sufficient for external text processing? What information about absent people should be excluded from a Name list note?
- **Access** — Who may approve either chat or a retry when a clip mentions a third party? Should ambiguous matches require review?
- **Removal** — Who can stop future use of an entry, check prior attempts privately and ask about provider retention without resending the clip? A later Correction leaves machine text in place.

### 4. A shared computer reveals a private topic

A relative borrows an unlocked PC. Suggested topics expose a sensitive conversation before playback. Reading files have private OS modes, but a person using the owner's session can open them. A player may also remember filenames. WSL does not isolate a shared Windows session.

- **Consent** — Did the speaker agree to other household members seeing topics, searching text or listening?
- **Access** — Which OS account and physical setting are suitable for review? Can helpers troubleshoot using only fictional material?
- **Removal** — Who checks for residual pages, audio copies, recently opened files and screenshots after accidental access? Cleaning generated pages leaves the Archive intact.

### 5. A support screenshot or attachment travels further than intended

A helper asks why an operation failed. A screenshot includes a child's Summary line, or a folder attachment includes a playable file. Normal cloud diagnostics omit prompt text, but backend errors and paths may reveal private information. A recipient can make more copies.

- **Consent** — Which people would be affected by the disclosure? Use a fictional reproduction for support. Existing project restrictions on real family material continue to apply.
- **Access** — Who can see the affected destination, including link recipients and viewers of its history? Who can revoke access there?
- **Removal** — Who will contain the disclosure, ask recipients to remove copies, check what can be confirmed and decide whom to inform? Do not paste the original material into a follow-up ticket.

### 6. A suggestion assigns a promise to the wrong person

Two siblings discuss a ride. A Todo implies that one sibling agreed to drive. A matching Span and a time link help locate the words. Neither establishes speaker identity, intent or authority. A dismissed suggestion can still appear when dismissed Items are shown.

- **Consent** — Who must confirm the interpretation before anyone acts on it or repeats it to someone else?
- **Access** — Who may hear enough context to resolve the dispute without disclosing unrelated conversation?
- **Removal** — Should the disputed suggestion be dismissed or corrected, and who addresses any downstream misunderstanding? Earlier model text and Snapshots can remain.

### 7. The owner becomes unavailable

An appointed helper can restore files after a family emergency. The encrypted repository and separately held Recovery kit protect against casual access. A successful restore can expose every person in the Archive, including local Records. Permanently lost access can also prevent anyone handling an objection.

- **Consent** — What scope, if any, did speakers agree could survive incapacity or death? How should a child's later wishes be heard?
- **Access** — Who may authorize recovery, perform it and read the material? Can preservation be handled separately from permission to browse? Keep identities and secrets out of the project.
- **Removal** — Who may receive objections, limit access to restored copies and decide what must be preserved pending advice? Pass these boundaries to #60 before designing recovery arrangements.

## If someone objects

A proposed response for discussion is to pause further use of the affected material, establish the scope privately, identify who has access and distinguish confirmed actions from unresolved copies. Check the recorder, Original, Sidecar history, Name list, Timeline, reading and rescue files, reports, prior sends, recipients, Snapshots and any restores. Avoid making a second collection of sensitive text to track the request. Explain any limits honestly. This review authorizes no deletion, pruning, sharing or changes to account access.

## Questions for a qualified professional

The answers depend on jurisdiction, location, purpose and who receives the material. Seek advice separately from the household's preferences.

1. Which recording and notice rules apply to conversations, visitors, incidental voices and people mentioned? When could sharing or provider processing change the scope of any household exemption?
2. Which rules apply to children's assent, guardian authority, conflicting wishes and sensitive information such as health details?
3. What obligations apply to provider terms, processing locations, usage metadata, retention and response to accidental disclosure?
4. How should access, correction, objection and erasure requests be reconciled with third-party privacy, retained history, backups and any duties to preserve evidence?
5. Who has authority during incapacity or after death, and how do applicable law and account terms constrain access?

The owner can discuss these choices away from home using only the situations above. Verification of the PC, actual copies and backup state remains a separate private exercise. No legal conclusion or new permission follows from this report.

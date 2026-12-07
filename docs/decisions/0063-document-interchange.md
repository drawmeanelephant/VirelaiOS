# ADR 0063 — Document interchange: native workbook and bounded ZIP

- Date: 2026-12-03; amended 2026-12-04 after review of merged #4122
- Status: Accepted
- Card: #4103 (index #4102) — card 1 of 5
- Related: ADR 0007 (the file rename ABI and slot-79 contained filesystem operations), ADR 0033 (the per-app `app_state` protocol), ADR 0040 (the bounded PDF subset owned by card d), ADR 0050 (VLFS path and crash-state constraints), ADR 0058 (signed store payloads), `user/go/gosheet/state.go`, `user/go/files/tar.go`, `user/go/vi/vi.go`

> The interchange bet: a workbook is one small, versioned, checksummed byte string that GOSHEET can decode completely before it touches the sheet; a ZIP is a browseable transfer container, never executable authority and never permission to write outside the directory the user chose. Both formats fail closed with one refusal vocabulary. Convenience never wins against ambiguity: no ZIP64, no multi-disk archives, no symlinks, no encrypted entries, no silent overwrite.

## Mission

Pin the two interchange contracts the rest of the interchange arc implements:

1. the native GOSHEET workbook format — extension, MIME family, magic bytes, versioning, integrity, and total-decode rules; and
2. the bounded ZIP subset — accepted methods, numeric bounds, hostile-name refusals, extraction-target rules, create semantics, and refusal names.

This ADR is the contract card. It does not implement workbook load/save or ZIP browse/extract/create; cards b (#4104) and c (#4105) do. ADR 0040 and the PDF interchange path belong to card d (#4106) and are not amended here.

## Grounding (observed in tree e5a9187b)

- **[observed]** `user/go/mime/mime.go` is the central routing table. `Sniff` tries magic, then extension, then the printable-text fallback. `HeadBytes` is 16, so any magic rule must be decided by the first 16 bytes. ID `String()` names are the marker vocabulary pinned by host tests and class-B gates. `Spelling` supplies subtype spellings where dispatch needs them (`text/csv` is not one today; calendar and contact types are).
- **[observed]** `user/go/mime/mime.go` registers per-type default handlers in order. GOEDIT is already the default for `Text`, with GOSHEET a later candidate; no registered handler exists for `Archive`.
- **[observed]** `image/apps.txt` uses schema v2. Its header documents the `opens=` family vocabulary; `GOSHEET.ELF` currently opens `text`, while `GOFILES.ELF` opens `text/vcard,archive`.
- **[observed]** `user/go/gotabwm` parses the mime table's `String()` arms and validates manifest `opens=` rows against those names or type/subtype spellings under those names.
- **[observed]** `user/go/gosheet/state.go` serializes one sheet as a little-endian envelope: version byte, cursor and scroll state, cell count, then per-cell column, row, byte length, and raw text. Formula text is serialized as typed; computed values are not serialized. Version 2 appends per-column format records. The decoder is total: wrong version, truncation, trailing bytes, duplicates, and out-of-bounds coordinates all refuse.
- **[observed]** GOSHEET session state is separately capped by `vi.AppStateMax` (64 KiB). `vi.MaxFileBytes` is 256 KiB and is the existing whole-file ceiling used by document interchange such as CSV import.
- **[observed]** GOSHEET CSV export writes display values, not formula text; CSV import is a separate explicit command. CSV is therefore an interchange projection, not the native workbook representation.
- **[observed]** `user/go/files/tar.go` is the in-tree bounded-archive precedent: read-only virtual browse, 512 entries, 64 MiB stream cap, small compressed/inflated gzip windows for `.tgz`, named refusals, and hostile member names surfaced as refused rows rather than trusted paths.
- **[observed]** `user/go/flate/deflate.go` emits zlib-framed RFC 1950 streams. ZIP deflate entries carry raw RFC 1951 deflate streams. `hash/crc32` from the Go standard library already builds in the guest.
- **[observed]** GOFILES paste semantics never silently overwrite user data; its batch planner answers static name conflicts before the first write. `vi.WriteFileSafe` is the crash-safe replacing publish path used for document writes, so it is not an extraction primitive. `vi.FileRename` is a preserve-existing publish operation, but `vi.WriteFileNoOverwriteAny` stages with `ModeWrite|ModeCreate` and no exclusive creation. `user/go/files/carry.go` chooses owner-specific stage names, yet uses the same non-exclusive open. Neither helper proves that the extraction operation owns the stage.
- **[observed]** ADR 0007's slot-79 pinned-directory operations supply the stronger shape this contract needs: no-follow lookup, exclusive create, mkdir, remove, and preserve-existing rename relative to live pins. The legacy custom file channel does not supply that containment primitive; VLFS and VirtioFS do.
- **[observed]** Kernel path depth is operation-specific. Legacy file opens cap the user-supplied whole path at 512 bytes and each component at 255 bytes, but preserve deep paths: `file_table.parse_path` validates with `max_path_len` (512), not `directory.depth_max` (8), as the depth argument; `virtio_file.open` and the host `resolveSubpath` add no component-count cap. The 8-component cap belongs to the legacy directory-snapshot/`DirectoryTable` path and to each slot-79 root or relative path. One slot-79 op-7 call can join an up-to-8-component root with up to 8 relative components, so a pin can record at most 16 volume-relative components; child mutations also refuse a joined pinned path deeper than 16.
- **[inferred]** The GOSHEET state envelope is the right workbook body: it already models exactly the state a sheet owns and already has a total decoder. It is not sufficient as a file format by itself because it has no file magic, no container version independent of the payload version, and no corruption check.

## D1. Native workbook container

The native workbook extension is **`.sheet`**, ASCII case-insensitive. The central MIME family is **`workbook`**. The spelling used for routing is the bare family name `workbook`; it is an internal Virelai type name, like `archive` and `document`, not a claim about an IANA registration.

A workbook file is exactly this byte layout:

| offset | size | meaning |
|---:|---:|---|
| 0 | 8 | ASCII magic `VLSHEET\x00` (`56 4c 53 48 45 45 54 00`) |
| 8 | 1 | container version, currently `1` |
| 9 | 4 | little-endian CRC-32/IEEE of the body bytes only |
| 13 | n | workbook body, the M142b/M152a GOSHEET envelope unchanged |

The magic deliberately fits inside `mime.HeadBytes`. The trailing NUL makes the signature unlike ordinary UTF-8 text and leaves seven free bytes in the sniff budget. Extension routing is the fallback for an empty or truncated head; magic wins over the name, as it does for every other type.

The body is not a new serialization. It is the existing GOSHEET state envelope byte-for-byte:

- reader versions: envelope versions **1 and 2**;
- writer version: envelope version **2**;
- container reader version: **1** only;
- values are never serialized; literals and formula source text are, and evaluation recreates display values after load;
- cursor, scroll, cell contents, and column formats round-trip because they are part of that envelope.

### Workbook decode rules

A workbook load is total and ordered:

1. The whole file, including the 13-byte container header, must be at most **256 KiB** (`vi.MaxFileBytes`). This is the native-document budget, not the smaller seat-state budget; session autosave may keep its own 64 KiB ceiling. The loader must distinguish an exactly-at-cap file from a silently capped read by probing one byte past the cap or learning the size before decode.
2. Bytes 0..7 must equal the workbook magic.
3. The container version must be 1. A later version is `unsupported_version`; zero or structurally impossible version data is `malformed`.
4. The file must contain the complete header and at least one body byte; otherwise `truncated`.
5. The stored CRC-32/IEEE must equal the CRC of every byte after offset 12; otherwise `crc_mismatch`.
6. The body must then pass the existing envelope decoder completely. Envelope versions 1 and 2 are accepted. A newer body version is `unsupported_version`; trailing bytes, duplicate cells, bad coordinates, short records, and other envelope violations are the shared structural refusals in D2.

There is no compression, encryption, multi-sheet bundle, macro, external reference, or embedded object in v1. Those are not silent extensions: a future format that adds them must use a new container version and a new ADR.

CSV remains an explicit export/import projection. It does not become the native format, is not sniffed as `workbook`, and continues to carry display values rather than formula text on export.

## D2. One refusal vocabulary

Both interchange implementations use this closed vocabulary. A user-facing line may add the path or member name before the reason and structured detail after it, but the reason word itself is exactly one of these lowercase tokens. Implementations must not invent per-format synonyms.

| refusal | meaning |
|---|---|
| `bad_magic` | the file was opened as this format but its fixed signature does not match |
| `truncated` | input ends before a required header, record, or payload |
| `trailing_data` | bytes remain after the single complete container structure |
| `malformed` | the container grammar is inconsistent and no narrower refusal applies |
| `unsupported_version` | the format is recognized but its version is newer than this reader |
| `unsupported_feature` | a legal format feature outside this contract is present |
| `unsupported_method` | a ZIP compression method other than stored or deflate |
| `unsupported_entry` | a ZIP entry type outside regular file/directory and not otherwise named |
| `workbook_too_large` | workbook file exceeds the workbook byte budget |
| `archive_too_large` | ZIP file exceeds the archive byte budget |
| `too_many_entries` | ZIP central-directory entry count exceeds the budget |
| `entry_too_large` | one uncompressed ZIP member exceeds the per-entry budget |
| `total_too_large` | sum of uncompressed ZIP members exceeds the total budget |
| `ratio_too_large` | one deflated member's expansion ratio exceeds the budget |
| `name_too_long` | a ZIP member name exceeds the byte budget |
| `name_too_deep` | a ZIP member path exceeds the component-depth budget |
| `name_invalid` | empty name, empty or `.` component, invalid UTF-8, NUL, or control byte |
| `absolute_name` | member name begins with `/` or is otherwise absolute |
| `parent_name` | member path contains a `..` component |
| `drive_name` | member path begins with an ASCII drive name such as `C:` |
| `backslash_name` | member name contains `\` |
| `symlink_entry` | member is a symbolic link |
| `device_entry` | member is a character/block device, FIFO, or socket |
| `duplicate_name` | two entries collide under the ZIP duplicate rule |
| `encrypted` | encryption is indicated anywhere in the archive |
| `zip64` | ZIP64 structure, sentinel, or extra field is present |
| `multi_disk` | multi-disk fields or split-archive structure is present |
| `crc_mismatch` | declared CRC does not match decoded bytes |
| `target_invalid` | extraction/create target is not an admissible writable location, or the backend cannot enforce the required containment |
| `target_exists` | a non-reusable extraction target or blocking parent already exists and extraction does not overwrite |
| `target_io` | a validated operation failed in the destination filesystem |

The wording is stable enough for receipts and tests, but the table does not make every refusal equally specific about arithmetic detail. Detail such as the offending limit, method number, or entry name belongs after the token, not inside it.

## D3. Accepted ZIP shape

ZIP support is a deliberately small reader/writer subset, not general `archive/zip` compatibility.

### Container structure

- The archive file is at most **64 MiB**. This is the tar stream precedent and prevents central-directory scanning from becoming an unbounded read.
- The end-of-central-directory record (EOCD) is structural, not a signature scan. In an accepted archive it occupies exactly the final 22 bytes, so its first byte is at `len-22` and its comment-length field is zero. A nonzero archive comment is `unsupported_feature`. Signature bytes inside member payload are data, including the payload of a stored inner `.zip`.
- Error classification may inspect EOCD candidates in rejected input, but a candidate is an EOCD only when its count, offset, and size fields decode a consistent central directory. Acceptance never uses that scan. When a validated EOCD ends before the input ends, the bytes after it are `trailing_data`. A structurally validated extra record is `unsupported_feature` unless a narrower refusal applies.
- The central directory is authoritative. There is no recovery scan for local headers and no self-extracting prefix.
- Let `cd_off` and `cd_size` be the EOCD central-directory fields. Accepted input satisfies `cd_off + cd_size == len-22`. A central record's byte length is its 46-byte fixed header plus its name, extra, and file-comment lengths. Parsing exactly the EOCD total entry count of central records from `cd_off` consumes exactly `cd_size` bytes, leaving no extra central record, gap, or padding. Nonzero disk numbers or differing this-disk/total central counts are `multi_disk`; a count that disagrees with the parsed records is `malformed`.
- For each entry, the central record's local-header offset is the start of its local byte range. That range's length is the 30-byte fixed local header plus its name length, extra length, and declared compressed size. Those ranges must exactly tile `[0, cd_off)`: the first byte of the archive belongs to a local record, every range ends at or before `cd_off`, and no overlaps or gaps exist. Overlap, impossible placement, or an unexplained hole is `malformed`. This tiling is what refuses a self-extracting prefix. An empty archive has no entries, `cd_off = 0`, `cd_size = 0`, and only the 22-byte EOCD.
- For every entry, the local header must agree with the central header on name, method, flags, CRC, compressed size, and uncompressed size. Disagreement is `malformed`.
- Data descriptors are not accepted. Their flag bit or presence is `unsupported_feature`; sizes and CRCs must already be known in the central directory. Apart from the UTF-8 name flag (bit 11), no other general-purpose flag bit is accepted; `encrypted` remains the narrower refusal for bit 0. Readers ignore non-ZIP64 extra fields as metadata they do not use; a malformed extra-field block is `malformed`, and ZIP64 remains `zip64`.
- `version needed` must be at most 20. Anything higher is `unsupported_version` unless a narrower refusal (`zip64`, `encrypted`, `unsupported_method`) already applies.

### Entries

Accepted compression methods:

| method | name | reader | writer |
|---:|---|---|---|
| 0 | stored | yes | yes |
| 8 | raw RFC 1951 deflate | yes | no in v1 |

Any other method is `unsupported_method`. Deflate member data is raw RFC 1951. The existing zlib-framed encoder must not be embedded as a ZIP member; card c (#4105) either writes stored entries or reuses/extends the raw block encoder. CRC-32 is the ZIP IEEE CRC and is checked for both stored and deflated members after decompression or copying.

Directories are entries whose canonical name ends in exactly one `/`. They carry no payload. All other accepted entries are regular files. Empty directories may round-trip; parent directories may also be implicit.

Encrypted entries are refused. ZIP64 is refused. Multi-disk archives are refused. Strong encryption, data descriptors, patched or data-segmented archives, general-purpose flags outside the accepted subset, and special entry types are refused as the narrowest applicable token from D2.

Symlinks are refused as `symlink_entry`. Character devices, block devices, FIFOs, and sockets are refused as `device_entry`. When the upper 16 bits of the external attributes carry a UNIX mode, the file-type bits are mask `0170000`: regular file is `0100000`, directory `0040000`, symlink `0120000`, character device `0020000`, block device `0060000`, FIFO `0010000`, and socket `0140000`. Any other nonzero type is `unsupported_entry`. A zero DOS-style attribute word is the ordinary cross-platform case and does not by itself imply a special file.

## D4. ZIP numeric bounds

These are hard reader and writer limits, checked before extraction writes anything:

| bound | value | refusal |
|---|---:|---|
| archive file bytes | 64 MiB | `archive_too_large` |
| central-directory entries | 512 | `too_many_entries` |
| uncompressed bytes per file entry | 2 MiB | `entry_too_large` |
| sum of uncompressed bytes over all file entries | 16 MiB | `total_too_large` |
| expansion ratio for one deflated file entry | 100:1 | `ratio_too_large` |
| member-name bytes | 255 | `name_too_long` |
| member-path depth | 8 components | `name_too_deep` |

The expansion check for one deflated file entry is exactly `uncompressed_size <= 100 * compressed_size` in widened integer arithmetic. There is no division and no rounding. A stored entry has ratio 1. A zero-length compressed representation of a zero-length file passes the ratio check and is still governed by the byte bounds. A zero compressed size with a nonzero uncompressed size is `malformed`. Directory entries do not count toward uncompressed byte totals, and a directory must declare compressed size zero, uncompressed size zero, and CRC zero.

The declared fields are necessary but not sufficient. Validation applies the limits to decoded bytes too:

- A stored file entry must declare equal compressed and uncompressed sizes. Copying must consume and produce exactly that many bytes; a mismatch is `malformed`.
- A deflate stream must consume exactly its declared compressed span and produce exactly its declared uncompressed size. Inflation uses an output cap no larger than the declared size, the per-entry budget, the remaining total budget, and the ratio-admitted output. Output past the cap is `entry_too_large`, `total_too_large`, or `ratio_too_large` when that named bound is the cap, and otherwise `malformed`.
- The in-tree inflater returns produced and consumed counts and can accept a valid stream prefix. The caller must compare both counts with the declared fields. CRC validation happens only after an exact decode and is never a substitute for either count.

The bounds are cumulative with the archive cap, not a replacement for it. Compression is never a way around the extraction budget.

## D5. ZIP member names

A member name is a relative UTF-8 path using `/` separators. The reader canonicalizes nothing by guessing; it accepts only names already inside this shape:

- no leading `/` or other absolute form (`absolute_name`);
- no `..` component (`parent_name`);
- no ASCII drive prefix in the first two bytes — ASCII letter followed by `:` — whether the name is `C:`, `C:/x`, or `C:x` (`drive_name`);
- no backslash anywhere (`backslash_name`);
- no empty component, `.` component, NUL byte, control byte, or invalid UTF-8 (`name_invalid`);
- at most 255 bytes and 8 `/`-separated components; the single directory-terminating slash is not a component.

Character classification is byte-oriented ASCII for separators, drives, controls, and case folding; non-ASCII UTF-8 is otherwise opaque name bytes. This avoids locale-dependent path behavior.

Duplicate detection is case-insensitive for ASCII letters after removing the single directory-terminating slash. Thus `A/B.TXT`, `a/b.txt`, and `a/b.txt/` all collide for duplicate purposes, while `A` and `a1` do not. The first entry does not win silently: the archive itself is invalid for extraction and browse marks the duplicate row refused as `duplicate_name`. This leaf-name check does not replace the complete file/directory tree check in D6.

## D6. Browse and extraction semantics

Browsing a ZIP is read-only, following the tar precedent. The archive appears as a virtual directory tree. Rows that violate the contract are displayed as refused rows with their D2 reason; the implementation must not turn a hostile member name into a real filesystem path during browse. A corrupt or over-bound archive may degrade the browse listing, but extraction is all-or-nothing at validation time: no partial semantic interpretation is promoted into writes.

QuickLook or inline preview may stream a regular text/image member only after the entry has passed structure, name, bound, and CRC validation. Preview never writes a temporary copy outside the normal document-write path.

Extraction uses a user-selected destination directory on a writable mounted volume. The target directory must already exist. The implementation pins that directory once through ADR 0007 slot-79 op 7, or through an equivalent contained-directory operation, before validation. That pin is the **extraction-root pin**. A mutation pin is admissible only when it is the extraction-root pin or a descendant pin reached from it by an unbroken chain of pinned operations: slot-79 op 8 for an existing child directory, or op 12 for a directory this extraction creates. Every staging, directory-creation, publication, and cleanup operation acts relative to admissible live pins at mutation time. It never re-resolves a lexical path beneath the selected root, and it never uses a volume-root, sibling, or unrelated pin even when that pin belongs to the same contained backend. Both pins of a rename must be admissible. No-follow lookup applies to every component beneath the pinned root. A symlink or special file in a path the extraction would use is `target_invalid`. A backend that cannot supply contained no-follow operations, including the legacy custom file channel, is also `target_invalid`.

This lineage rule closes the implementation-side containment hole: an implementation cannot satisfy the contract by staging in a private tree outside the selected root. The remaining boundary is object identity under concurrent namespace movement. ADR 0007 records that host-side moves of a pinned VirtioFS node are not observed, and VLFS pins follow inode identity across renames. An outside actor can move a pinned directory object after extraction pins it. The contract therefore forbids every extraction-originated operation outside the selected-root lineage, but it does not claim to prevent or roll back namespace movement by actors outside the extraction operation.

The archive's virtual root is not itself a filesystem path and is never a destination. The destination must not be inside the archive's virtual browse tree or on a read-only volume. Every resulting destination path must satisfy the admission rules of the operation that writes it: a joined guest path of at most 512 bytes including the volume prefix, a 255-byte component, and any narrower limit enforced by the selected mounted backend. One slot-79 op-7 call can pin a selected root at most 16 volume-relative components deep. D5 already caps a member at 8 components, but the joined destination path is the operative write-time bound: slot-79 child mutations refuse a pinned path deeper than 16 volume-relative components. VLFS is narrower, with a whole-path depth bound of 8. A selected root or destination path that the implementation cannot pin or mutate under these rules is `target_invalid`.

Before the first byte is written, extraction performs a complete validation pass:

1. parse and validate the central/local structure;
2. validate every member name, type, method, flag, size, and bound;
3. decompress or copy every member payload in memory-bounded form under D4's exact size and count rules, and verify every CRC;
4. build the complete destination tree, including implicit parents, compare it under the destination backend's name-equivalence rules, compute every destination path, verify the destination-directory rules, and inspect every existing object at those paths.

The destination-tree pass is complete, not leaf-only. Every explicit file and directory is a node, and every missing ancestor is an implicit directory node. The implementation must know the destination backend's name-equivalence relation or use a documented conservative superset of it. The archive's ASCII case-insensitive rule is the minimum; Unicode or normalization equivalence must be included when the backend has it. If the implementation can neither know nor conservatively cover that relation, extraction refuses `target_invalid`. On a case-insensitive backend, a regular entry named `Reports` and a file beneath `reports/` collide. Inside the archive, a file/directory type conflict or a file that is also an ancestor is `malformed`; exact duplicate names remain `duplicate_name`.

Preflight inspects every logical destination node. An existing directory may be reused only when that logical node is a directory with at least one archive member beneath it. Every regular-file target and every leaf empty-directory target must be absent. An existing regular file or directory of the wrong type at any node is `target_exists`. So is any existing regular file or directory at a file target or leaf empty-directory target. A symlink or special object remains `target_invalid` under the no-follow rule. An inspection failure is `target_io`.

Only after that pass succeeds may writes begin. This ordering means a CRC or zip-bomb failure writes nothing. Parent directories are created as needed, preserving empty directories. Each regular file is written to a stage created by exclusive create below an admissible live pin, such as slot-79 op 11 or an equivalent operation. The create operation itself must atomically reserve the stage, and extraction writes only through the handle that operation returns. The stage may be a sibling of the destination or live in a private staging directory. In either case the stage's parent pin must be admissible under the extraction-root chain. A private staging directory must itself be created by exclusive mkdir below an admissible live pin and used only by this operation. If those pins cannot be formed, extraction refuses `target_invalid`; it must not relocate staging outside the selected root. A target-derived temporary name opened with `ModeWrite|ModeCreate` is not sufficient because that open truncates an incumbent. Neither `vi.WriteFileNoOverwriteAny` nor path-based `vi.FileRename` is an extraction path unless both are reimplemented over contained pins. The stage is fsynced and closed, then published by preserve-existing rename between admissible live pins, such as slot-79 op 14. Publication never uses `WriteFileSafe` or `FileReplace`. One member is therefore not left half-written, and a target created by another actor after validation is refused rather than replaced.

Cleanup may remove only the exact stage files and staging directories whose creation returned success for this operation, and removal must use the same admissible pinned no-follow operations. If a create, rename, or transport result is unknown, cleanup must not delete the ambiguous object. A late `EEXIST` during directory creation, exclusive stage creation, or publication is `target_exists` and stops the operation.

Extraction never silently overwrites. It follows the existing GOFILES batch-paste planner rule: a statically visible non-reusable name conflict refuses the batch before the first write. Such a conflict at validation is `target_exists`, the extraction writes nothing, and no incumbent byte is replaced. Reused directories are the only exception, and only under the rule above. If a target appears after validation, the non-replacing create or publish answers `target_exists` and the operation stops instead of replacing it; earlier completed members may exist because there is no multi-file rollback. Collision is never permission to delete or replace. A filesystem failure after validation is `target_io`; the status must say the operation stopped rather than claiming success.

## D7. ZIP creation semantics

Creation writes the same subset the reader accepts, narrowed further:

- input is the user's marked files/directories in GOFILES, never rows inside an archive's read-only virtual tree;
- each marked object's base name becomes a root-level archive name, and descendants keep their relative paths beneath it;
- entries are ordered bytewise by their final archive names so output ordering is deterministic and independent of selection order;
- directory entries are explicit when the directory is empty; otherwise parents may be implicit;
- writer method is stored (method 0) only, with `version needed` 10;
- writer sets correct CRC-32, compressed size equal to uncompressed size, no data descriptor, no archive comment, no extra fields, and no ZIP64 structure;
- names are valid UTF-8 and use `/`; the writer sets the UTF-8 flag (bit 11) and no other general-purpose flag;
- DOS date/time fields are fixed to 1980-01-01 00:00:00 so identical input names and bytes produce byte-identical archives;
- the result must itself satisfy every D3-D5 bound before publication.

If any input name or subtree would violate the contract, creation refuses before writing and uses the D2 vocabulary. One implementation constraint is explicit: ADR 0007's slot-79 public errno maps both `SymlinkRejected` and access denial to `EACCES`, so when that is the only evidence a guest cannot honestly claim `symlink_entry` for a creation input. That indistinguishable input is `unsupported_entry`: the object cannot be accepted as a supported ZIP input on that backend. `symlink_entry` remains mandatory when the entry type is actually known, as it is from archive metadata or a backend that exposes the type. Creating an archive at a user-chosen existing path is an explicit replacement of that output file only after the shared save-picker/overwrite confirmation flow approves it. The output uses the same owned staging and contained no-follow publication rules as extraction, except that the confirmed output publication may use the replacing rename. A backend without those operations is `target_invalid`. This output replacement rule does not weaken D6: archive member extraction still never overwrites silently.

## D8. MIME and manifest routing

The central mime table gains one additive family:

```text
workbook
```

Its magic rule is `VLSHEET\x00`; its extension rule is `.sheet`. Existing IDs and their `String()` names do not change. GOSHEET is registered as the default workbook handler. In `image/apps.txt`, GOSHEET's `opens=` row gains `workbook`; GOFILES keeps `archive`.

`mime.Spelling` distinguishes archive subformats where the bytes already do so:

- ZIP local-header or empty-archive EOCD magic spells `archive/zip`;
- gzip magic spells `archive/gzip`;
- other archive-family input remains bare `archive`.

These spellings remain underneath the existing `archive` family for manifest routing, so GOFILES does not need a new opens family and no existing gate marker changes. The workbook spelling is bare `workbook` because v1 has no workbook subtypes.

CSV remains text. The presence of a `.sheet` file must not change how `.csv` imports or exports are invoked.

## D9. Card split and acceptance

This card (#4103) lands:

- this ADR;
- the `workbook` MIME family, magic/extension routing, subtype spellings, and host tests in `user/go/mime`;
- the `opens=` manifest rows in `image/apps.txt`.

Acceptance here is exactly:

```sh
cd user/go && go test ./mime
just verify-portable
just verify-coordination
```

Card b (#4104) implements workbook open/save against D1, D2, and D8: golden bytes, corrupt-file refusals, version refusal, round-trip, CSV coexistence, crash-safe publish, and conflict handling. Card c (#4105) implements ZIP browse/extract/create against D2-D7, including a hostile corpus covering every refusal row it can construct and positive round-trips through real guest writes. Card d (#4106) owns PDF/ADR 0040. Card e (#4107) owns the end-to-end journey.

## Consequences

- Adding `workbook` is additive: existing sniff answers, gate strings, and archive routing remain stable.
- The workbook body does not fork from session state. If the sheet model changes, the app-owned state versioning rules in ADR 0033's M125a amendment continue to govern the body; the container version changes only when the framing itself changes.
- The checksummed container makes random corruption a named refusal instead of silent data entry. CRC-32 is corruption detection, not authentication; interchange remains data, not a trusted signature boundary.
- Stored-only writing makes v1 archives larger, but it removes any writer dependency on a compressor and keeps create deterministic. Readers still accept deflate because that is the common interchange case.
- Refusing common ZIP features means some real-world archives will not open. That is intentional: unsupported features fail by name instead of being half-interpreted. A future card can widen the subset only by amending this ADR and its hostile corpus.
- No third-party code or data is adopted by this contract card. CRC-32 uses the Go standard library already present in the guest dependency set; the formats are implemented in-tree.

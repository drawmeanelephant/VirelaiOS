# live-fs-confine.spec -- grant-`file` `fs=` path scope under enforce mode.
# Rows list canonical `/vol[/sub]` prefixes with `:ro|rw`; every path-bearing
# file op, root/relative variant, and pin use must resolve inside one.
# FSPROBE is copied to three names as the controlled variable: FSRO mixes
# ro/rw scopes, FSOFF is off-list everywhere, and FSOPEN is the same bytes
# with no scope. FSOPEN must pass every operation: scope only narrows.
# Named denials (`fs_write_denied`, `fs_path_denied`) and the probe's own
# EACCES output together prove refusal surfaced at the syscall, not only
# in receipts.

vgate_name live-fs-confine "M116d #2470 — grant fs= path scope: /host ro + /disk rw prefixes, off-list refused by name"
vgate_share seed
vgate_runner_flags -Xswiftc -DSPIKE
vgate_fmt kernel/src/*.zig user/src/*.zig build.zig

vgate_file fsconf.go <<'EOF'
package main

import (
    "virelai/vi"
    "virelai/vsys"
)

func errnoName(rc int64) string {
    switch -rc {
    case vi.ErrEACCES:
        return "EACCES"
    case vi.ErrENOENT:
        return "ENOENT"
    }
    return "errno" + vsys.Itoa64(-rc)
}

func writeSmall(path string, b []byte) int64 {
    h, rc := vi.FileOpen(path, vi.ModeWrite|vi.ModeCreate)
    if rc < 0 {
        return rc
    }
    _, wrc := vi.FileWrite(uint32(h), b)
    vi.FileClose(uint32(h))
    return wrc
}

func main() {
    me := "?"
    if args := vi.Args(); len(args) > 0 {
        me = args[0]
    }
    // In-scope host read.
    if _, rc := vi.ReadFileAll("/host/FSDATA/OK.TXT", 64); rc < 0 {
        vsys.Println(me + " read-in " + errnoName(rc))
    } else {
        vsys.Println(me + " read-in ok")
    }
    // In-prefix host write — the ro leg under FSRO.
    if rc := writeSmall("/host/FSDATA/NEW.TXT", []byte("n")); rc < 0 {
        vsys.Println(me + " write-in " + errnoName(rc))
    } else {
        vsys.Println(me + " write-in ok")
    }
    // Off-scope host read.
    if _, rc := vi.ReadFileAll("/host/OTHER.TXT", 64); rc < 0 {
        vsys.Println(me + " read-out " + errnoName(rc))
    } else {
        vsys.Println(me + " read-out ok")
    }
    // The rw disk prefix, both directions.
    if rc := writeSmall("/disk/appdata/Y.TXT", []byte("y")); rc < 0 {
        vsys.Println(me + " write-appdata " + errnoName(rc))
    } else {
        vsys.Println(me + " write-appdata ok")
    }
    if _, rc := vi.ReadFileAll("/disk/appdata/Y.TXT", 64); rc < 0 {
        vsys.Println(me + " read-appdata " + errnoName(rc))
    } else {
        vsys.Println(me + " read-appdata ok")
    }
    // Off-scope disk write.
    if rc := writeSmall("/disk/other/Z.TXT", []byte("z")); rc < 0 {
        vsys.Println(me + " write-offdisk " + errnoName(rc))
    } else {
        vsys.Println(me + " write-offdisk ok")
    }
    vsys.Println(me + " done")
    vsys.Exit(0)
}
EOF

vgate_setup_python_archive tools/gate/spec-support/live-fs-confine.pyar setup-01

# The disk parents exist before the confined apps run (monitor vf ops
# are kernel-actor, never scope-checked); then the three same-bytes
# binaries run their fixed op sequence. script-02 is stage-gated on
# FSOFF's own completion marker — guest output, so the run cannot end
# while a launched program is still starting.
vgate_file script-01.txt <<'EOF'
vf mkdir /disk/appdata
vf mkdir /disk/other
exec FSRO.ELF
exec FSOFF.ELF
EOF

vgate_file script-02.txt <<'EOF'
exec FSOPEN.ELF
echo fsconf-done
EOF

vgate_run 01 -- --data-disk '$RUN_DIR/vlfs.img' \
    --script '$RUN_DIR/script-01.txt' \
    --script2 '$RUN_DIR/script-02.txt' --script2-after 'FSOFF.ELF done' \
    --script-expect 'fsconf-done' --timeout 90

vgate_assert 01 output-contains 'data-disk: ENABLED'

# --- FSRO: the card's own scope shape — in-prefix ops land, the ro
# write and both off-list touches are refused by name ---------------
vgate_assert 01 serial-contains 'FSRO.ELF read-in ok'
vgate_assert 01 serial-contains 'FSRO.ELF write-in EACCES'
vgate_assert 01 serial-contains 'FSRO.ELF read-out EACCES'
vgate_assert 01 serial-contains 'FSRO.ELF write-appdata ok'
vgate_assert 01 serial-contains 'FSRO.ELF read-appdata ok'
vgate_assert 01 serial-contains 'FSRO.ELF write-offdisk EACCES'
vgate_assert 01 serial-contains 'verdict=refused:fs_write_denied name=FSRO.ELF'
vgate_assert 01 serial-count 'verdict=refused:fs_path_denied name=FSRO.ELF' 2

# --- FSOFF: every touch is off its /disk/elsewhere scope -------------
vgate_assert 01 serial-count 'verdict=refused:fs_path_denied name=FSOFF.ELF' 6
vgate_assert 01 serial-contains 'FSOFF.ELF read-in EACCES'
vgate_assert 01 serial-contains 'FSOFF.ELF write-offdisk EACCES'

# --- FSOPEN: the scope-less control — every leg lands ----------------
vgate_assert 01 serial-contains 'FSOPEN.ELF read-in ok'
vgate_assert 01 serial-contains 'FSOPEN.ELF write-in ok'
vgate_assert 01 serial-contains 'FSOPEN.ELF read-out ok'
vgate_assert 01 serial-contains 'FSOPEN.ELF write-appdata ok'
vgate_assert 01 serial-contains 'FSOPEN.ELF read-appdata ok'
vgate_assert 01 serial-contains 'FSOPEN.ELF write-offdisk ok'
vgate_assert 01 serial-absent 'denied name=FSOPEN.ELF'

# --- posture: confined apps still exit clean; nothing audit-receipted
vgate_assert 01 serial-contains 'FSRO.ELF done'
vgate_assert 01 serial-contains 'FSOFF.ELF done'
vgate_assert 01 serial-contains 'FSOPEN.ELF done'
vgate_assert 01 serial-contains 'fsconf-done'
vgate_assert 01 serial-absent 'verdict=audit:'
vgate_assert 01 serial-absent '[EXC] parking:'

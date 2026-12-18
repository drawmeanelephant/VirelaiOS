package main

import (
	"virelai/shlib"
	"virelai/vi"
)

func storageTopic(mounts []vi.Mount, rc int64) shlib.HelpRow {
	host, disk := "/host: persistence unknown", "/disk: persistence unknown"
	if rc >= 0 {
		for _, m := range mounts {
			switch {
			case m.Name == "host" && m.Kind == vi.MountKindShare:
				host = storageLocation(m, "Mac share")
			case m.Name == "disk" && m.Kind == vi.MountKindVLFS:
				disk = storageLocation(m, "persistent guest disk")
			}
		}
	}
	return shlib.HelpRow{
		Name:  "storage",
		Group: "guides",
		Usage: "Save before leaving",
		Blurb: host + "; " + disk,
		Notes: "Use only available, writable locations. A profile normally shares its Mac folder at /host. Return with the same share and disk to find saved files.\n\n" +
			"Save writes a document to a file. Workspace restore reopens windows. It does not save your edits. Treat unsaved changes as temporary.\n\n" +
			"To leave: save your work and wait for saves to finish. In the Mac VM window, choose Quit VirelaiOS (Cmd-Q).",
	}
}

func storageLocation(m vi.Mount, description string) string {
	label := "/" + m.Name + ": "
	switch {
	case m.State == vi.MountNotMounted:
		return label + "not mounted"
	case !m.Mounted():
		return label + "persistence unknown"
	case m.ReadOnly:
		return label + description + " (read-only)"
	default:
		return label + description
	}
}

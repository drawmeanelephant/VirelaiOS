package shlib

import (
	"virelai/chords"
	"virelai/desktop"
)

// RecoveryGuides serves both the Help browser and a shell without Help.
func RecoveryGuides(seat desktop.Snapshot) []HelpRow {
	switchKey := seat.Switch
	launcher := ""
	if seat.Manager == desktop.Go {
		launcher = seat.Launcher
		for _, row := range chords.Global.SeatRows() {
			if row.Action == "cycle-focus" {
				switchKey = row.Chord.String()
				break
			}
		}
	}
	open := func(bin string) string {
		for _, app := range seat.Apps {
			if app.Bin == bin && app.Label != "" && len(app.Args) == 0 {
				if launcher != "" {
					return "Press " + launcher + ", type " + app.Label + " and press Enter."
				}
				return "In the shell, run exec " + bin + "."
			}
		}
		return ""
	}
	window := "No window switch shortcut is known here. In the shell, type orient to list available actions."
	terminal := "In the shell, type pwd to see your current folder."
	if switchKey != "" {
		window = "Press " + switchKey + " to switch windows. Repeat until the missing window comes into focus."
		terminal = "Use " + switchKey + " to look for an open Terminal or shell prompt."
	}
	apps := "In the shell, type orient to list known apps and actions."
	if launcher != "" {
		apps = "Press " + launcher + " to open Apps. Type part of the app name to narrow the list."
	}
	if start := open("GOTERM.ELF"); start != "" {
		terminal += " Need a new prompt? " + start
	}
	appearance := "Settings is not listed here. In the shell, type orient to check available apps."
	if start := open("GOSET.ELF"); start != "" {
		appearance = start + " In Settings, click the theme row to cycle through presets. Look for the new theme name."
	}
	welcome := "The guided tour is unavailable here. Type orient in the shell to see this desktop's actions."
	if launcher != "" && open("GOWELCOME.ELF") != "" {
		welcome = "Type orient start in the shell to reopen the Welcome tour. Its starting choices appear even after dismissal."
	}
	return []HelpRow{
		{Name: "Lost window", Group: "guides", Usage: "Find a missing window or tab", Blurb: window,
			Notes: "If the window was closed, use the Missing app guide to find the app again."},
		{Name: "Missing app", Group: "guides", Usage: "Can't find an app", Blurb: apps,
			Notes: "If it is not listed, check the spelling. In the shell, type help for commands you can use instead."},
		{Name: "Back to Terminal", Group: "guides", Usage: "Return to Terminal or the shell", Blurb: terminal,
			Notes: "If Terminal is unavailable, use an existing shell. Type help to list commands."},
		{Name: "Change appearance", Group: "guides", Usage: "Change theme, light or dark colors", Blurb: appearance,
			Notes: "If Settings is unavailable or a change fails, keep the current theme."},
		{Name: "Reopen Welcome", Group: "guides", Usage: "Restart the tour after dismissal", Blurb: welcome,
			Notes: "If Welcome cannot open, use help desktop in the shell to list available actions."},
	}
}

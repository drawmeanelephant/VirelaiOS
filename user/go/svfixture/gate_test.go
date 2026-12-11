package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"testing"
)

func pythonArchiveAssertion(t *testing.T, specPath, tag string) string {
	t.Helper()
	spec, err := os.ReadFile(specPath)
	if err != nil {
		t.Fatal(err)
	}
	prefix := "vgate_assert " + tag + " python-archive "
	for _, line := range strings.Split(string(spec), "\n") {
		if !strings.HasPrefix(line, prefix) {
			continue
		}
		fields := strings.Fields(line)
		if len(fields) != 5 {
			t.Fatalf("malformed python-archive assertion: %q", line)
		}
		cmd := exec.Command("python3", "../../../tools/gate/pyarchive.py", "extract", "../../../"+fields[3], fields[4])
		out, err := cmd.CombinedOutput()
		if err != nil {
			t.Fatalf("extract %s %s: %v\n%s", fields[3], fields[4], err, out)
		}
		return string(out)
	}
	t.Fatalf("%s assertion missing", tag)
	return ""
}

func TestResourceGateAssertionRejectsBrokenEvidence(t *testing.T) {
	script := pythonArchiveAssertion(t, "../../../tools/gate/specs/live-supervise.spec", "resource1")
	for _, mode := range []string{"healthy", "wrong-cpu-status", "missing-restart", "short-tail"} {
		t.Run(mode, func(t *testing.T) {
			run := t.TempDir()
			share := filepath.Join(run, "share")
			for _, dir := range []string{share, filepath.Join(share, "APPLOG"), filepath.Join(share, "CRASH"), filepath.Join(share, "INIT"), filepath.Join(run, "artifacts")} {
				if err := os.Mkdir(dir, 0700); err != nil {
					t.Fatal(err)
				}
			}
			write := func(path string, body []byte) {
				t.Helper()
				if err := os.WriteFile(filepath.Join(run, path), body, 0600); err != nil {
					t.Fatal(err)
				}
			}
			var serial strings.Builder
			now := int64(1e9)
			serial.WriteString("init: seated\n")
			switched := false
			for _, svc := range []struct {
				name, stem string
				status     int
			}{{"memuncoop", "SVFIXMEM", 140}, {"cpuuncoop", "SVFIXCPU", 141}} {
				if svc.name == "cpuuncoop" && !switched {
					serial.WriteString("vf: mv INIT/CPU.JSON -> INIT/SERVICES.JSON ok\n")
					serial.WriteString("init: reload applied\n")
					switched = true
				}
				status := svc.status
				if mode == "wrong-cpu-status" && svc.name == "cpuuncoop" {
					status = 140
				}
				for i := 0; i < 3; i++ {
					serial.WriteString(fmt.Sprintf("svc: start name=%s pid=%d t_ns=%d\n", svc.name, 10+i, now))
					now += 1e9
					serial.WriteString(fmt.Sprintf("procs %s.ELF exited status=%d\n", svc.stem, status))
					serial.WriteString(fmt.Sprintf("svc: exit name=%s status=%d t_ns=%d\n", svc.name, status, now))
					if i < 2 && mode != "missing-restart" {
						serial.WriteString(fmt.Sprintf("svc: backoff name=%s k=%d delay_s=1 t_ns=%d\n", svc.name, i+1, now))
						now += 1e9
					}
				}
				serial.WriteString(fmt.Sprintf("svc: failed name=%s reason=restart-limit t_ns=%d\n", svc.name, now))
			}
			serial.WriteString("procs: id=1 name=SVFIXMEM.ELF uid=0 caps=0 state=exited task=- stack=0x0 exit=140\n")
			serial.WriteString("procs: id=2 name=SVFIXCPU.ELF uid=0 caps=0 state=exited task=- stack=0x0 exit=141\n")
			write("serial.log", []byte(serial.String()))
			tail := make([]byte, 512)
			for i := range tail {
				tail[i] = 'x'
			}
			copy(tail[502:], " fill-end\n")
			if mode == "short-tail" {
				tail = tail[:511]
			}
			for _, stem := range []string{"SVFIXMEM", "SVFIXCPU"} {
				write(filepath.Join("share", "APPLOG", stem+".TAIL"), tail)
				write(filepath.Join("share", "CRASH", stem+".TXT"), []byte("x"))
			}
			cmd := exec.Command("python3", "-c", script)
			cmd.Dir = run
			cmd.Env = append(os.Environ(), "RUN_DIR="+run, "VG_SHARE="+share,
				"VG_SER="+filepath.Join(run, "serial.log"), "VG_TAG=resource1", "VIRELAI_GATE_SUFFIX=")
			out, err := cmd.CombinedOutput()
			if (err == nil) != (mode == "healthy") {
				t.Fatalf("mode %s: err=%v\n%s", mode, err, out)
			}
		})
	}
}

// These are host tests of the spec's actual Python assertion, not VZ evidence.
// The synthetic healthy transcript must pass; missing restarts, zero backoff,
// and missing receipt bytes must each fail that same assertion.
func TestGateAssertionRejectsBrokenEvidence(t *testing.T) {
	script := pythonArchiveAssertion(t, "../../../tools/gate/specs/live-supervise.spec", "01")
	spec, err := os.ReadFile("../../../tools/gate/specs/live-supervise.spec")
	if err != nil {
		t.Fatal(err)
	}
	// Share the spec's kill targets instead of duplicating its pinned PIDs.
	killTargets := regexp.MustCompile(`--send-text 'kill (\d+)'`).FindAllStringSubmatch(string(spec), -1)
	if len(killTargets) != 7 {
		t.Fatalf("want six restart kill targets and one never kill target, got %d", len(killTargets))
	}
	for _, mode := range []string{"healthy", "no-restarts", "no-backoff", "no-receipt"} {
		t.Run(mode, func(t *testing.T) {
			run := t.TempDir()
			share := filepath.Join(run, "share")
			if err := os.Mkdir(share, 0700); err != nil {
				t.Fatal(err)
			}
			if err := os.Mkdir(filepath.Join(run, "artifacts"), 0700); err != nil {
				t.Fatal(err)
			}
			var serial strings.Builder
			now := int64(1e9)
			serial.WriteString(fmt.Sprintf("svc: start name=SVFIX-RESTART pid=%s t_ns=%d\n", killTargets[0][1], now))
			write := func(path, body string) {
				t.Helper()
				if err := os.WriteFile(filepath.Join(run, path), []byte(body), 0600); err != nil {
					t.Fatal(err)
				}
			}
			write("client-launch.out", "svfixture: ready mode=restart n=1")
			for i, delay := range []int64{2, 4, 8, 8, 8} {
				serial.WriteString(fmt.Sprintf("svfixture: ready mode=restart n=%d\nkill: SVFIXCH.ELF armed\n", i+1))
				now += 1e9
				serial.WriteString(fmt.Sprintf("svc: exit name=SVFIX-RESTART status=137 t_ns=%d\n", now))
				serial.WriteString(fmt.Sprintf("svc: backoff name=SVFIX-RESTART k=%d delay_s=%d t_ns=%d\n", i+1, delay, now))
				if mode != "no-backoff" {
					now += delay * 1e9
				}
				serial.WriteString(fmt.Sprintf("svc: start name=SVFIX-RESTART pid=%s t_ns=%d\n", killTargets[i+1][1], now))
				write(fmt.Sprintf("client-kill%d.out", i+1), fmt.Sprintf("svc: backoff name=SVFIX-RESTART k=%d ", i+1))
			}
			serial.WriteString("svfixture: ready mode=restart n=6\nkill: SVFIXCH.ELF armed\n")
			now += 1e9
			serial.WriteString(fmt.Sprintf("svc: exit name=SVFIX-RESTART status=137 t_ns=%d\n", now))
			serial.WriteString(fmt.Sprintf("svc: failed name=SVFIX-RESTART reason=restart-limit t_ns=%d\n", now))
			serial.WriteString(fmt.Sprintf("svc: start name=SVFIX-NEVER pid=%s t_ns=%d\n", killTargets[6][1], now))
			serial.WriteString("svfixture: ready mode=never n=1\nkill: SVFIXNV.ELF armed\n")
			serial.WriteString(fmt.Sprintf("svc: exit name=SVFIX-NEVER status=137 t_ns=%d\n", now+1e9))
			serial.WriteString("svfixture: complete\n")
			write("client-kill6.out", "svc: failed name=SVFIX-RESTART reason=restart-limit ")
			write("client-never.out", "svfixture: complete")
			body := serial.String()
			if mode == "no-restarts" {
				body = body[:strings.Index(body, "svc: backoff")]
			}
			write("serial.log", body)
			if mode != "no-receipt" {
				write("share/SVFIX5.TXT", "app=SVFIXCH\noutcome=restart=5/5 status=137 backoff_s=8\nlast-log:\n")
			}
			cmd := exec.Command("python3", "-c", script)
			cmd.Dir = run
			cmd.Env = append(os.Environ(), "RUN_DIR="+run, "VG_SHARE="+share,
				"VG_SER="+filepath.Join(run, "serial.log"), "VIRELAI_GATE_SUFFIX=")
			out, err := cmd.CombinedOutput()
			if (err == nil) != (mode == "healthy") {
				t.Fatalf("mode %s: err=%v\n%s", mode, err, out)
			}
		})
	}
}

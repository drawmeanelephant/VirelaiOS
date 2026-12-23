package main

// rpc_contract_test.go — M245d (#4277): the app-facing WM_RPC contract in
// docs/app-authoring.md must match the two dispatch paths in the code.
//
// The test reads the guide tables and parses the Go sources (serviceRPC's
// dedicated checks, applyRPC's switch, and the constants in vi and this
// package, including locally defined wmKind* constants). It does not keep a
// second copy of the dispatch table: a kind added or removed in code, or a
// new vi.WmRpcKind constant, fails here until the guide is updated.

import (
	"go/ast"
	"go/parser"
	"go/token"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"testing"
)

func goFilesInDir(t *testing.T, dir string) []string {
	t.Helper()
	entries, err := os.ReadDir(dir)
	if err != nil {
		t.Fatalf("read %s: %v", dir, err)
	}
	var out []string
	for _, e := range entries {
		n := e.Name()
		if e.IsDir() || !strings.HasSuffix(n, ".go") || strings.HasSuffix(n, "_test.go") || strings.HasPrefix(n, ".") {
			continue
		}
		out = append(out, filepath.Join(dir, n))
	}
	return out
}

func parseConsts(t *testing.T, files []string) map[string]uint8 {
	t.Helper()
	fset := token.NewFileSet()
	out := map[string]uint8{}
	for _, f := range files {
		file, err := parser.ParseFile(fset, f, nil, 0)
		if err != nil {
			t.Fatalf("parse %s: %v", f, err)
		}
		ast.Inspect(file, func(n ast.Node) bool {
			decl, ok := n.(*ast.GenDecl)
			if !ok || decl.Tok != token.CONST {
				return true
			}
			for _, spec := range decl.Specs {
				vs, ok := spec.(*ast.ValueSpec)
				if !ok || len(vs.Names) != len(vs.Values) {
					continue
				}
				for i, name := range vs.Names {
					lit, ok := vs.Values[i].(*ast.BasicLit)
					if !ok || lit.Kind != token.INT {
						continue
					}
					v, err := strconv.ParseUint(lit.Value, 0, 8)
					if err != nil {
						continue
					}
					out[name.Name] = uint8(v)
				}
			}
			return true
		})
	}
	return out
}

func rpcConstValue(t *testing.T, e ast.Expr, viConsts, localConsts map[string]uint8) uint8 {
	t.Helper()
	switch x := e.(type) {
	case *ast.ParenExpr:
		return rpcConstValue(t, x.X, viConsts, localConsts)
	case *ast.BasicLit:
		v, err := strconv.ParseUint(x.Value, 0, 8)
		if err != nil {
			t.Fatalf("kind literal %q: %v", x.Value, err)
		}
		return uint8(v)
	case *ast.Ident:
		v, ok := localConsts[x.Name]
		if !ok {
			t.Fatalf("dispatch references unknown local constant %q", x.Name)
		}
		return v
	case *ast.SelectorExpr:
		pkg, ok := x.X.(*ast.Ident)
		if !ok || pkg.Name != "vi" {
			t.Fatalf("dispatch references unsupported selector")
		}
		v, ok := viConsts[x.Sel.Name]
		if !ok {
			t.Fatalf("dispatch references unknown vi constant %q", x.Sel.Name)
		}
		return v
	default:
		t.Fatalf("unsupported kind expression %T", e)
		return 0
	}
}

func reqKindExpr(e ast.Expr) bool {
	sel, ok := e.(*ast.SelectorExpr)
	if !ok {
		return false
	}
	id, ok := sel.X.(*ast.Ident)
	return ok && id.Name == "req" && sel.Sel.Name == "Kind"
}

func callHandlerName(stmt ast.Stmt) string {
	es, ok := stmt.(*ast.ExprStmt)
	if !ok {
		return ""
	}
	call, ok := es.X.(*ast.CallExpr)
	if !ok {
		return ""
	}
	id, ok := call.Fun.(*ast.Ident)
	if !ok {
		return ""
	}
	return id.Name
}

// rpcDispatchFromCode parses serviceRPC and applyRPC and returns the
// dedicated-handler kinds and the applyRPC switch kinds, resolved to bytes.
func rpcDispatchFromCode(t *testing.T, pkgDir string) (dedicated map[uint8]string, applied map[uint8]bool) {
	t.Helper()
	fset := token.NewFileSet()
	viConsts := parseConsts(t, goFilesInDir(t, filepath.Join(pkgDir, "..", "vi")))
	localConsts := parseConsts(t, goFilesInDir(t, pkgDir))

	interop, err := parser.ParseFile(fset, filepath.Join(pkgDir, "interop.go"), nil, 0)
	if err != nil {
		t.Fatalf("parse interop.go: %v", err)
	}
	dedicated = map[uint8]string{}
	applied = map[uint8]bool{}
	foundService, foundApply := false, false
	for _, decl := range interop.Decls {
		fn, ok := decl.(*ast.FuncDecl)
		if !ok || fn.Body == nil {
			continue
		}
		switch fn.Name.Name {
		case "serviceRPC":
			foundService = true
			ast.Inspect(fn.Body, func(n ast.Node) bool {
				ifs, ok := n.(*ast.IfStmt)
				if !ok {
					return true
				}
				be, ok := ifs.Cond.(*ast.BinaryExpr)
				if !ok || be.Op != token.EQL || !reqKindExpr(be.X) {
					return true
				}
				kind := rpcConstValue(t, be.Y, viConsts, localConsts)
				handler := ""
				for _, stmt := range ifs.Body.List {
					if h := callHandlerName(stmt); h != "" {
						handler = h
						break
					}
				}
				if handler == "" {
					t.Fatalf("serviceRPC kind %d branch has no handler call", kind)
				}
				dedicated[kind] = handler
				return true
			})
		case "applyRPC":
			foundApply = true
			ast.Inspect(fn.Body, func(n ast.Node) bool {
				sw, ok := n.(*ast.SwitchStmt)
				if !ok || sw.Tag == nil {
					return true
				}
				for _, stmt := range sw.Body.List {
					cc, ok := stmt.(*ast.CaseClause)
					if !ok {
						continue
					}
					for _, e := range cc.List {
						kind := rpcConstValue(t, e, viConsts, localConsts)
						if applied[kind] {
							t.Fatalf("applyRPC lists kind %d more than once", kind)
						}
						applied[kind] = true
					}
				}
				return true
			})
		}
	}
	if !foundService || !foundApply {
		t.Fatalf("serviceRPC found=%v applyRPC found=%v", foundService, foundApply)
	}
	for k := range applied {
		if _, dup := dedicated[k]; dup {
			t.Fatalf("kind %d is handled by both a dedicated handler and applyRPC", k)
		}
	}
	// Every locally defined wmKind* constant must be part of a dispatch path.
	for name, v := range localConsts {
		if !strings.HasPrefix(name, "wmKind") {
			continue
		}
		if _, ok := dedicated[v]; !ok && !applied[v] {
			t.Errorf("local constant %s = %d is not dispatched by either path", name, v)
		}
	}
	return dedicated, applied
}

type rpcGuideRow struct {
	kind   uint8
	name   string
	path   string
	caller string
	reply  string
	mean   string
	dir    string
}

func cleanCell(s string) string {
	return strings.Trim(strings.TrimSpace(s), "`")
}

func parseGuideTables(t *testing.T, path string) (supported, refused, opposite []rpcGuideRow) {
	t.Helper()
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatalf("read guide: %v", err)
	}
	type colMap map[string]int
	var table string
	var cols colMap
	parseKind := func(s string) uint8 {
		v, err := strconv.ParseUint(cleanCell(s), 10, 8)
		if err != nil {
			t.Fatalf("guide kind %q: %v", s, err)
		}
		return uint8(v)
	}
	cell := func(cells []string, name string) string {
		i, ok := cols[name]
		if !ok || i >= len(cells) {
			t.Fatalf("%s table missing column %q in row %v", table, name, cells)
		}
		return cleanCell(cells[i])
	}
	for _, line := range strings.Split(string(raw), "\n") {
		line = strings.TrimSpace(line)
		if !strings.HasPrefix(line, "|") {
			table, cols = "", nil
			continue
		}
		cells := strings.Split(strings.Trim(line, "|"), "|")
		for i := range cells {
			cells[i] = strings.TrimSpace(cells[i])
		}
		if len(cells) > 1 && strings.Trim(cells[1], "-: ") == "" && strings.HasPrefix(cells[0], "---") {
			continue
		}
		if cols == nil {
			cols = colMap{}
			for i, h := range cells {
				cols[cleanCell(h)] = i
			}
			switch {
			case hasAll(cols, "Kind", "Path", "Caller", "Reply", "Meaning"):
				table = "supported"
			case hasAll(cols, "Kind", "Direction", "Meaning"):
				table = "opposite"
			case hasAll(cols, "Kind", "Reply", "Meaning"):
				table = "refused"
			default:
				t.Fatalf("unrecognised table header %v", cells)
			}
			continue
		}
		switch table {
		case "supported":
			if len(cells) != 6 {
				t.Fatalf("supported row has %d cells: %v", len(cells), cells)
			}
			supported = append(supported, rpcGuideRow{
				kind: parseKind(cell(cells, "Kind")), name: cell(cells, "Name"),
				path: cell(cells, "Path"), caller: cell(cells, "Caller"),
				reply: cell(cells, "Reply"), mean: cell(cells, "Meaning"),
			})
		case "refused":
			if len(cells) != 4 {
				t.Fatalf("refused row has %d cells: %v", len(cells), cells)
			}
			refused = append(refused, rpcGuideRow{
				kind: parseKind(cell(cells, "Kind")), name: cell(cells, "Name"),
				reply: cell(cells, "Reply"), mean: cell(cells, "Meaning"),
			})
		case "opposite":
			if len(cells) != 4 {
				t.Fatalf("opposite row has %d cells: %v", len(cells), cells)
			}
			opposite = append(opposite, rpcGuideRow{
				kind: parseKind(cell(cells, "Kind")), name: cell(cells, "Name"),
				dir: cell(cells, "Direction"), mean: cell(cells, "Meaning"),
			})
		default:
			t.Fatalf("row outside a recognised table: %v", cells)
		}
	}
	if len(supported) == 0 || len(refused) == 0 || len(opposite) == 0 {
		t.Fatalf("guide tables missing: supported=%d refused=%d opposite=%d", len(supported), len(refused), len(opposite))
	}
	return supported, refused, opposite
}

func hasAll(cols map[string]int, names ...string) bool {
	for _, n := range names {
		if _, ok := cols[n]; !ok {
			return false
		}
	}
	return true
}

func TestRPCGuideMatchesDispatch(t *testing.T) {
	pkgDir, err := os.Getwd()
	if err != nil {
		t.Fatalf("getwd: %v", err)
	}
	dedicated, applied := rpcDispatchFromCode(t, pkgDir)
	supported, refused, opposite := parseGuideTables(t, filepath.Join(pkgDir, "..", "..", "..", "docs", "app-authoring.md"))

	handled := map[uint8]bool{}
	for k := range applied {
		handled[k] = true
	}
	for k := range dedicated {
		handled[k] = true
	}

	// Supported table: exact kind set, exact path per kind, and non-empty
	// caller/reply/meaning columns.
	seen := map[uint8]bool{}
	for _, r := range supported {
		if seen[r.kind] {
			t.Errorf("supported table lists kind %d twice", r.kind)
		}
		seen[r.kind] = true
		if !handled[r.kind] {
			t.Errorf("supported table lists kind %d (%s) which the seat does not dispatch", r.kind, r.name)
			continue
		}
		if handler, ok := dedicated[r.kind]; ok {
			want := "dedicated " + handler
			if r.path != want {
				t.Errorf("kind %d path = %q, want %q", r.kind, r.path, want)
			}
		} else if r.path != "applyRPC" {
			t.Errorf("kind %d path = %q, want applyRPC", r.kind, r.path)
		}
		if r.name == "" || r.caller == "" || r.reply == "" || r.mean == "" {
			t.Errorf("kind %d has an empty guide column: %+v", r.kind, r)
		}
	}
	for k := range handled {
		if !seen[k] {
			t.Errorf("kind %d is dispatched in code but missing from the supported table", k)
		}
	}
	for k, h := range dedicated {
		if !seen[k] {
			t.Errorf("dedicated handler %s (kind %d) is missing from the supported table", h, k)
		}
	}

	// Opposite-direction kinds are wire vocabulary, pinned by name: the
	// seat sends them as notices and must not list them as requests.
	oppositeWant := map[uint8]string{15: "settings_changed", 23: "progress_cancel", 25: "drag_drop"}
	viConsts := parseConsts(t, goFilesInDir(t, filepath.Join(pkgDir, "..", "vi")))
	for k, name := range oppositeWant {
		if viConsts[oppositeConstName(name)] != k {
			t.Errorf("opposite-direction name %s does not resolve to kind %d in vi", name, k)
		}
	}
	oppSeen := map[uint8]bool{}
	for _, r := range opposite {
		if oppSeen[r.kind] {
			t.Errorf("opposite table lists kind %d twice", r.kind)
		}
		oppSeen[r.kind] = true
		wantName, ok := oppositeWant[r.kind]
		if !ok {
			t.Errorf("opposite table lists kind %d (%s) which is not a pinned seat-to-app notice", r.kind, r.name)
			continue
		}
		if r.name != wantName {
			t.Errorf("opposite kind %d name = %q, want %q", r.kind, r.name, wantName)
		}
		if r.dir == "" || r.mean == "" {
			t.Errorf("opposite kind %d has an empty guide column: %+v", r.kind, r)
		}
		if handled[r.kind] {
			t.Errorf("kind %d is both dispatched as a request and listed as opposite-direction", r.kind)
		}
	}
	for k := range oppositeWant {
		if !oppSeen[k] {
			t.Errorf("opposite-direction kind %d is missing from the guide table", k)
		}
	}

	// Refused table: every known wire request kind that is not handled and
	// not an opposite-direction notice must appear here, and nothing else.
	requestKinds := map[uint8]bool{}
	for name, v := range viConsts {
		if !strings.HasPrefix(name, "WmRpcKind") {
			continue
		}
		if _, isOpp := oppositeWant[v]; isOpp {
			continue
		}
		requestKinds[v] = true
	}
	// Local request kinds (wmKind*) join the wire vocabulary too.
	localConsts := parseConsts(t, goFilesInDir(t, pkgDir))
	for name, v := range localConsts {
		if strings.HasPrefix(name, "wmKind") {
			requestKinds[v] = true
		}
	}
	refSeen := map[uint8]bool{}
	for _, r := range refused {
		if refSeen[r.kind] {
			t.Errorf("refused table lists kind %d twice", r.kind)
		}
		refSeen[r.kind] = true
		if handled[r.kind] {
			t.Errorf("refused table lists kind %d (%s) which the seat dispatches", r.kind, r.name)
		}
		if _, isOpp := oppositeWant[r.kind]; isOpp {
			t.Errorf("refused table lists opposite-direction kind %d", r.kind)
		}
		if !requestKinds[r.kind] {
			t.Errorf("refused table lists kind %d (%s) which no wire constant defines", r.kind, r.name)
		}
		if r.name == "" || r.reply == "" || r.mean == "" {
			t.Errorf("kind %d has an empty guide column: %+v", r.kind, r)
		}
	}
	var missingRef []uint8
	for k := range requestKinds {
		if !handled[k] && !refSeen[k] {
			missingRef = append(missingRef, k)
		}
	}
	sort.Slice(missingRef, func(i, j int) bool { return missingRef[i] < missingRef[j] })
	if len(missingRef) > 0 {
		t.Errorf("wire request kinds missing from both supported and refused tables: %v", missingRef)
	}
}

func oppositeConstName(snake string) string {
	switch snake {
	case "settings_changed":
		return "WmRpcKindSettingsChanged"
	case "progress_cancel":
		return "WmRpcKindProgressCancel"
	case "drag_drop":
		return "WmRpcKindDragDrop"
	}
	return ""
}

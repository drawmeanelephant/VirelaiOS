package pdfwrite

// window_trace.go replays the reader's source-window movement for the
// deterministic classic-xref documents this writer emits. The trace parser
// mirrors user/go/pdf's cursor movement for object syntax; compressed stream
// payloads are the only byte ranges scanned wholesale, because the reader's
// decoder consumes those strictly forward.

type traceKind uint8

const (
	traceBad traceKind = iota
	traceNull
	traceBool
	traceNumber
	traceName
	traceString
	traceArray
	traceDict
	traceRef
	traceWord
)

type traceValue struct {
	start, end int
	n          int
	count      int
	kind       traceKind
	integer    bool
}

type tracePair struct {
	key, val traceValue
}

type traceCursor struct {
	w        *windowSim
	src      []byte
	pos, end int
}

func traceWhite(b byte) bool { return b == 0 || b == 9 || b == 10 || b == 12 || b == 13 || b == 32 }
func traceDelimiter(b byte) bool {
	return traceWhite(b) || b == '(' || b == ')' || b == '<' || b == '>' || b == '[' || b == ']' || b == '/' || b == '%'
}

func (c *traceCursor) peek() byte {
	if c.pos >= c.end || c.pos < 0 || c.pos >= len(c.src) {
		return 0
	}
	c.w.access(c.pos)
	return c.src[c.pos]
}

func (c *traceCursor) get() byte {
	b := c.peek()
	if c.pos < c.end {
		c.pos++
	}
	return b
}

func (c *traceCursor) space() {
	for c.pos < c.end {
		b := c.peek()
		if traceWhite(b) {
			c.pos++
			continue
		}
		if b != '%' {
			return
		}
		for c.pos < c.end {
			if b = c.get(); b == 10 || b == 13 {
				break
			}
		}
	}
}

func (c *traceCursor) word(s string) bool {
	c.space()
	for i := 0; i < len(s); i++ {
		if c.pos >= c.end || c.get() != s[i] {
			return false
		}
	}
	return c.pos == c.end || traceDelimiter(c.peek())
}

func traceHex(b byte) int {
	if b >= '0' && b <= '9' {
		return int(b - '0')
	}
	if b >= 'a' && b <= 'f' {
		return int(b-'a') + 10
	}
	if b >= 'A' && b <= 'F' {
		return int(b-'A') + 10
	}
	return -1
}

func (c *traceCursor) name() string {
	if c.get() != '/' {
		return ""
	}
	var out [64]byte
	n := 0
	for c.pos < c.end && !traceDelimiter(c.peek()) {
		b := c.get()
		if b == '#' && c.pos+2 <= c.end {
			a, d := traceHex(c.get()), traceHex(c.get())
			if a >= 0 && d >= 0 {
				b = byte(a*16 + d)
			}
		}
		if n < len(out) {
			out[n] = b
			n++
		}
	}
	return string(out[:n])
}

func (c *traceCursor) number() traceValue {
	v := traceValue{start: c.pos, kind: traceNumber, integer: true}
	sign := 1
	if c.peek() == '-' || c.peek() == '+' {
		if c.get() == '-' {
			sign = -1
		}
	}
	var whole int64
	dot := false
	for c.pos < c.end {
		b := c.peek()
		if b == '.' && !dot {
			dot = true
			v.integer = false
			c.pos++
			continue
		}
		if b < '0' || b > '9' {
			break
		}
		c.pos++
		if !dot && whole < 1<<60 {
			whole = whole*10 + int64(b-'0')
		}
	}
	v.n = sign * int(whole)
	v.end = c.pos
	return v
}

func (c *traceCursor) stringBytes() int {
	first := c.get()
	n := 0
	put := func() { n++ }
	if first == '<' {
		hi := -1
		for c.pos < c.end {
			b := c.get()
			if b == '>' {
				if hi >= 0 {
					put()
				}
				return n
			}
			if traceWhite(b) {
				continue
			}
			d := traceHex(b)
			if d < 0 {
				return n
			}
			if hi < 0 {
				hi = d
			} else {
				put()
				hi = -1
			}
		}
		return n
	}
	if first != '(' {
		return n
	}
	depth := 1
	for c.pos < c.end {
		b := c.get()
		switch b {
		case '(':
			depth++
			put()
		case ')':
			depth--
			if depth == 0 {
				return n
			}
			put()
		case '\\':
			if c.pos == c.end {
				return n
			}
			b = c.get()
			switch b {
			case 'n', 'r', 't', 'b', 'f':
				put()
			case 10:
				continue
			case 13:
				if c.pos < c.end && c.peek() == 10 {
					c.pos++
				}
				continue
			default:
				if b >= '0' && b <= '7' {
					for k := 0; k < 2 && c.pos < c.end; k++ {
						d := c.peek()
						if d < '0' || d > '7' {
							break
						}
						c.pos++
					}
				}
				put()
			}
		case 13:
			if c.pos < c.end && c.peek() == 10 {
				c.pos++
			}
			put()
		default:
			put()
		}
	}
	return n
}

func (c *traceCursor) atom() traceValue {
	c.space()
	v := traceValue{start: c.pos}
	if c.pos >= c.end {
		return v
	}
	switch b := c.peek(); b {
	case '/':
		start := c.pos
		c.name()
		v.start, v.end, v.kind = start, c.pos, traceName
	case '(':
		v.count = c.stringBytes()
		v.end, v.kind = c.pos, traceString
	case '<':
		c.pos++
		if c.pos < c.end && c.peek() == '<' {
			c.pos++
			v.kind = traceDict
		} else {
			c.pos--
			v.count = c.stringBytes()
			v.kind = traceString
		}
		v.end = c.pos
	case '[':
		c.pos++
		v.end, v.kind = c.pos, traceArray
	default:
		if b == '+' || b == '-' || b == '.' || b >= '0' && b <= '9' {
			v = c.number()
			if v.integer && v.n >= 0 {
				saved := c.pos
				c.space()
				if c.peek() >= '0' && c.peek() <= '9' {
					g := c.number()
					c.space()
					if c.peek() == 'R' {
						c.pos++
						if c.pos < c.end {
							c.peek()
						}
						if g.integer && g.n == 0 {
							v.kind = traceRef
						}
					} else {
						c.pos = saved
					}
				} else {
					c.pos = saved
				}
			}
		} else {
			for c.pos < c.end && !traceDelimiter(c.peek()) {
				c.get()
			}
			v.end, v.kind = c.pos, traceWord
		}
	}
	if v.end == 0 {
		v.end = c.pos
	}
	return v
}

type traceKey struct {
	pos int
	fp  uint32
}

func traceFingerprint(key string) uint32 {
	hash := uint32(2166136261)
	for i := 0; i < len(key); i++ {
		hash = (hash ^ uint32(key[i])) * 16777619
	}
	return hash << 22
}

func (c *traceCursor) value() traceValue {
	v := c.atom()
	if v.kind != traceArray && v.kind != traceDict {
		return v
	}
	count := 0
	if v.kind == traceArray {
		for c.pos < c.end {
			c.space()
			if c.peek() == ']' {
				c.pos++
				break
			}
			c.value()
			count++
		}
	} else {
		var keys []traceKey
		for c.pos < c.end {
			c.space()
			if c.peek() == '>' {
				c.pos++
				c.get()
				break
			}
			keyPos := c.pos
			key := c.name()
			fp := traceFingerprint(key)
			for _, prior := range keys {
				if prior.fp == fp {
					pc := traceCursor{w: c.w, src: c.src, pos: prior.pos, end: c.end}
					pc.name()
				}
			}
			keys = append(keys, traceKey{pos: keyPos, fp: fp})
			c.value()
			count++
		}
	}
	v.count = count
	v.end = c.pos
	return v
}

type traceIterator struct {
	c         traceCursor
	dict      bool
	remaining int
}

type windowTrace struct {
	w      windowSim
	layout documentLayout
}

func (t *windowTrace) cursor(start, end int) traceCursor {
	return traceCursor{w: &t.w, src: t.layout.data, pos: start, end: end}
}

func (t *windowTrace) byteAt(pos int) byte {
	if pos < 0 || pos >= len(t.layout.data) {
		return 0
	}
	t.w.access(pos)
	return t.layout.data[pos]
}

func (t *windowTrace) iter(v traceValue) traceIterator {
	if v.kind != traceDict && v.kind != traceArray {
		return traceIterator{}
	}
	n := 1
	if v.kind == traceDict {
		n = 2
	}
	return traceIterator{c: t.cursor(v.start+n, v.end-n), dict: v.kind == traceDict, remaining: v.count}
}

func (i *traceIterator) next() tracePair {
	if i.remaining == 0 {
		return tracePair{}
	}
	i.remaining--
	var p tracePair
	if i.dict {
		p.key = i.c.atom()
	}
	p.val = i.c.value()
	return p
}

func (t *windowTrace) named(v traceValue, key string) bool {
	if v.kind != traceName {
		return false
	}
	c := t.cursor(v.start, v.end)
	return c.name() == key
}

func (t *windowTrace) get(d traceValue, key string) traceValue {
	i := t.iter(d)
	for i.remaining > 0 {
		p := i.next()
		if t.named(p.key, key) {
			return p.val
		}
	}
	return traceValue{}
}

func (t *windowTrace) integer(v traceValue) int {
	if v.kind != traceNumber || !v.integer {
		return 0
	}
	return v.n
}

func (t *windowTrace) ref(v traceValue) int {
	if v.kind != traceRef {
		return 0
	}
	return v.n
}

func (t *windowTrace) allowed(d traceValue, _ string) {
	pre := t.iter(d)
	for pre.remaining > 0 {
		p := pre.next()
		for _, key := range [...]string{"F", "FFilter", "FDecodeParms", "URI", "FS", "EF", "RF", "URL"} {
			t.named(p.key, key)
		}
		t.named(p.key, "Encrypt")
	}
	i := t.iter(d)
	for i.remaining > 0 {
		p := i.next()
		c := t.cursor(p.key.start, p.key.end)
		c.name()
	}
}

func (t *windowTrace) objectValue(n int) (traceValue, int, int, bool) {
	if n <= 0 || n >= len(t.layout.objects) {
		return traceValue{}, 0, 0, false
	}
	o := t.layout.objects[n]
	c := t.cursor(o.start, o.end)
	id := c.atom()
	gen := c.atom()
	_ = t.integer(id)
	_ = t.integer(gen)
	c.word("obj")
	v := c.value()
	c.space()
	stream := false
	start, length := 0, 0
	if c.peek() == 's' {
		stream = true
		c.word("stream")
		length = t.integer(t.get(v, "Length"))
		if c.get() == 13 {
			if c.peek() == 10 {
				c.pos++
			}
		} else {
			t.byteAt(c.pos - 1)
		}
		start = c.pos
		c.pos += length
		if c.peek() == 13 {
			c.pos++
			if c.peek() == 10 {
				c.pos++
			}
		} else if c.peek() == 10 {
			c.pos++
		}
		c.word("endstream")
	}
	c.word("endobj")
	c.space()
	return v, start, length, stream
}

func (t *windowTrace) resolve(v traceValue) traceValue {
	for v.kind == traceRef {
		n := t.ref(v)
		var stream bool
		v, _, _, stream = t.objectValue(n)
		if stream {
			return traceValue{}
		}
	}
	return v
}

func (t *windowTrace) allowedStream(v traceValue) {
	for _, key := range [...]string{"F", "FFilter", "FDecodeParms"} {
		t.get(v, key)
	}
}

func (c *traceCursor) unsigned() uint64 {
	c.space()
	var n uint64
	for c.pos < c.end {
		b := c.peek()
		if b < '0' || b > '9' {
			break
		}
		c.pos++
		n = n*10 + uint64(b-'0')
	}
	return n
}

func (t *windowTrace) xrefDigits(c *traceCursor, n int) uint64 {
	var value uint64
	for i := 0; i < n; i++ {
		b := c.get()
		if b >= '0' && b <= '9' {
			value = value*10 + uint64(b-'0')
		}
	}
	return value
}

func (t *windowTrace) xrefLine(c *traceCursor) {
	for c.pos < c.end && (c.peek() == 32 || c.peek() == 9) {
		c.pos++
	}
	b := c.get()
	if b == 13 && c.peek() == 10 {
		c.pos++
	}
}

func (t *windowTrace) physicalObject(n int) {
	v, _, _, stream := t.objectValue(n)
	if v.kind != traceDict {
		return
	}
	t.get(v, "Encrypt")
	t.get(v, "Linearized")
	ty := t.get(v, "Type")
	t.named(ty, "ObjStm")
	t.named(ty, "XRef")
	switch {
	case t.named(ty, "Catalog"):
		t.allowed(v, "Type Pages")
	case t.named(ty, "Pages"):
		t.allowed(v, "Type Kids Count Parent MediaBox CropBox Rotate Resources")
	case t.named(ty, "Page"):
		t.allowed(v, "Type Parent MediaBox CropBox Rotate Resources Contents")
	case t.named(ty, "Font"):
		t.allowed(v, "Type Subtype FontBBox FontMatrix CharProcs Encoding FirstChar LastChar Widths Resources Name")
		t.named(t.get(v, "Subtype"), "Type3")
	case t.named(ty, "XObject"):
		t.named(t.get(v, "Subtype"), "Image")
		t.allowed(v, "Type Subtype Width Height BitsPerComponent ColorSpace Decode Interpolate ImageMask Length Filter DecodeParms")
	}
	if stream {
		t.allowedStream(v)
	}
}

// structure mirrors the reader's header, EOF, xref, trailer and physical
// object validation accesses. It returns the trailer value retained for the
// semantic pass.
func (t *windowTrace) structure() (traceValue, int, int) {
	size := len(t.layout.data)
	for i := 0; i < len("%PDF-1."); i++ {
		t.byteAt(i)
	}
	t.byteAt(7)
	t.byteAt(8)
	end := size
	for end > 0 && traceWhite(t.byteAt(end-1)) {
		end--
	}
	for i := range "%%EOF" {
		t.byteAt(end - 5 + i)
	}
	pos := end - 5
	for pos > 0 && traceWhite(t.byteAt(pos-1)) {
		pos--
	}
	numEnd := pos
	for pos > 0 && t.byteAt(pos-1) >= '0' && t.byteAt(pos-1) <= '9' {
		pos--
	}
	numStart := pos
	for pos > 0 && traceWhite(t.byteAt(pos-1)) {
		pos--
	}
	for i := range "startxref" {
		t.byteAt(pos - 9 + i)
	}
	for p := pos - 10; p >= 0; p-- {
		b := t.byteAt(p)
		if b == 10 || b == 13 {
			break
		}
	}
	q := t.cursor(numStart, numEnd)
	xoff := int(q.unsigned())
	q = t.cursor(xoff, pos-9)
	q.word("xref")
	zero, n := q.unsigned(), q.unsigned()
	_ = zero
	t.xrefLine(&q)
	for i := 0; i < int(n); i++ {
		t.xrefDigits(&q, 10)
		q.get()
		t.xrefDigits(&q, 5)
		q.get()
		q.get()
		t.xrefLine(&q)
	}
	q.word("trailer")
	start := q.pos
	trailer := q.value()
	finish := q.pos
	q.space()
	t.allowed(trailer, "Size Root Info ID")
	t.integer(t.get(trailer, "Size"))
	header := t.cursor(8, xoff)
	header.space()
	for i := 1; i < len(t.layout.objects); i++ {
		t.physicalObject(i)
	}
	return trailer, start, finish
}

func (t *windowTrace) references(v traceValue) []int {
	parentBacklink := false
	if v.kind == traceDict {
		ty := t.get(v, "Type")
		parentBacklink = t.named(ty, "Page") || t.named(ty, "Pages")
	}
	c := t.cursor(v.start, v.end)
	var dict, key [32]bool
	depth := 0
	var refs []int
	for c.pos < c.end {
		c.space()
		b := c.peek()
		if b == ']' || b == '>' {
			c.pos++
			if b == '>' {
				c.pos++
			}
			depth--
			continue
		}
		if depth > 0 && dict[depth-1] && key[depth-1] {
			k := c.atom()
			key[depth-1] = false
			if depth == 1 && parentBacklink && t.named(k, "Parent") {
				c.value()
				key[depth-1] = true
			}
			continue
		}
		a := c.atom()
		if depth > 0 && dict[depth-1] {
			key[depth-1] = true
		}
		if a.kind == traceRef {
			refs = append(refs, a.n)
		}
		if a.kind == traceDict || a.kind == traceArray {
			if depth < 32 {
				dict[depth] = a.kind == traceDict
				key[depth] = a.kind == traceDict
				depth++
			}
		}
	}
	return refs
}

func (t *windowTrace) graph(n int) {
	if n <= 0 || n >= len(t.layout.objects) {
		return
	}
	v, _, _, _ := t.objectValue(n)
	for _, child := range t.references(v) {
		t.graph(child)
	}
}

func (t *windowTrace) resources(v traceValue, key string) traceValue {
	if v.kind == traceBad {
		return traceValue{}
	}
	t.allowed(v, "Font XObject")
	d := t.get(v, key)
	if d.kind == traceBad {
		return d
	}
	return t.resolve(d)
}

func (t *windowTrace) validatePage(resources traceValue) {
	fonts := t.resources(resources, "Font")
	if fonts.kind != traceBad {
		// Fontless raster documents never take this branch. The semantic
		// resource iteration is still scanned in key order when one appears.
		i := t.iter(fonts)
		for i.remaining > 0 {
			i.next()
		}
	}
	images := t.resources(resources, "XObject")
	if images.kind == traceBad {
		return
	}
	i := t.iter(images)
	for i.remaining > 0 {
		p := i.next()
		t.image(t.ref(p.val))
	}
}

func (t *windowTrace) image(n int) {
	v, _, _, stream := t.objectValue(n)
	if !stream {
		return
	}
	t.named(t.get(v, "Type"), "XObject")
	t.named(t.get(v, "Subtype"), "Image")
	t.allowed(v, "Type Subtype Width Height BitsPerComponent ColorSpace Decode Interpolate ImageMask Length Filter DecodeParms")
	t.integer(t.get(v, "Width"))
	t.integer(t.get(v, "Height"))
	t.integer(t.get(v, "BitsPerComponent"))
	cs := t.get(v, "ColorSpace")
	if !t.named(cs, "DeviceRGB") {
		t.named(cs, "DeviceGray")
	}
	for _, key := range [2]string{"Interpolate", "ImageMask"} {
		t.get(v, key)
	}
	t.get(v, "Decode")
	t.openDecoder(n)
	o := t.layout.objects[n]
	t.w.scan(o.streamStart, o.streamEnd)
}

func (t *windowTrace) openDecoder(n int) {
	v, _, _, stream := t.objectValue(n)
	if !stream {
		return
	}
	filter := t.get(v, "Filter")
	t.named(filter, "FlateDecode")
	t.get(v, "DecodeParms")
}

func (t *windowTrace) contents(n int) {
	v, _, _, stream := t.objectValue(n)
	if !stream {
		return
	}
	t.allowed(v, "Length Filter DecodeParms")
}

func (t *windowTrace) resource(resources traceValue, key, name string) int {
	d := t.resources(resources, key)
	if d.kind != traceDict {
		return 0
	}
	i := t.iter(d)
	for i.remaining > 0 {
		p := i.next()
		c := t.cursor(p.key.start, p.key.end)
		if c.name() == name {
			return t.ref(p.val)
		}
	}
	return 0
}

type tracedPage struct {
	resources traceValue
}

func (t *windowTrace) pageTree(root int, pages []pageCost) []tracedPage {
	out := make([]tracedPage, len(pages))
	v, _, _, _ := t.objectValue(root)
	ty := t.get(v, "Type")
	leaf := t.named(ty, "Page")
	if !leaf {
		t.named(ty, "Pages")
	}
	t.get(v, "Parent")
	t.allowed(v, "Type Kids Count Parent MediaBox CropBox Rotate Resources")
	t.get(v, "MediaBox")
	t.get(v, "CropBox")
	t.get(v, "Rotate")
	t.get(v, "Resources")
	kids := t.resolve(t.get(v, "Kids"))
	var children []int
	if kids.kind == traceArray {
		i := t.iter(kids)
		for i.remaining > 0 {
			children = append(children, t.ref(i.next().val))
		}
	}
	for index, child := range children {
		if index >= len(out) {
			break
		}
		v, _, _, _ := t.objectValue(child)
		ty := t.get(v, "Type")
		leaf := t.named(ty, "Page")
		if !leaf {
			t.named(ty, "Pages")
		}
		t.ref(t.get(v, "Parent"))
		t.allowed(v, "Type Parent MediaBox CropBox Rotate Resources Contents")
		t.get(v, "MediaBox")
		t.get(v, "CropBox")
		t.get(v, "Rotate")
		resources := t.get(v, "Resources")
		if resources.kind != traceBad {
			resources = t.resolve(resources)
			t.validatePage(resources)
		}
		t.get(v, "Contents")
		out[index].resources = resources
	}
	v, _, _, _ = t.objectValue(root)
	t.integer(t.get(v, "Count"))
	return out
}

func (t *windowTrace) info(n int) {
	v, _, _, stream := t.objectValue(n)
	if stream {
		return
	}
	t.allowed(v, "Title Author Subject Keywords Creator Producer CreationDate ModDate Trapped")
	i := t.iter(v)
	for i.remaining > 0 {
		p := i.next()
		t.named(p.key, "Trapped")
	}
}

func rasterDoOutputCount(content []byte) int {
	for i := 0; i+1 < len(content); i++ {
		if content[i] == 'D' && content[i+1] == 'o' && (i == 0 || traceWhite(content[i-1])) {
			if i+2 == len(content) {
				return len(content)
			}
			if traceWhite(content[i+2]) {
				return i + 3
			}
		}
	}
	return len(content)
}

func (t *windowTrace) renderPage(p pageCost, traced tracedPage) {
	if p.contentObject == 0 {
		return
	}
	t.contents(p.contentObject)
	t.openDecoder(p.contentObject)
	o := t.layout.objects[p.contentObject]
	if p.imageObject == 0 {
		t.w.scan(o.streamStart, o.streamEnd)
		return
	}
	mid := o.streamStart + p.compressedInterrupt
	t.w.scan(o.streamStart, mid)
	image := t.resource(traced.resources, "XObject", "Im")
	if image == 0 {
		image = p.imageObject
	}
	t.image(image)
	t.w.scan(mid, o.streamEnd)
}

// run follows engine.run after structure: trailer semantic reads, graph
// validation, the catalog/page-tree pass including resource validation, Info,
// whole-document page validation and the selected page.
func (t *windowTrace) run(pages []pageCost, sel int) {
	trailer, trailerStart, trailerEnd := t.structure()
	// engine.run reparses the retained trailer view before using it.
	trailerCursor := t.cursor(trailerStart, trailerEnd)
	trailer = trailerCursor.value()
	t.allowed(trailer, "Size Root Info ID")
	root := t.ref(t.get(trailer, "Root"))
	t.graph(root)
	infoValue := t.get(trailer, "Info")
	if infoValue.kind != traceBad {
		t.graph(t.ref(infoValue))
	}
	catalog, _, _, stream := t.objectValue(root)
	if stream {
		return
	}
	t.allowed(catalog, "Type Pages")
	t.named(t.get(catalog, "Type"), "Catalog")
	pagesRoot := t.ref(t.get(catalog, "Pages"))
	traced := t.pageTree(pagesRoot, pages)
	infoValue = t.get(trailer, "Info")
	if infoValue.kind != traceBad {
		t.info(t.ref(infoValue))
	}
	t.get(trailer, "ID")
	for i, p := range pages {
		var tp tracedPage
		if i < len(traced) {
			tp = traced[i]
		}
		t.renderPage(p, tp)
	}
	if sel >= 0 && sel < len(pages) {
		var tp tracedPage
		if sel < len(traced) {
			tp = traced[sel]
		}
		t.renderPage(pages[sel], tp)
	}
}

type fixedProbe struct {
	data       []byte
	pos        int
	bits       uint64
	nbits      uint8
	copyLeft   int
	litCount   [16]uint16
	litSymbol  [288]uint16
	distCount  [16]uint16
	distSymbol [288]uint16
}

func (p *fixedProbe) inputBits(n uint8) uint32 {
	for p.nbits < n {
		p.bits |= uint64(p.data[p.pos]) << p.nbits
		p.pos++
		p.nbits += 8
	}
	v := uint32(p.bits & ((uint64(1) << n) - 1))
	p.bits >>= n
	p.nbits -= n
	return v
}

func fixedTables(lengths []uint8) (count [16]uint16, symbol [288]uint16) {
	for _, n := range lengths {
		count[n]++
	}
	var off [16]uint16
	for i := 1; i < 15; i++ {
		off[i+1] = off[i] + count[i]
	}
	for i, n := range lengths {
		if n != 0 {
			symbol[off[n]] = uint16(i)
			off[n]++
		}
	}
	return count, symbol
}

func (p *fixedProbe) symbol(count [16]uint16, symbol [288]uint16, maxLen int) int {
	code, first, index := 0, 0, 0
	for n := 1; n <= maxLen; n++ {
		code |= int(p.inputBits(1))
		countN := int(count[n])
		if code < first+countN {
			return int(symbol[index+code-first])
		}
		index += countN
		first = (first + countN) << 1
		code <<= 1
	}
	return -1
}

var probeLengthBase = [29]int{3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258}
var probeLengthExtra = [29]uint8{0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0}
var probeDistBase = [30]int{1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577}
var probeDistExtra = [30]uint8{0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13}

// fixedCompressedPosAfterOutput returns the compressed input position (the
// next unread byte) after the reader's streaming fixed-Huffman decoder has
// produced target output bytes. pdfwrite's encoder emits one final
// fixed-Huffman block, so this is exact rather than a stream-shape estimate.
func fixedCompressedPosAfterOutput(compressed []byte, target int) int {
	if target < 0 || len(compressed) < 6 {
		return -1
	}
	litLengths := make([]uint8, 288)
	for i := range litLengths {
		litLengths[i] = 8
		if i >= 144 && i < 256 {
			litLengths[i] = 9
		}
		if i >= 256 && i < 280 {
			litLengths[i] = 7
		}
	}
	distLengths := make([]uint8, 32)
	for i := range distLengths {
		distLengths[i] = 5
	}
	p := fixedProbe{data: compressed, pos: 2}
	p.litCount, p.litSymbol = fixedTables(litLengths)
	p.distCount, p.distSymbol = fixedTables(distLengths)
	p.inputBits(1)
	if p.inputBits(2) != 1 {
		return -1
	}
	written := 0
	for written < target {
		if p.copyLeft > 0 {
			p.copyLeft--
			written++
			continue
		}
		s := p.symbol(p.litCount, p.litSymbol, 9)
		if s < 0 || s == 256 {
			return -1
		}
		if s < 256 {
			written++
			continue
		}
		i := s - 257
		if i < 0 || i >= len(probeLengthBase) {
			return -1
		}
		p.copyLeft = probeLengthBase[i] + int(p.inputBits(probeLengthExtra[i]))
		j := p.symbol(p.distCount, p.distSymbol, 5)
		if j < 0 || j >= len(probeDistBase) {
			return -1
		}
		_ = probeDistBase[j] + int(p.inputBits(probeDistExtra[j]))
	}
	return p.pos
}

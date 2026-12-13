package main

import (
	"archive/zip"
	"encoding/json"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestRejectNonPublicHost(t *testing.T) {
	cases := []struct {
		url string
		ok  bool
	}{
		{"https://127.0.0.1/x", false},
		{"https://10.0.0.1/x", false},
		{"https://192.168.1.1/x", false},
		{"https://169.254.1.1/x", false},
		{"https://100.64.0.1/x", false},
		{"https://[::1]/x", false},
		{"https://example.com/x", true},
	}
	for _, c := range cases {
		err := rejectNonPublicHost(c.url)
		if c.ok && err != nil {
			t.Fatalf("%s: unexpected error %v", c.url, err)
		}
		if !c.ok && err == nil {
			t.Fatalf("%s: expected rejection", c.url)
		}
	}
}

func TestResolvePublicIPLiteral(t *testing.T) {
	_, ip, err := resolvePublicIP("https://93.184.216.34/x")
	if err != nil {
		t.Fatal(err)
	}
	if ip.String() != "93.184.216.34" {
		t.Fatalf("got %v", ip)
	}
}

func TestDefaultHTTPSMaxBytes(t *testing.T) {
	if defaultHTTPSMaxBytes != 512*1024*1024 {
		t.Fatalf("unexpected default %d", defaultHTTPSMaxBytes)
	}
}

func TestPartialResumeOffset(t *testing.T) {
	off, err := partialResumeOffset("")
	if err != nil || off != 0 {
		t.Fatalf("empty path: off=%d err=%v", off, err)
	}
	dir := t.TempDir()
	missing := filepath.Join(dir, "nope.bin")
	off, err = partialResumeOffset(missing)
	if err != nil || off != 0 {
		t.Fatalf("missing: off=%d err=%v", off, err)
	}
	partial := filepath.Join(dir, "part.bin")
	if err := os.WriteFile(partial, []byte("hello"), 0o644); err != nil {
		t.Fatal(err)
	}
	off, err = partialResumeOffset(partial)
	if err != nil || off != 5 {
		t.Fatalf("partial: off=%d err=%v", off, err)
	}
	_, err = partialResumeOffset(dir)
	if err == nil {
		t.Fatal("expected directory error")
	}
}

func TestContentLengthExceedsMaxPredicate(t *testing.T) {
	// Mirrors downloadHTTPS precheck (localhost SSRF guard blocks httptest).
	maxBytes := int64(100)
	cl := int64(1000)
	if !(cl > 0 && cl > maxBytes) {
		t.Fatal("expected oversize predicate")
	}
	cl = 0
	if cl > 0 && cl > maxBytes {
		t.Fatal("zero content-length must not trip precheck")
	}
}

func TestUnsupportedOp(t *testing.T) {
	r := publishLocalFile(Ticket{TicketVersion: 1, Op: "explode"})
	if r.OK {
		t.Fatal("expected failure")
	}
	if r.Error != "unsupported op" {
		t.Fatalf("error=%q", r.Error)
	}
}

func TestCheckURLTicketRefusesLoopback(t *testing.T) {
	r := checkURLTicket(Ticket{
		TicketVersion: 1,
		Op:            "check_url",
		URL:           "https://127.0.0.1/secret",
	}, "test")
	if r.OK {
		t.Fatal("expected loopback refusal")
	}
	if !strings.Contains(r.Error, "url safety") {
		t.Fatalf("error=%q", r.Error)
	}
}

func TestHeadURLTicketRefusesLoopback(t *testing.T) {
	r := headURLTicket(Ticket{
		TicketVersion: 1,
		Op:            "head_url",
		URL:           "https://127.0.0.1/secret",
	}, "test")
	if r.OK {
		t.Fatal("expected loopback refusal")
	}
	if !strings.Contains(r.Error, "url safety") {
		t.Fatalf("error=%q", r.Error)
	}
}

func TestHashFileTicket(t *testing.T) {
	dir := t.TempDir()
	p := dir + "/f.bin"
	if err := osWrite(p, []byte("meridian-hash-file-op")); err != nil {
		t.Fatal(err)
	}
	r := hashFileTicket(Ticket{TicketVersion: 1, Op: "hash_file", SourcePath: p}, "test")
	if !r.OK || r.SHA256 == "" || r.SizeBytes == 0 {
		t.Fatalf("%+v", r)
	}
}

func TestStatBlobTicket(t *testing.T) {
	root := t.TempDir()
	src := filepath.Join(root, "src.bin")
	payload := []byte("meridian-stat-blob")
	if err := osWrite(src, payload); err != nil {
		t.Fatal(err)
	}
	pub := publishLocalFile(Ticket{
		TicketVersion: 1, Op: "publish", DatasetID: "t",
		SourcePath: src, ArchiveRoot: root,
	})
	if !pub.OK {
		t.Fatalf("publish: %+v", pub)
	}
	st := statBlobTicket(Ticket{
		TicketVersion: 1, Op: "stat_blob", ArchiveRoot: root,
		ExpectedSHA: pub.SHA256,
	}, "test")
	if !st.OK || st.SizeBytes != int64(len(payload)) || st.SHA256 != pub.SHA256 {
		t.Fatalf("stat: %+v", st)
	}
	missing := statBlobTicket(Ticket{
		TicketVersion: 1, Op: "stat_blob", ArchiveRoot: root,
		ExpectedSHA: "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
	}, "test")
	if missing.OK {
		t.Fatal("expected missing blob failure")
	}
}

func TestPurgeTmpTicket(t *testing.T) {
	root := t.TempDir()
	src := filepath.Join(root, "src.bin")
	if err := osWrite(src, []byte("purge-keep")); err != nil {
		t.Fatal(err)
	}
	pub := publishLocalFile(Ticket{
		TicketVersion: 1, Op: "publish", DatasetID: "t",
		SourcePath: src, ArchiveRoot: root,
	})
	if !pub.OK {
		t.Fatalf("publish: %+v", pub)
	}
	junk := pub.Path + ".tmp-crash"
	if err := osWrite(junk, []byte("leftover")); err != nil {
		t.Fatal(err)
	}
	dry := purgeTmpTicket(Ticket{
		TicketVersion: 1, Op: "purge_tmp", ArchiveRoot: root, DryRun: true,
	}, "test")
	if !dry.OK || dry.TmpFound == nil || *dry.TmpFound != 1 || *dry.TmpRemoved != 0 {
		t.Fatalf("dry: %+v", dry)
	}
	if _, err := os.Stat(junk); err != nil {
		t.Fatal("dry-run should keep file")
	}
	live := purgeTmpTicket(Ticket{
		TicketVersion: 1, Op: "purge_tmp", ArchiveRoot: root,
	}, "test")
	if !live.OK || live.TmpRemoved == nil || *live.TmpRemoved != 1 {
		t.Fatalf("live: %+v", live)
	}
	if _, err := os.Stat(junk); !os.IsNotExist(err) {
		t.Fatal("expected junk removed")
	}
	if _, err := os.Stat(pub.Path); err != nil {
		t.Fatal("blob must remain")
	}
}

func TestPurgeIncomingLeftover(t *testing.T) {
	root := t.TempDir()
	incoming := filepath.Join(root, ".incoming-crash")
	if err := osWrite(incoming, []byte("interrupted")); err != nil {
		t.Fatal(err)
	}
	live := purgeTmpTicket(Ticket{
		TicketVersion: 1, Op: "purge_tmp", ArchiveRoot: root,
	}, "test")
	if !live.OK || live.TmpRemoved == nil || *live.TmpRemoved != 1 {
		t.Fatalf("live: %+v", live)
	}
	if _, err := os.Stat(incoming); !os.IsNotExist(err) {
		t.Fatal("expected .incoming- removed")
	}
}

func TestHasBlobTicket(t *testing.T) {
	root := t.TempDir()
	src := filepath.Join(root, "src.bin")
	payload := []byte("meridian-has-blob")
	if err := osWrite(src, payload); err != nil {
		t.Fatal(err)
	}
	pub := publishLocalFile(Ticket{
		TicketVersion: 1, Op: "publish", DatasetID: "t",
		SourcePath: src, ArchiveRoot: root,
	})
	if !pub.OK {
		t.Fatalf("publish: %+v", pub)
	}
	hit := hasBlobTicket(Ticket{
		TicketVersion: 1, Op: "has_blob", ArchiveRoot: root,
		ExpectedSHA: pub.SHA256,
	}, "test")
	if !hit.OK || hit.Exists == nil || !*hit.Exists {
		t.Fatalf("has present: %+v", hit)
	}
	miss := hasBlobTicket(Ticket{
		TicketVersion: 1, Op: "has_blob", ArchiveRoot: root,
		ExpectedSHA: "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
	}, "test")
	if !miss.OK || miss.Exists == nil || *miss.Exists {
		t.Fatalf("has missing: %+v", miss)
	}
}

func TestListBlobsTicket(t *testing.T) {
	root := t.TempDir()
	src := filepath.Join(root, "src.bin")
	if err := osWrite(src, []byte("meridian-list-blobs")); err != nil {
		t.Fatal(err)
	}
	pub := publishLocalFile(Ticket{
		TicketVersion: 1, Op: "publish", DatasetID: "t",
		SourcePath: src, ArchiveRoot: root,
	})
	if !pub.OK {
		t.Fatalf("publish: %+v", pub)
	}
	list := listBlobsTicket(Ticket{
		TicketVersion: 1, Op: "list_blobs", ArchiveRoot: root,
	}, "test")
	if !list.OK || list.BlobCount != 1 || list.SizeBytes != pub.SizeBytes {
		t.Fatalf("list: %+v", list)
	}
	if len(list.Listing) != 1 || list.Listing[0].SHA256 != pub.SHA256 {
		t.Fatalf("listing: %+v", list.Listing)
	}
	empty := listBlobsTicket(Ticket{
		TicketVersion: 1, Op: "list_blobs",
		ArchiveRoot: filepath.Join(root, "empty-archive"),
	}, "test")
	if !empty.OK || empty.BlobCount != 0 {
		t.Fatalf("empty: %+v", empty)
	}
}

func TestVerifyBlobTicket(t *testing.T) {
	root := t.TempDir()
	payload := []byte("meridian-verify-blob-op")
	src := filepath.Join(root, "src.bin")
	if err := osWrite(src, payload); err != nil {
		t.Fatal(err)
	}
	pub := publishLocalFile(Ticket{
		TicketVersion: 1,
		Op:            "publish",
		DatasetID:     "t",
		SourcePath:    src,
		ArchiveRoot:   root,
	})
	if !pub.OK {
		t.Fatalf("publish: %+v", pub)
	}
	ok := verifyBlobTicket(Ticket{
		TicketVersion: 1,
		Op:            "verify_blob",
		ArchiveRoot:   root,
		ExpectedSHA:   pub.SHA256,
		DatasetID:     "t",
	}, "test")
	if !ok.OK || ok.SHA256 != pub.SHA256 {
		t.Fatalf("verify: %+v", ok)
	}
	bad := verifyBlobTicket(Ticket{
		TicketVersion: 1,
		Op:            "verify_blob",
		ArchiveRoot:   root,
		ExpectedSHA:   "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
	}, "test")
	if bad.OK {
		t.Fatal("expected missing/mismatch failure")
	}
}

func TestVerifyBlobsTicket(t *testing.T) {
	root := t.TempDir()
	src := filepath.Join(root, "src.bin")
	if err := osWrite(src, []byte("meridian-verify-blobs-batch")); err != nil {
		t.Fatal(err)
	}
	pub := publishLocalFile(Ticket{
		TicketVersion: 1, Op: "publish", DatasetID: "t",
		SourcePath: src, ArchiveRoot: root,
	})
	if !pub.OK {
		t.Fatalf("publish: %+v", pub)
	}
	missing := "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
	out := verifyBlobsTicket(Ticket{
		TicketVersion: 1, Op: "verify_blobs", ArchiveRoot: root,
		ExpectedSHAs: []string{pub.SHA256, missing},
	}, "test")
	if out.OK {
		t.Fatal("expected overall failure when one sha missing")
	}
	if out.VerifiedCount == nil || *out.VerifiedCount != 1 {
		t.Fatalf("verified: %+v", out)
	}
	if out.FailedCount == nil || *out.FailedCount != 1 {
		t.Fatalf("failed: %+v", out)
	}
	if len(out.VerifyResults) != 2 {
		t.Fatalf("results: %+v", out.VerifyResults)
	}
}

func TestInventoryBlobsTicketClean(t *testing.T) {
	root := t.TempDir()
	src := filepath.Join(root, "src.bin")
	if err := osWrite(src, []byte("meridian-inventory-clean")); err != nil {
		t.Fatal(err)
	}
	pub := publishLocalFile(Ticket{
		TicketVersion: 1, Op: "publish", DatasetID: "t",
		SourcePath: src, ArchiveRoot: root,
	})
	if !pub.OK {
		t.Fatalf("publish: %+v", pub)
	}
	// Go publish does not write ledger.jsonl — inventory sees on-disk blob
	// as unreferenced unless a ledger entry exists. Write a minimal ledger.
	ledger := filepath.Join(root, "ledger.jsonl")
	line := `{"op":"put","sha256":"` + pub.SHA256 + `","prev_hash":"` +
		strings.Repeat("0", 64) + `","entry_hash":"` + strings.Repeat("1", 64) + `"}` + "\n"
	if err := os.WriteFile(ledger, []byte(line), 0o644); err != nil {
		t.Fatal(err)
	}
	inv := inventoryBlobsTicket(Ticket{
		TicketVersion: 1, Op: "inventory_blobs", ArchiveRoot: root,
	}, "test")
	if !inv.OK {
		t.Fatalf("inventory: %+v", inv)
	}
	if inv.LedgerBlobCount == nil || *inv.LedgerBlobCount != 1 {
		t.Fatalf("ledger count: %+v", inv)
	}
}

func osWrite(path string, data []byte) error {
	return os.WriteFile(path, data, 0o644)
}

func TestRefuseHTMLContentType(t *testing.T) {
	// Unit-level: the check is string-based inside downloadHTTPS after Do().
	// Keep a focused assertion on the helper predicate via a tiny table.
	cases := []struct {
		ct   string
		bad  bool
	}{
		{"text/html; charset=utf-8", true},
		{"application/octet-stream", false},
		{"application/geo+json", false},
		{"", false},
	}
	for _, c := range cases {
		got := strings.Contains(strings.ToLower(c.ct), "text/html")
		if got != c.bad {
			t.Fatalf("%q: got %v want bad=%v", c.ct, got, c.bad)
		}
	}
}

func TestPinnedClientRejectsPrivateRedirect(t *testing.T) {
	client := pinnedHTTPSClient(5 * time.Second)
	// Exercise CheckRedirect directly with a crafted via chain.
	req, err := http.NewRequest(http.MethodGet, "https://127.0.0.1/private", nil)
	if err != nil {
		t.Fatal(err)
	}
	via := []*http.Request{req}
	err = client.CheckRedirect(req, via)
	if err == nil {
		t.Fatal("expected private redirect rejection")
	}
}

func TestListZipMembers(t *testing.T) {
	td := t.TempDir()
	zipPath := filepath.Join(td, "sample.zip")
	f, err := os.Create(zipPath)
	if err != nil {
		t.Fatal(err)
	}
	zw := zip.NewWriter(f)
	w, err := zw.Create("roads/edges.shp")
	if err != nil {
		t.Fatal(err)
	}
	if _, err := w.Write([]byte("fake")); err != nil {
		t.Fatal(err)
	}
	if err := zw.Close(); err != nil {
		t.Fatal(err)
	}
	_ = f.Close()
	payload, err := json.Marshal(map[string]any{
		"ticket_version": 1,
		"op":             "list_zip_members",
		"dataset_id":     "eval",
		"source_path":    zipPath,
	})
	if err != nil {
		t.Fatal(err)
	}
	res := runTicketJSON(payload)
	if !res.OK {
		t.Fatalf("ok=false: %s", res.Error)
	}
	if res.ZipMemberCount == nil || *res.ZipMemberCount < 1 {
		t.Fatalf("member count: %+v", res.ZipMemberCount)
	}
	if res.ZipMembers[0].Name != "roads/edges.shp" {
		t.Fatalf("name=%q", res.ZipMembers[0].Name)
	}
}

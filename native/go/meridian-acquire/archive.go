package main

import (
	"archive/zip"
	"context"
	"crypto/tls"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"

	meridianhash "github.com/bhogesararam23/meridian-geospatial-platform/native/go/meridian-hash"
)

// AcquireVersion is reported by `version`/`health` and the HTTPS User-Agent.
const AcquireVersion = "0.1.19"

// Ticket is an acquire job. v1 supports local files; v1.1 adds HTTPS GET
// when URL is set (policy still decided by Python before ticketing).
// Op selects the ticket kind: ""/"publish" (default), "check_url" (SSRF
// resolve-only, no download), "hash_file" (digest local file, no publish).
type Ticket struct {
	TicketVersion int    `json:"ticket_version"`
	Op            string `json:"op"`
	DatasetID     string `json:"dataset_id"`
	// SourcePath is a local file to ingest.
	SourcePath string `json:"source_path"`
	// URL is an https URL to download when SourcePath is empty.
	URL         string `json:"url"`
	ArchiveRoot string `json:"archive_root"`
	Fetcher     string `json:"fetcher"`
	MaxBytes    int64  `json:"max_bytes"`
	TimeoutS    float64 `json:"timeout_s"`
	// PartialPath, when set for HTTPS publish, resumes into that file via
	// HTTP Range (bytes=N-). Empty means always download to a new temp file.
	PartialPath string `json:"partial_path"`
	// ExpectedSHA, when set for verify_blob, is the 64-char hex digest that
	// must match both the blob path and the re-hashed file contents.
	ExpectedSHA string `json:"expected_sha,omitempty"`
	// ExpectedSHAs, when set for verify_blobs (batch), lists digests to re-hash
	// (capped at MaxVerifyBatch).
	ExpectedSHAs []string `json:"expected_shas,omitempty"`
	// DryRun, when set for purge_tmp, lists candidates without deleting.
	DryRun bool `json:"dry_run,omitempty"`
	// IdempotencyKey, when set on worker tickets, caches the Result for the
	// lifetime of the worker process so retries do not re-execute the op.
	IdempotencyKey string `json:"idempotency_key,omitempty"`
}

// MaxVerifyBatch caps verify_blobs ticket size.
const MaxVerifyBatch = 256

type Result struct {
	OK            bool   `json:"ok"`
	SHA256        string `json:"sha256,omitempty"`
	SizeBytes     int64  `json:"size_bytes,omitempty"`
	Path          string `json:"path,omitempty"`
	Fetcher       string `json:"fetcher,omitempty"`
	Error         string `json:"error,omitempty"`
	DatasetID     string `json:"dataset_id,omitempty"`
	// IdempotentReplay is set when a worker returns a cached idempotency hit.
	IdempotentReplay bool `json:"idempotent_replay,omitempty"`
	ContentLength int64  `json:"content_length,omitempty"`
	AcceptRanges  string `json:"accept_ranges,omitempty"`
	StatusCode    int    `json:"status_code,omitempty"`
	ContentType   string `json:"content_type,omitempty"`
	ETag          string `json:"etag,omitempty"`
	// BlobCount / Listing are set by list_blobs.
	BlobCount int             `json:"blob_count,omitempty"`
	Listing   []BlobListEntry `json:"listing,omitempty"`
	// Inventory fields (inventory_blobs, acquire ≥0.1.7) — no content re-hash.
	// Counts omit omitempty so zeros survive JSON (Python inventory parity).
	LedgerBlobCount   *int     `json:"ledger_blob_count,omitempty"`
	DiskBlobCount     *int     `json:"disk_blob_count,omitempty"`
	ReferencedCount   *int     `json:"referenced_count,omitempty"`
	MissingCount      *int     `json:"missing_count,omitempty"`
	UnreferencedCount *int     `json:"unreferenced_count,omitempty"`
	TmpLeftoverCount  *int     `json:"tmp_leftover_count,omitempty"`
	Missing           []string `json:"missing,omitempty"`
	Unreferenced      []string `json:"unreferenced,omitempty"`
	TmpLeftovers      []string `json:"tmp_leftovers,omitempty"`
	// verify_blobs (≥0.1.8)
	VerifyResults []BlobVerifyEntry `json:"verify_results,omitempty"`
	VerifiedCount *int              `json:"verified_count,omitempty"`
	FailedCount   *int              `json:"failed_count,omitempty"`
	// has_blob (≥0.1.9) — pointer so false is still emitted.
	Exists *bool `json:"exists,omitempty"`
	// purge_tmp (≥0.1.10)
	DryRun     bool     `json:"dry_run,omitempty"`
	TmpFound   *int     `json:"tmp_found,omitempty"`
	TmpRemoved *int     `json:"tmp_removed,omitempty"`
	Found      []string `json:"found,omitempty"`
	Removed    []string `json:"removed,omitempty"`
	PurgeErrors []string `json:"purge_errors,omitempty"`
	// list_zip_members (≥0.1.19) — streaming extract planning; no extraction.
	ZipMembers     []ZipMemberEntry `json:"zip_members,omitempty"`
	ZipMemberCount *int             `json:"zip_member_count,omitempty"`
}

// ZipMemberEntry is one central-directory entry from list_zip_members.
type ZipMemberEntry struct {
	Name               string `json:"name"`
	CompressedSize     uint64 `json:"compressed_size"`
	UncompressedSize   uint64 `json:"uncompressed_size"`
	Method             uint16 `json:"method"`
	IsDir              bool   `json:"is_dir"`
}

// BlobListEntry is one CAS blob discovered under archive_root.
type BlobListEntry struct {
	SHA256    string `json:"sha256"`
	SizeBytes int64  `json:"size_bytes"`
	Path      string `json:"path"`
}

// BlobVerifyEntry is one result from verify_blobs.
type BlobVerifyEntry struct {
	SHA256    string `json:"sha256"`
	OK        bool   `json:"ok"`
	SizeBytes int64  `json:"size_bytes,omitempty"`
	Error     string `json:"error,omitempty"`
}

func blobPath(root, sha string) string {
	return filepath.Join(root, "blobs", "sha256", sha[:2], sha[2:])
}

func checkURLTicket(t Ticket, fetcher string) Result {
	if t.URL == "" {
		return Result{OK: false, Error: "url required for check_url"}
	}
	if !strings.HasPrefix(t.URL, "https://") {
		return Result{OK: false, Error: "only https URLs allowed"}
	}
	host, pinned, err := resolvePublicIP(t.URL)
	if err != nil {
		return Result{OK: false, Error: "url safety: " + err.Error()}
	}
	return Result{
		OK:        true,
		Fetcher:   fetcher,
		DatasetID: t.DatasetID,
		Path:      host + "/" + pinned.String(),
	}
}

func headURLTicket(t Ticket, fetcher string) Result {
	if t.URL == "" {
		return Result{OK: false, Error: "url required for head_url"}
	}
	if !strings.HasPrefix(t.URL, "https://") {
		return Result{OK: false, Error: "only https URLs allowed"}
	}
	if err := rejectNonPublicHost(t.URL); err != nil {
		return Result{OK: false, Error: "url safety: " + err.Error()}
	}
	timeout := 30 * time.Second
	if t.TimeoutS > 0 {
		timeout = time.Duration(t.TimeoutS * float64(time.Second))
	}
	client := pinnedHTTPSClient(timeout)
	req, err := http.NewRequest(http.MethodHead, t.URL, nil)
	if err != nil {
		return Result{OK: false, Error: err.Error()}
	}
	req.Header.Set("User-Agent", "meridian-acquire/"+AcquireVersion)
	resp, err := client.Do(req)
	if err != nil {
		return Result{OK: false, Error: err.Error()}
	}
	defer resp.Body.Close()
	ct := strings.ToLower(resp.Header.Get("Content-Type"))
	if strings.Contains(ct, "text/html") {
		return Result{OK: false, Error: "refusing text/html content-type",
			StatusCode: resp.StatusCode, ContentType: ct}
	}
	host, pinned, _ := resolvePublicIP(t.URL)
	path := ""
	if pinned != nil {
		path = host + "/" + pinned.String()
	}
	return Result{
		OK:            true,
		Fetcher:       fetcher,
		DatasetID:     t.DatasetID,
		Path:          path,
		StatusCode:    resp.StatusCode,
		ContentLength: resp.ContentLength,
		AcceptRanges:  resp.Header.Get("Accept-Ranges"),
		ContentType:   resp.Header.Get("Content-Type"),
		ETag:          resp.Header.Get("ETag"),
	}
}

func hashFileTicket(t Ticket, fetcher string) Result {
	if t.SourcePath == "" {
		return Result{OK: false, Error: "source_path required for hash_file"}
	}
	sha, size, err := meridianhash.HexOfFile(t.SourcePath)
	if err != nil {
		return Result{OK: false, Error: err.Error()}
	}
	return Result{
		OK: true, SHA256: sha, SizeBytes: size, Path: t.SourcePath,
		Fetcher: fetcher, DatasetID: t.DatasetID,
	}
}

func listBlobsTicket(t Ticket, fetcher string) Result {
	if t.ArchiveRoot == "" {
		return Result{OK: false, Error: "archive_root required for list_blobs"}
	}
	root := filepath.Join(t.ArchiveRoot, "blobs", "sha256")
	entries := make([]BlobListEntry, 0)
	var total int64
	err := filepath.WalkDir(root, func(path string, d os.DirEntry, err error) error {
		if err != nil {
			if os.IsNotExist(err) && path == root {
				return nil
			}
			return err
		}
		if d.IsDir() {
			return nil
		}
		name := d.Name()
		// Skip temp files from atomic publish.
		if strings.Contains(name, ".tmp-") {
			return nil
		}
		parent := filepath.Base(filepath.Dir(path))
		if len(parent) != 2 {
			return nil
		}
		sha := parent + name
		if len(sha) != 64 {
			return nil
		}
		info, err := d.Info()
		if err != nil {
			return err
		}
		entries = append(entries, BlobListEntry{
			SHA256: sha, SizeBytes: info.Size(), Path: path,
		})
		total += info.Size()
		return nil
	})
	if err != nil {
		return Result{OK: false, Error: err.Error()}
	}
	return Result{
		OK: true, SizeBytes: total, BlobCount: len(entries),
		Listing: entries, Fetcher: fetcher, DatasetID: t.DatasetID,
		Path: root,
	}
}

func parseExpectedSHA(raw string) (string, error) {
	sha := strings.TrimSpace(strings.ToLower(raw))
	if len(sha) != 64 {
		return "", fmt.Errorf("expected_sha must be 64 hex chars")
	}
	for _, c := range sha {
		if !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f')) {
			return "", fmt.Errorf("expected_sha must be 64 hex chars")
		}
	}
	return sha, nil
}

func verifyBlobTicket(t Ticket, fetcher string) Result {
	if t.ArchiveRoot == "" {
		return Result{OK: false, Error: "archive_root required for verify_blob"}
	}
	sha, err := parseExpectedSHA(t.ExpectedSHA)
	if err != nil {
		return Result{OK: false, Error: err.Error()}
	}
	path := blobPath(t.ArchiveRoot, sha)
	got, size, err := meridianhash.HexOfFile(path)
	if err != nil {
		return Result{OK: false, Error: err.Error(), Path: path}
	}
	if got != sha {
		return Result{
			OK: false, Error: "blob digest mismatch",
			SHA256: got, SizeBytes: size, Path: path,
			Fetcher: fetcher, DatasetID: t.DatasetID,
		}
	}
	return Result{
		OK: true, SHA256: got, SizeBytes: size, Path: path,
		Fetcher: fetcher, DatasetID: t.DatasetID,
	}
}

func verifyBlobsTicket(t Ticket, fetcher string) Result {
	if t.ArchiveRoot == "" {
		return Result{OK: false, Error: "archive_root required for verify_blobs"}
	}
	if len(t.ExpectedSHAs) == 0 {
		return Result{OK: false, Error: "expected_shas required for verify_blobs"}
	}
	if len(t.ExpectedSHAs) > MaxVerifyBatch {
		return Result{OK: false, Error: fmt.Sprintf(
			"expected_shas exceeds max batch %d", MaxVerifyBatch)}
	}
	results := make([]BlobVerifyEntry, 0, len(t.ExpectedSHAs))
	okN, failN := 0, 0
	for _, raw := range t.ExpectedSHAs {
		sha, err := parseExpectedSHA(raw)
		if err != nil {
			results = append(results, BlobVerifyEntry{SHA256: raw, OK: false, Error: err.Error()})
			failN++
			continue
		}
		path := blobPath(t.ArchiveRoot, sha)
		got, size, err := meridianhash.HexOfFile(path)
		if err != nil {
			results = append(results, BlobVerifyEntry{SHA256: sha, OK: false, Error: err.Error()})
			failN++
			continue
		}
		if got != sha {
			results = append(results, BlobVerifyEntry{
				SHA256: sha, OK: false, SizeBytes: size, Error: "blob digest mismatch",
			})
			failN++
			continue
		}
		results = append(results, BlobVerifyEntry{SHA256: sha, OK: true, SizeBytes: size})
		okN++
	}
	return Result{
		OK: failN == 0, Fetcher: fetcher, DatasetID: t.DatasetID,
		Path: t.ArchiveRoot, VerifyResults: results,
		VerifiedCount: &okN, FailedCount: &failN,
	}
}

func statBlobTicket(t Ticket, fetcher string) Result {
	if t.ArchiveRoot == "" {
		return Result{OK: false, Error: "archive_root required for stat_blob"}
	}
	sha, err := parseExpectedSHA(t.ExpectedSHA)
	if err != nil {
		return Result{OK: false, Error: err.Error()}
	}
	path := blobPath(t.ArchiveRoot, sha)
	info, err := os.Stat(path)
	if err != nil {
		return Result{OK: false, Error: err.Error(), Path: path}
	}
	if info.IsDir() {
		return Result{OK: false, Error: "blob path is a directory", Path: path}
	}
	return Result{
		OK: true, SHA256: sha, SizeBytes: info.Size(), Path: path,
		Fetcher: fetcher, DatasetID: t.DatasetID,
	}
}

func hasBlobTicket(t Ticket, fetcher string) Result {
	// Existence only — no re-hash. Parity with ArchiveStore.has.
	if t.ArchiveRoot == "" {
		return Result{OK: false, Error: "archive_root required for has_blob"}
	}
	sha, err := parseExpectedSHA(t.ExpectedSHA)
	if err != nil {
		return Result{OK: false, Error: err.Error()}
	}
	path := blobPath(t.ArchiveRoot, sha)
	info, err := os.Stat(path)
	exists := false
	if err == nil && info != nil && !info.IsDir() {
		exists = true
	}
	return Result{
		OK: true, SHA256: sha, Path: path, Exists: &exists,
		Fetcher: fetcher, DatasetID: t.DatasetID,
	}
}

func purgeTmpTicket(t Ticket, fetcher string) Result {
	// Remove .tmp- under blobs/ and .incoming-* under archive root.
	// Parity with ArchiveStore.purge_tmp (≥ interrupted put recovery).
	if t.ArchiveRoot == "" {
		return Result{OK: false, Error: "archive_root required for purge_tmp"}
	}
	blobs := filepath.Join(t.ArchiveRoot, "blobs")
	var found, removed, errs []string
	if st, err := os.Stat(blobs); err == nil && st.IsDir() {
		_ = filepath.WalkDir(blobs, func(path string, d os.DirEntry, err error) error {
			if err != nil || d == nil || d.IsDir() {
				return nil
			}
			if !strings.Contains(d.Name(), ".tmp-") {
				return nil
			}
			found = append(found, path)
			if t.DryRun {
				return nil
			}
			if rmErr := os.Remove(path); rmErr != nil {
				errs = append(errs, path+": "+rmErr.Error())
				return nil
			}
			removed = append(removed, path)
			return nil
		})
	}
	if ents, err := os.ReadDir(t.ArchiveRoot); err == nil {
		for _, d := range ents {
			if d.IsDir() {
				continue
			}
			name := d.Name()
			if !strings.HasPrefix(name, ".incoming-") {
				continue
			}
			path := filepath.Join(t.ArchiveRoot, name)
			found = append(found, path)
			if t.DryRun {
				continue
			}
			if rmErr := os.Remove(path); rmErr != nil {
				errs = append(errs, path+": "+rmErr.Error())
				continue
			}
			removed = append(removed, path)
		}
	}
	sort.Strings(found)
	sort.Strings(removed)
	nFound, nRemoved := len(found), len(removed)
	return Result{
		OK: len(errs) == 0, Fetcher: fetcher, DatasetID: t.DatasetID,
		Path: t.ArchiveRoot, DryRun: t.DryRun,
		TmpFound: &nFound, TmpRemoved: &nRemoved,
		Found: found, Removed: removed, PurgeErrors: errs,
	}
}

func inventoryBlobsTicket(t Ticket, fetcher string) Result {
	if t.ArchiveRoot == "" {
		return Result{OK: false, Error: "archive_root required for inventory_blobs"}
	}
	referenced := map[string]struct{}{}
	ledgerPath := filepath.Join(t.ArchiveRoot, "ledger.jsonl")
	if data, err := os.ReadFile(ledgerPath); err == nil {
		for _, line := range strings.Split(string(data), "\n") {
			line = strings.TrimSpace(line)
			if line == "" {
				continue
			}
			var e struct {
				Op     string `json:"op"`
				SHA256 string `json:"sha256"`
			}
			if json.Unmarshal([]byte(line), &e) != nil {
				continue
			}
			if (e.Op == "put" || e.Op == "acquire") && len(e.SHA256) == 64 {
				referenced[strings.ToLower(e.SHA256)] = struct{}{}
			}
		}
	} else if !os.IsNotExist(err) {
		return Result{OK: false, Error: err.Error()}
	}

	listed := listBlobsTicket(t, fetcher)
	if !listed.OK {
		return listed
	}
	onDisk := map[string]struct{}{}
	for _, e := range listed.Listing {
		onDisk[e.SHA256] = struct{}{}
	}

	var tmpLeftovers []string
	root := filepath.Join(t.ArchiveRoot, "blobs", "sha256")
	_ = filepath.WalkDir(root, func(path string, d os.DirEntry, err error) error {
		if err != nil || d.IsDir() {
			return nil
		}
		if strings.Contains(d.Name(), ".tmp-") {
			tmpLeftovers = append(tmpLeftovers, path)
		}
		return nil
	})

	var missing, unreferenced []string
	for sha := range referenced {
		if _, ok := onDisk[sha]; !ok {
			missing = append(missing, sha)
		}
	}
	for sha := range onDisk {
		if _, ok := referenced[sha]; !ok {
			unreferenced = append(unreferenced, sha)
		}
	}
	// Stable order for parity with Python sorted() output.
	sort.Strings(missing)
	sort.Strings(unreferenced)
	sort.Strings(tmpLeftovers)

	present := 0
	for sha := range referenced {
		if _, ok := onDisk[sha]; ok {
			present++
		}
	}
	ok := len(missing) == 0 && len(unreferenced) == 0 && len(tmpLeftovers) == 0
	lb, db, rc := len(referenced), len(onDisk), present
	mc, uc, tc := len(missing), len(unreferenced), len(tmpLeftovers)
	return Result{
		OK: ok, Fetcher: fetcher, DatasetID: t.DatasetID,
		Path: t.ArchiveRoot,
		LedgerBlobCount: &lb, DiskBlobCount: &db, ReferencedCount: &rc,
		MissingCount: &mc, UnreferencedCount: &uc, TmpLeftoverCount: &tc,
		Missing: missing, Unreferenced: unreferenced, TmpLeftovers: tmpLeftovers,
	}
}

// MaxZipMembers caps central-directory listing size for extract planning.
const MaxZipMembers = 10000

func listZipMembersTicket(t Ticket, fetcher string) Result {
	// Streaming extract planning: read the ZIP central directory only.
	// Does not extract members and does not bypass Python authorization.
	if t.SourcePath == "" {
		return Result{OK: false, Error: "source_path required", Fetcher: fetcher}
	}
	r, err := zip.OpenReader(t.SourcePath)
	if err != nil {
		return Result{OK: false, Error: err.Error(), Fetcher: fetcher, DatasetID: t.DatasetID}
	}
	defer r.Close()
	members := make([]ZipMemberEntry, 0, len(r.File))
	for i, f := range r.File {
		if i >= MaxZipMembers {
			break
		}
		members = append(members, ZipMemberEntry{
			Name:             f.Name,
			CompressedSize:   f.CompressedSize64,
			UncompressedSize: f.UncompressedSize64,
			Method:           f.Method,
			IsDir:            f.FileInfo().IsDir(),
		})
	}
	n := len(members)
	return Result{
		OK: true, Fetcher: fetcher, DatasetID: t.DatasetID,
		Path: t.SourcePath, ZipMembers: members, ZipMemberCount: &n,
	}
}

func publishLocalFile(t Ticket) Result {
	fetcher := t.Fetcher
	if fetcher == "" {
		fetcher = "meridian-acquire/" + AcquireVersion
	}
	if t.TicketVersion != 1 {
		return Result{OK: false, Error: "unsupported ticket_version"}
	}
	op := strings.TrimSpace(strings.ToLower(t.Op))
	if op == "" {
		op = "publish"
	}
	switch op {
	case "check_url":
		return checkURLTicket(t, fetcher)
	case "head_url":
		return headURLTicket(t, fetcher)
	case "hash_file":
		return hashFileTicket(t, fetcher)
	case "verify_blob":
		return verifyBlobTicket(t, fetcher)
	case "verify_blobs":
		return verifyBlobsTicket(t, fetcher)
	case "stat_blob":
		return statBlobTicket(t, fetcher)
	case "has_blob":
		return hasBlobTicket(t, fetcher)
	case "purge_tmp":
		return purgeTmpTicket(t, fetcher)
	case "list_blobs":
		return listBlobsTicket(t, fetcher)
	case "inventory_blobs":
		return inventoryBlobsTicket(t, fetcher)
	case "list_zip_members":
		return listZipMembersTicket(t, fetcher)
	case "publish":
		// fall through
	default:
		return Result{OK: false, Error: "unsupported op"}
	}
	if t.ArchiveRoot == "" {
		return Result{OK: false, Error: "archive_root required"}
	}
	src := t.SourcePath
	cleanup := ""
	if src == "" && t.URL != "" {
		if !strings.HasPrefix(t.URL, "https://") {
			return Result{OK: false, Error: "only https URLs allowed"}
		}
		tmpDL, err := downloadHTTPS(t)
		if err != nil {
			return Result{OK: false, Error: err.Error()}
		}
		src = tmpDL
		cleanup = tmpDL
	}
	if src == "" {
		return Result{OK: false, Error: "source_path or url required"}
	}
	defer func() {
		if cleanup != "" {
			_ = os.Remove(cleanup)
		}
	}()
	sha, size, err := meridianhash.HexOfFile(src)
	if err != nil {
		return Result{OK: false, Error: err.Error()}
	}
	dest := blobPath(t.ArchiveRoot, sha)
	if err := os.MkdirAll(filepath.Dir(dest), 0o755); err != nil {
		return Result{OK: false, Error: err.Error()}
	}
	if st, err := os.Stat(dest); err == nil && st.Size() == size {
		// Dedup: existing blob with matching size; re-hash to be sure.
		existing, _, err := meridianhash.HexOfFile(dest)
		if err == nil && existing == sha {
			return Result{OK: true, SHA256: sha, SizeBytes: size, Path: dest,
				Fetcher: fetcher, DatasetID: t.DatasetID}
		}
		return Result{OK: false, Error: "blob exists with different content"}
	}
	tmp := dest + fmt.Sprintf(".tmp-%d", time.Now().UnixNano())
	if err := copyFile(src, tmp); err != nil {
		_ = os.Remove(tmp)
		return Result{OK: false, Error: err.Error()}
	}
	// Verify temp before publish.
	got, _, err := meridianhash.HexOfFile(tmp)
	if err != nil || got != sha {
		_ = os.Remove(tmp)
		return Result{OK: false, Error: "temp digest mismatch"}
	}
	if err := os.Rename(tmp, dest); err != nil {
		_ = os.Remove(tmp)
		return Result{OK: false, Error: err.Error()}
	}
	return Result{OK: true, SHA256: sha, SizeBytes: size, Path: dest,
		Fetcher: fetcher, DatasetID: t.DatasetID}
}

func ipIsDenied(ip net.IP) bool {
	if ip == nil {
		return true
	}
	if ip.IsPrivate() || ip.IsLoopback() || ip.IsLinkLocalUnicast() ||
		ip.IsLinkLocalMulticast() || ip.IsUnspecified() || !ip.IsGlobalUnicast() {
		return true
	}
	// Carrier-grade NAT (RFC 6598) — not always IsPrivate depending on Go version.
	if v4 := ip.To4(); v4 != nil {
		if v4[0] == 100 && v4[1] >= 64 && v4[1] <= 127 {
			return true
		}
	}
	return false
}

// resolvePublicIP resolves hostname, refuses non-public addresses, returns
// the first allowed IP for dial pinning (DNS-rebinding TOCTOU mitigation).
func resolvePublicIP(raw string) (hostname string, pinned net.IP, err error) {
	u, err := url.Parse(raw)
	if err != nil {
		return "", nil, err
	}
	host := u.Hostname()
	if host == "" {
		return "", nil, fmt.Errorf("missing host")
	}
	if ip := net.ParseIP(host); ip != nil {
		if ipIsDenied(ip) {
			return "", nil, fmt.Errorf("non-public IP literal refused")
		}
		return host, ip, nil
	}
	ips, err := net.LookupIP(host)
	if err != nil {
		return "", nil, err
	}
	if len(ips) == 0 {
		return "", nil, fmt.Errorf("no A/AAAA records")
	}
	for _, ip := range ips {
		if ipIsDenied(ip) {
			return "", nil, fmt.Errorf("resolved non-public address refused")
		}
	}
	return host, ips[0], nil
}

func rejectNonPublicHost(raw string) error {
	_, _, err := resolvePublicIP(raw)
	return err
}

func pinnedHTTPSClient(timeout time.Duration) *http.Client {
	transport := &http.Transport{
		Proxy: nil,
		DialContext: func(ctx context.Context, network, addr string) (net.Conn, error) {
			host, port, err := net.SplitHostPort(addr)
			if err != nil {
				return nil, err
			}
			_, pinned, err := resolvePublicIP("https://" + host + "/")
			if err != nil {
				return nil, fmt.Errorf("url safety: %w", err)
			}
			d := net.Dialer{Timeout: 30 * time.Second}
			return d.DialContext(ctx, network, net.JoinHostPort(pinned.String(), port))
		},
		TLSClientConfig: &tls.Config{
			MinVersion: tls.VersionTLS12,
			// ServerName is set from the request Host by net/http; dialing
			// the pinned IP keeps SNI/hostname verification on the name.
		},
		ForceAttemptHTTP2:     true,
		MaxIdleConns:          4,
		IdleConnTimeout:       30 * time.Second,
		TLSHandshakeTimeout:   10 * time.Second,
		ExpectContinueTimeout: 1 * time.Second,
	}
	return &http.Client{
		Timeout:   timeout,
		Transport: transport,
		CheckRedirect: func(req *http.Request, via []*http.Request) error {
			if len(via) >= 5 {
				return fmt.Errorf("too many redirects")
			}
			if err := rejectNonPublicHost(req.URL.String()); err != nil {
				return err
			}
			return nil
		},
	}
}

// defaultHTTPSMaxBytes caps unbounded downloads when the ticket omits max_bytes.
// Python policy should still set an explicit budget; this is defense-in-depth.
const defaultHTTPSMaxBytes int64 = 512 * 1024 * 1024

func partialResumeOffset(path string) (int64, error) {
	if path == "" {
		return 0, nil
	}
	st, err := os.Stat(path)
	if err != nil {
		if os.IsNotExist(err) {
			return 0, nil
		}
		return 0, err
	}
	if st.IsDir() {
		return 0, fmt.Errorf("partial_path is a directory")
	}
	if st.Size() < 0 {
		return 0, fmt.Errorf("negative partial size")
	}
	return st.Size(), nil
}

func downloadHTTPS(t Ticket) (string, error) {
	timeout := 120 * time.Second
	if t.TimeoutS > 0 {
		timeout = time.Duration(t.TimeoutS * float64(time.Second))
	}
	if err := rejectNonPublicHost(t.URL); err != nil {
		return "", fmt.Errorf("url safety: %w", err)
	}
	maxBytes := t.MaxBytes
	if maxBytes <= 0 {
		maxBytes = defaultHTTPSMaxBytes
	}
	start, err := partialResumeOffset(t.PartialPath)
	if err != nil {
		return "", err
	}
	if start > maxBytes {
		return "", fmt.Errorf("partial_path size exceeds max_bytes")
	}
	client := pinnedHTTPSClient(timeout)
	req, err := http.NewRequest(http.MethodGet, t.URL, nil)
	if err != nil {
		return "", err
	}
	req.Header.Set("User-Agent", "meridian-acquire/"+AcquireVersion)
	if start > 0 {
		req.Header.Set("Range", fmt.Sprintf("bytes=%d-", start))
	}
	resp, err := client.Do(req)
	if err != nil {
		return "", err
	}
	defer resp.Body.Close()
	// Soft content-type check: allow empty/octet-stream/geo+json/zip; warn via error
	// only on clearly interactive HTML (common SSRF/open-redirect footgun).
	ct := strings.ToLower(resp.Header.Get("Content-Type"))
	if strings.Contains(ct, "text/html") {
		return "", fmt.Errorf("refusing text/html content-type")
	}
	var outPath string
	var f *os.File
	switch {
	case t.PartialPath != "":
		outPath = t.PartialPath
		if resp.StatusCode == http.StatusPartialContent && start > 0 {
			f, err = os.OpenFile(outPath, os.O_WRONLY|os.O_APPEND, 0o644)
		} else if resp.StatusCode == http.StatusOK {
			// Server ignored Range or first fetch — rewrite from scratch.
			f, err = os.OpenFile(outPath, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o644)
			start = 0
		} else {
			return "", fmt.Errorf("http status %d", resp.StatusCode)
		}
	default:
		if resp.StatusCode != http.StatusOK {
			return "", fmt.Errorf("http status %d", resp.StatusCode)
		}
		f, err = os.CreateTemp("", "meridian-acquire-*")
		if err == nil {
			outPath = f.Name()
		}
	}
	if err != nil {
		return "", err
	}
	defer f.Close()

	remain := maxBytes - start
	if resp.ContentLength > 0 && resp.ContentLength > remain {
		_ = os.Remove(outPath)
		return "", fmt.Errorf("content-length %d exceeds remaining max_bytes", resp.ContentLength)
	}
	reader := io.LimitReader(resp.Body, remain+1)
	n, err := io.Copy(f, reader)
	if err != nil {
		if t.PartialPath == "" {
			_ = os.Remove(outPath)
		}
		return "", err
	}
	if n > remain {
		if t.PartialPath == "" {
			_ = os.Remove(outPath)
		}
		return "", fmt.Errorf("response exceeds max_bytes")
	}
	return outPath, nil
}

func copyFile(src, dst string) error {
	in, err := os.Open(src)
	if err != nil {
		return err
	}
	defer in.Close()
	out, err := os.OpenFile(dst, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o644)
	if err != nil {
		return err
	}
	defer out.Close()
	_, err = io.Copy(out, in)
	return err
}

func runTicketJSON(data []byte) Result {
	var t Ticket
	if err := json.Unmarshal(data, &t); err != nil {
		return Result{OK: false, Error: err.Error()}
	}
	return publishLocalFile(t)
}

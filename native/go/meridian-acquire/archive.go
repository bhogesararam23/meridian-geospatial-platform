package main

import (
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"time"

	meridianhash "github.com/bhogesararam23/meridian-geospatial-platform/native/go/meridian-hash"
)

// Ticket is an acquire job. v1 supports local files; v1.1 adds HTTPS GET
// when URL is set (policy still decided by Python before ticketing).
type Ticket struct {
	TicketVersion int    `json:"ticket_version"`
	DatasetID     string `json:"dataset_id"`
	// SourcePath is a local file to ingest.
	SourcePath string `json:"source_path"`
	// URL is an https URL to download when SourcePath is empty.
	URL         string `json:"url"`
	ArchiveRoot string `json:"archive_root"`
	Fetcher     string `json:"fetcher"`
	MaxBytes    int64  `json:"max_bytes"`
	TimeoutS    float64 `json:"timeout_s"`
}

type Result struct {
	OK        bool   `json:"ok"`
	SHA256    string `json:"sha256,omitempty"`
	SizeBytes int64  `json:"size_bytes,omitempty"`
	Path      string `json:"path,omitempty"`
	Fetcher   string `json:"fetcher,omitempty"`
	Error     string `json:"error,omitempty"`
	DatasetID string `json:"dataset_id,omitempty"`
}

func blobPath(root, sha string) string {
	return filepath.Join(root, "blobs", "sha256", sha[:2], sha[2:])
}

func publishLocalFile(t Ticket) Result {
	fetcher := t.Fetcher
	if fetcher == "" {
		fetcher = "meridian-acquire-go/0.1"
	}
	if t.TicketVersion != 1 {
		return Result{OK: false, Error: "unsupported ticket_version"}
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

// rejectNonPublicHost resolves the URL hostname and refuses private,
// loopback, link-local, and unspecified addresses (SSRF guard). Full
// DNS-pinning parity with Python urlsafety remains a later slice.
func rejectNonPublicHost(raw string) error {
	u, err := url.Parse(raw)
	if err != nil {
		return err
	}
	host := u.Hostname()
	if host == "" {
		return fmt.Errorf("missing host")
	}
	if ip := net.ParseIP(host); ip != nil {
		if !ip.IsGlobalUnicast() || ip.IsPrivate() || ip.IsLoopback() ||
			ip.IsLinkLocalUnicast() || ip.IsLinkLocalMulticast() {
			return fmt.Errorf("non-public IP literal refused")
		}
		return nil
	}
	ips, err := net.LookupIP(host)
	if err != nil {
		return err
	}
	if len(ips) == 0 {
		return fmt.Errorf("no A/AAAA records")
	}
	for _, ip := range ips {
		if ip.IsPrivate() || ip.IsLoopback() || ip.IsLinkLocalUnicast() ||
			ip.IsLinkLocalMulticast() || ip.IsUnspecified() || !ip.IsGlobalUnicast() {
			return fmt.Errorf("resolved non-public address refused")
		}
	}
	return nil
}

func downloadHTTPS(t Ticket) (string, error) {
	timeout := 120 * time.Second
	if t.TimeoutS > 0 {
		timeout = time.Duration(t.TimeoutS * float64(time.Second))
	}
	if err := rejectNonPublicHost(t.URL); err != nil {
		return "", fmt.Errorf("url safety: %w", err)
	}
	client := &http.Client{
		Timeout: timeout,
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
	req, err := http.NewRequest(http.MethodGet, t.URL, nil)
	if err != nil {
		return "", err
	}
	req.Header.Set("User-Agent", "meridian-acquire-go/0.1")
	resp, err := client.Do(req)
	if err != nil {
		return "", err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return "", fmt.Errorf("http status %d", resp.StatusCode)
	}
	tmp, err := os.CreateTemp("", "meridian-acquire-*")
	if err != nil {
		return "", err
	}
	defer tmp.Close()
	var reader io.Reader = resp.Body
	if t.MaxBytes > 0 {
		reader = io.LimitReader(resp.Body, t.MaxBytes+1)
	}
	n, err := io.Copy(tmp, reader)
	if err != nil {
		_ = os.Remove(tmp.Name())
		return "", err
	}
	if t.MaxBytes > 0 && n > t.MaxBytes {
		_ = os.Remove(tmp.Name())
		return "", fmt.Errorf("response exceeds max_bytes")
	}
	return tmp.Name(), nil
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

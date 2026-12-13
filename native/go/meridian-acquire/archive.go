package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"time"

	meridianhash "github.com/bhogesararam23/meridian-geospatial-platform/native/go/meridian-hash"
)

// Ticket is the first-slice acquire job (local file only).
type Ticket struct {
	TicketVersion int    `json:"ticket_version"`
	DatasetID     string `json:"dataset_id"`
	// SourcePath is a local file to ingest (file:// tickets only in v1).
	SourcePath  string `json:"source_path"`
	ArchiveRoot string `json:"archive_root"`
	Fetcher     string `json:"fetcher"`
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
	if t.SourcePath == "" || t.ArchiveRoot == "" {
		return Result{OK: false, Error: "source_path and archive_root required"}
	}
	sha, size, err := meridianhash.HexOfFile(t.SourcePath)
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
	if err := copyFile(t.SourcePath, tmp); err != nil {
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

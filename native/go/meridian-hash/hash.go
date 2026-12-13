// Package meridianhash provides streaming SHA-256 helpers that match
// Meridian's Python archive checksum contract (hex lowercase).
package meridianhash

import (
	"crypto/sha256"
	"encoding/hex"
	"io"
	"os"
)

// HexOfBytes returns the lowercase hex SHA-256 of data.
func HexOfBytes(data []byte) string {
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:])
}

// HexOfReader streams r and returns lowercase hex SHA-256.
func HexOfReader(r io.Reader) (string, int64, error) {
	h := sha256.New()
	n, err := io.Copy(h, r)
	if err != nil {
		return "", n, err
	}
	return hex.EncodeToString(h.Sum(nil)), n, nil
}

// HexOfFile streams a file path.
func HexOfFile(path string) (string, int64, error) {
	f, err := os.Open(path)
	if err != nil {
		return "", 0, err
	}
	defer f.Close()
	return HexOfReader(f)
}

package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"

	meridianhash "github.com/bhogesararam23/meridian-geospatial-platform/native/go/meridian-hash"
)

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "usage: meridian-hash <file|->")
		os.Exit(2)
	}
	arg := os.Args[1]
	var (
		hex string
		n   int64
		err error
	)
	if arg == "-" {
		hex, n, err = meridianhash.HexOfReader(os.Stdin)
	} else {
		hex, n, err = meridianhash.HexOfFile(arg)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	_ = json.NewEncoder(os.Stdout).Encode(map[string]any{
		"sha256":     hex,
		"size_bytes": n,
	})
	_ = io.Discard
}

package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"
)

func main() {
	if len(os.Args) >= 2 {
		switch os.Args[1] {
		case "version", "health":
			enc := json.NewEncoder(os.Stdout)
			enc.SetIndent("", "  ")
			_ = enc.Encode(map[string]any{
				"ok":      true,
				"service": "meridian-acquire",
				"version": AcquireVersion,
				"status":  "ready",
				"ops": []string{
					"publish", "check_url", "hash_file", "head_url",
					"verify_blob", "verify_blobs", "stat_blob", "has_blob",
					"purge_tmp", "list_blobs", "inventory_blobs",
					"list_zip_members",
					"worker",
				},
			})
			return
		case "worker":
			os.Exit(runWorker(
				parseConcurrency(os.Args[2:]),
				os.Stdin,
				os.Stdout,
				parseIdempoFile(os.Args[2:]),
				parseRatePerSec(os.Args[2:]),
				parseRateTable(os.Args[2:]),
			))
		}
	}
	var data []byte
	var err error
	if len(os.Args) >= 2 && os.Args[1] != "-" {
		data, err = os.ReadFile(os.Args[1])
	} else {
		data, err = io.ReadAll(os.Stdin)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	res := runTicketJSON(data)
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	_ = enc.Encode(res)
	if !res.OK {
		os.Exit(1)
	}
}

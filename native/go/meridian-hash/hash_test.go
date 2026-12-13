package meridianhash

import (
	"strings"
	"testing"
)

func TestHexOfBytesEmpty(t *testing.T) {
	// echo -n | sha256sum
	want := "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
	if got := HexOfBytes(nil); got != want {
		t.Fatalf("got %s want %s", got, want)
	}
}

func TestHexOfBytesKnown(t *testing.T) {
	want := "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae" // "foo"
	if got := HexOfBytes([]byte("foo")); got != want {
		t.Fatalf("got %s want %s", got, want)
	}
}

func TestHexOfReader(t *testing.T) {
	hex, n, err := HexOfReader(strings.NewReader("foo"))
	if err != nil {
		t.Fatal(err)
	}
	if n != 3 {
		t.Fatalf("size %d", n)
	}
	if hex != HexOfBytes([]byte("foo")) {
		t.Fatalf("mismatch %s", hex)
	}
}

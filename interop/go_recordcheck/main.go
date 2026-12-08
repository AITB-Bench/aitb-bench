// Command go_recordcheck recomputes an RFC 9162 inclusion proof with an implementation that is
// not AITB's: golang.org/x/mod/sumdb/tlog, the package Go itself uses for the checksum database.
//
// Why this exists: the negative vectors in ../../vectors/size_binding_negative.json are supposed
// to be *rejected*. If the only thing rejecting them is the reducer that ships with them, the
// reading proves nothing about anyone else. This binary lets a stranger check the other side of
// that claim without trusting our code.
//
// Input (stdin, one JSON object):
//
//	{"index": 1000, "leafHash": "hex40", "size": 4163431, "root": "hex40", "hashes": ["hex40", ...]}
//
// Output (stdout): {"accepted": true|false, "err": "..."}
//
// Exit code: 0 if the proof verifies at the given size, 1 if it does not, 2 on bad input.
package main

import (
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"

	"golang.org/x/mod/sumdb/tlog"
)

type request struct {
	Index    int64    `json:"index"`
	LeafHash string   `json:"leafHash"`
	Size     int64    `json:"size"`
	Root     string   `json:"root"`
	Hashes   []string `json:"hashes"`
}

func fail(format string, a ...any) {
	fmt.Printf(`{"accepted":false,"err":%q}`+"\n", fmt.Sprintf(format, a...))
	os.Exit(2)
}

func main() {
	var r request
	if err := json.NewDecoder(os.Stdin).Decode(&r); err != nil {
		fail("decode: %v", err)
	}
	leafBytes, err := hex.DecodeString(r.LeafHash)
	if err != nil || len(leafBytes) != 32 {
		fail("leafHash: want 32 bytes of hex")
	}
	rootBytes, err := hex.DecodeString(r.Root)
	if err != nil || len(rootBytes) != 32 {
		fail("root: want 32 bytes of hex")
	}

	var leaf, root tlog.Hash
	copy(leaf[:], leafBytes)
	copy(root[:], rootBytes)

	proof := make(tlog.RecordProof, 0, len(r.Hashes))
	for _, h := range r.Hashes {
		b, err := hex.DecodeString(h)
		if err != nil || len(b) != 32 {
			fail("hashes: want 32 bytes of hex each")
		}
		var x tlog.Hash
		copy(x[:], b)
		proof = append(proof, x)
	}

	// CheckRecord(proof, treeSize, treeHash, recordIndex, recordHash)
	if err := tlog.CheckRecord(proof, r.Size, root, r.Index, leaf); err != nil {
		out, _ := json.Marshal(map[string]any{"accepted": false, "err": err.Error()})
		fmt.Println(string(out))
		os.Exit(1)
	}
	fmt.Println(`{"accepted":true,"err":""}`)
}
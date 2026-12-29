#!/usr/bin/env python3
"""Build the fixed Fasih voice pack (voice-pack-v2) from the published voice-pack-v1 pack.

The fix is data only, inside the pack:
  * the aligner left a spurious ~12 ms "vowel" phone after the last consonant of 4382 of the 6496
    corpus recordings, so the consonant was never marked as followed by a pause and the engine
    never appended the recording's own release at the end of an utterance (the last letter of a
    word was cut). Those vowel units are removed and the consonant before them is marked
    next_name=pau, so the engine's phrase-end release works.
  * weights.txt gets a stronger next_name weight so the phrase-final unit is actually chosen.
No engine code, no retraining, no new audio: units.bin and weights.txt only, and the audio packets
the removed units kept alive are pruned again so the pack stays inside the v1 size.
"""
import os, io, struct, zipfile, subprocess, sys, urllib.request
import numpy as np

SRC = "https://github.com/jaybyhany672-boop/fasih-voice-builder/releases/download/voice-pack-v1/Fasih-voice-Marco.zip"
OUT = "Fasih-voice-Marco-v2.zip"
LIMIT = 212969182          # the v1 pack size: the new pack must not be bigger
KEEP_MS = 125.0            # audio kept around every unit, as in the v1 pack
W = "work"
os.makedirs(W, exist_ok=True)

def download(url, path):
    print("downloading", url)
    req = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=600) as r, open(path, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b: break
            f.write(b)
    print("  %.1f MB" % (os.path.getsize(path) / 1e6))

def unpack_vq(q):
    """FSUQ0003 (what a pack carries) -> FSUV0003 (what the engine reads), as the Fasih add-on does."""
    assert q[:8] == b"FSUQ0003"
    nu, nutt, jd, nc, sr = struct.unpack_from("<IIIII", q, 8)
    D = jd + 1; rec = 16 + nc + 2 * D
    hl = 28 + 4 * jd + 20 * nutt + (nu + 7) // 8
    p = hl
    M, nrest = struct.unpack_from("<II", q, p); p += 8
    groups = []
    for _ in range(M):
        g0, gl = struct.unpack_from("<II", q, p); p += 8; w = 2 * gl
        book = [q[p + i * w:p + (i + 1) * w] for i in range(256)]
        p += 256 * w
        groups.append((g0, gl, book))
    fixed = 16 + nc
    out = bytearray(hl + nu * rec + nrest * 2 * D)
    out[:8] = b"FSUV0003"; out[8:hl] = q[8:hl]
    mv = memoryview(q)
    for j in range(fixed):
        out[hl + j:hl + nu * rec:rec] = mv[p + j * nu:p + (j + 1) * nu]
    p += fixed * nu
    ne = nu + nrest; rbase = hl + nu * rec
    for gi, (g0, gl, book) in enumerate(groups):
        codes = q[p + gi * ne:p + (gi + 1) * ne]; w = 2 * gl
        piece = b"".join(map(book.__getitem__, codes))
        for j in range(w):
            col = piece[j::w]
            out[hl + fixed + 2 * g0 + j:hl + nu * rec:rec] = col[:nu]
            if nrest:
                out[rbase + 2 * g0 + j::2 * D] = col[nu:]
    return bytes(out), (nu, nutt, jd, nc, sr)

def patch_vq(q, pairs, pau):
    """Same edits on the packed table: only the fixed-field columns change, so the join-feature
    codebooks stay exactly as they were and the file keeps its size."""
    out = bytearray(q)
    nu, nutt, jd, nc, sr = struct.unpack_from("<IIIII", q, 8)
    hl = 28 + 4 * jd + 20 * nutt + (nu + 7) // 8
    p = hl
    M, _ = struct.unpack_from("<II", out, p); p += 8
    for _ in range(M):
        g0, gl = struct.unpack_from("<II", out, p); p += 8; p += 256 * 2 * gl
    base = p
    for L, P in pairs:
        out[base + (16 + 2) * nu + P] = pau      # ctx next_name of the real final phone
        out[base + 3 * nu + (L - 1)] = 255       # quality: the spurious vowel h0
        out[base + 3 * nu + L] = 255             # quality: the spurious vowel h1
    return bytes(out)

def prune_audio(opa, u, keep_ms):
    """Drops the Opus packets no kept unit can reach (the engine never decodes them)."""
    assert opa[:8] == b"FSOP0002"
    nu, nutt, jd, nc, sr = struct.unpack_from("<IIIII", u, 8)
    rec = 16 + nc + 2 * (jd + 1); h = 28 + 4 * jd + 20 * nutt + (nu + 7) // 8
    raw = np.frombuffer(u, np.uint8, nu * rec, h).reshape(nu, rec)
    q = raw[:, 3]; utt = raw[:, 4:8].copy().view("<u4").ravel()
    a = raw[:, 8:12].copy().view("<u4").ravel().astype(np.int64)
    b = raw[:, 12:16].copy().view("<u4").ravel().astype(np.int64)
    M = int(sr * keep_ms / 1000)
    n2, sr2, FR, la = struct.unpack_from("<IIII", opa, 8)
    assert n2 == nutt
    tab = [struct.unpack_from("<QII", opa, 24 + 16 * i) for i in range(nutt)]
    by = [[] for _ in range(nutt)]
    for i in np.where(q != 255)[0]:
        by[utt[i]].append((a[i] - M, b[i] + M))
    out = bytearray(b"FSOP0002") + struct.pack("<IIII", nutt, sr2, FR, la)
    body = bytearray(); newtab = []; before = after = 0
    for i, (off, nf, ns) in enumerate(tab):
        sizes = np.frombuffer(opa, "<u2", nf, off).astype(np.int64)
        pk = opa[off + 2 * nf: off + 2 * nf + int(sizes.sum())]
        po = np.concatenate([[0], np.cumsum(sizes)])
        keep = np.zeros(nf, bool)
        for lo, hi in by[i]:
            f0 = max(0, int((lo + la) // FR)); f1 = min(nf, int((hi + la) // FR) + 1)
            keep[f0:f1] = True
        ns_ = np.where(keep, sizes, 0)
        newtab.append((len(body), nf, ns))
        body += ns_.astype("<u2").tobytes()
        for f in np.where(keep)[0]:
            body += pk[po[f]:po[f + 1]]
        before += int(sizes.sum()); after += int(ns_.sum())
    base = 24 + 16 * nutt
    for off, nf, ns in newtab:
        out += struct.pack("<QII", base + off, nf, ns)
    out += body
    print("audio.opa: %.1f -> %.1f MB of packets" % (before / 1e6, after / 1e6))
    return bytes(out)

def main():
    src = os.path.join(W, "v1.zip")
    download(SRC, src)
    z = zipfile.ZipFile(src)
    names = z.namelist()
    print("entries:", names)
    data = {n: z.read(n) for n in names}
    q = data["data/units.bin.q"]
    u, (nu, nutt, jd, nc, sr) = unpack_vq(q)
    print("units %d, recordings %d" % (nu, nutt))

    phones = data["data/phones.txt"].decode().split()
    ctxlines = [l.split("\t") for l in data["data/context.txt"].decode().split("\n") if l.count("\t") == 2]
    vocab = {p[0]: p[2].split() for p in ctxlines}
    PAU = vocab["next_name"].index("pau")
    VOWELS = {"i", "u", "a", "aa", "ii", "uu"}

    rec = 16 + nc + 2 * (jd + 1); h = 28 + 4 * jd + 20 * nutt + (nu + 7) // 8
    raw = np.frombuffer(u, np.uint8, nu * rec, h).reshape(nu, rec)
    phone = raw[:, 0:2].copy().view("<u2").ravel(); half = raw[:, 2]
    uidx = raw[:, 4:8].copy().view("<u4").ravel()
    a = raw[:, 8:12].copy().view("<u4").ravel().astype(np.int64)
    b = raw[:, 12:16].copy().view("<u4").ravel().astype(np.int64)
    maxb = np.zeros(nutt, dtype=np.int64); np.maximum.at(maxb, uidx, b)
    pairs = []
    for L in np.where(b == maxb[uidx])[0]:
        L = int(L)
        if phones[phone[L]] not in VOWELS: continue
        if (b[L] - a[L]) / 24 > 30: continue
        if L < 2: continue
        if not (half[L - 1] == 0 and b[L - 1] == a[L] and half[L - 2] == 1 and b[L - 2] == a[L - 1]):
            continue
        pairs.append((L, L - 2))
    print("recordings with a spurious final vowel:", len(pairs))
    if not pairs:
        sys.exit("nothing to fix - the pack does not look like voice-pack-v1")

    q2 = patch_vq(q, pairs, PAU)
    assert len(q2) == len(q)
    # the same removals on the engine-format table, so the audio prune sees them
    u2 = bytearray(u)
    for L, P in pairs:
        u2[h + L * rec + 3] = 255
        u2[h + (L - 1) * rec + 3] = 255
    opa2 = prune_audio(data["data/audio.opa"], bytes(u2), KEEP_MS)
    weights = data["data/weights.txt"].decode().strip().split("\n")
    weights = [w for w in weights if not w.startswith("next_name")]
    weights.append("next_name 12")
    data["data/weights.txt"] = ("\n".join(weights) + "\n").encode()

    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as o:
        for n in names:
            if n == "data/units.bin.q":
                o.writestr(n, q2, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
            elif n == "data/audio.opa":
                o.writestr(n, opa2, compress_type=zipfile.ZIP_STORED)
            elif n == "data/weights.txt":
                o.writestr(n, data[n], compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
            else:
                o.writestr(n, data[n], compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    size = os.path.getsize(OUT)
    print("pack: %s  %d bytes (limit %d)" % (OUT, size, LIMIT))
    if size > LIMIT:
        sys.exit("pack is larger than the v1 pack")

if __name__ == "__main__":
    main()

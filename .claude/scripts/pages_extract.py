#!/usr/bin/env python3
"""Extract readable text from an Apple Pages (.pages) document.

Pages files are zip archives of snappy-compressed protobuf records (.iwa).
This decompresses them and prints the document's text (body from
Index/Document.iwa, tables from Index/Tables/DataList-*.iwa) as printable
runs in file order. Layout and styling are not preserved; tables come out
as cell strings in column-then-row order, so they need reassembling by eye.

Usage: python3 -I pages_extract.py <file.pages>
Output is rough by design: check it against preview.jpg (first page) before
trusting the order. For a faithful copy, open the file in Pages and export
to PDF or docx instead.
"""
import io, os, re, sys, tempfile, zipfile


def snappy_decompress(data):
    i, length = 0, 0
    while True:
        b = data[i]; i += 1
        length |= (b & 0x7F) << 7 * (i - 1)
        if not b & 0x80: break
    out = bytearray()
    n = len(data)
    while i < n:
        tag = data[i]; i += 1
        t = tag & 3
        if t == 0:
            ln = tag >> 2
            if ln >= 60:
                extra = ln - 59
                ln = int.from_bytes(data[i:i + extra], 'little'); i += extra
            ln += 1
            if i + ln > n: raise ValueError('literal overrun')
            out += data[i:i + ln]; i += ln
        else:
            if t == 1:
                ln = 4 + ((tag >> 2) & 7)
                off = ((tag >> 5) << 8) | data[i]; i += 1
            elif t == 2:
                ln = (tag >> 2) + 1
                off = int.from_bytes(data[i:i + 2], 'little'); i += 2
            else:
                ln = (tag >> 2) + 1
                off = int.from_bytes(data[i:i + 4], 'little'); i += 4
            if off > len(out) or off < 1: raise ValueError('bad offset')
            for _ in range(ln):
                out.append(out[len(out) - off])
    if len(out) != length: raise ValueError(f'length mismatch {len(out)} != {length}')
    return bytes(out)


def decomp_iwa_bytes(data):
    """An .iwa file is a series of chunks: 1 type byte + 3-byte LE length.
    Chunks with type 0x00 still hold a snappy block here, so always try
    snappy first and fall back to raw bytes."""
    out = b''
    pos = 0
    while pos < len(data):
        clen = int.from_bytes(data[pos + 1:pos + 4], 'little')
        pos += 4
        chunk = data[pos:pos + clen]
        pos += clen
        try:
            out += snappy_decompress(chunk)
        except Exception:
            out += chunk
    return out


RUN_RE = re.compile(rb'[\x20-\x7e\xc2-\xf4][\x20-\x7e\x80-\xbf\xc2-\xf4\n\t]{3,}')


def extract(pages_path):
    with zipfile.ZipFile(pages_path) as z:
        names = [n for n in z.namelist() if n.endswith('.iwa') and
                 ('/Document.iwa' in n or '/DataList' in n)]
        for name in sorted(names, key=lambda n: ('/Document.iwa' not in n, n)):
            blob = decomp_iwa_bytes(z.read(name))
            runs = RUN_RE.findall(blob)
            texts = [r.decode('utf-8', errors='ignore').strip() for r in runs]
            texts = [t for t in texts if re.search(r'[A-Za-z]{2,}', t)
                     and not re.fullmatch(r'[iBPF]*', t.replace('\t', 'i'))]
            if texts:
                print(f'### {os.path.basename(name)}')
                for t in texts:
                    print(t)
                print()


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    extract(sys.argv[1])

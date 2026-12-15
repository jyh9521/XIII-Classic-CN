"""Minimal reader for XIII (Unreal Engine 2, package version 100) packages."""
import struct, sys

class Reader:
    def __init__(self, data, pos=0):
        self.d = data; self.p = pos
    def u8(self):
        v = self.d[self.p]; self.p += 1; return v
    def i32(self):
        v = struct.unpack_from('<i', self.d, self.p)[0]; self.p += 4; return v
    def u32(self):
        v = struct.unpack_from('<I', self.d, self.p)[0]; self.p += 4; return v
    def u16(self):
        v = struct.unpack_from('<H', self.d, self.p)[0]; self.p += 2; return v
    def f32(self):
        v = struct.unpack_from('<f', self.d, self.p)[0]; self.p += 4; return v
    def idx(self):
        b0 = self.u8(); neg = b0 & 0x80; v = b0 & 0x3f
        if b0 & 0x40:
            sh = 6
            while True:
                b = self.u8(); v |= (b & 0x7f) << sh; sh += 7
                if not b & 0x80: break
        return -v if neg else v
    def bytes(self, n):
        v = self.d[self.p:self.p+n]; self.p += n; return v
    def fstr(self):
        n = self.idx()
        if n == 0: return ''
        if n < 0:
            raw = self.bytes(-n * 2); return raw.decode('utf-16le').rstrip('\0')
        raw = self.bytes(n); return raw[:-1].decode('latin-1')

def write_idx(v):
    out = bytearray(); a = abs(v)
    b0 = (0x80 if v < 0 else 0) | (a & 0x3f) | (0x40 if a >= 0x40 else 0)
    out.append(b0); a >>= 6
    while a:
        b = a & 0x7f; a >>= 7
        if a: b |= 0x80
        out.append(b)
    return bytes(out)

class Package:
    def __init__(self, path):
        self.path = path
        self.data = open(path, 'rb').read()
        r = Reader(self.data)
        assert r.u32() == 0x9E2A83C1
        self.version = r.u16(); self.licensee = r.u16()
        self.flags = r.u32()
        nc, no, ec, eo, ic, io = (r.u32() for _ in range(6))
        self.guid = r.bytes(16)
        gc = r.u32(); self.gens = [(r.u32(), r.u32()) for _ in range(gc)]
        self.header_end = r.p
        r.p = no; self.names = []
        for _ in range(nc):
            n = r.fstr(); fl = r.u32(); self.names.append((n, fl))
        r.p = io; self.imports = []
        for _ in range(ic):
            cp = r.idx(); cn = r.idx(); pk = r.i32(); on = r.idx()
            self.imports.append(dict(class_package=cp, class_name=cn, package=pk, name=on))
        r.p = eo; self.exports = []
        for _ in range(ec):
            e = dict(cls=r.idx(), sup=r.idx(), package=r.i32(), name=r.idx(), flags=r.u32(), size=r.idx())
            e['offset'] = r.idx() if e['size'] > 0 else 0
            self.exports.append(e)
        self.name_off, self.import_off, self.export_off = no, io, eo
    def name(self, i): return self.names[i][0]
    def obj_name(self, ref):
        if ref == 0: return 'None'
        if ref > 0: return self.name(self.exports[ref-1]['name'])
        return self.name(self.imports[-ref-1]['name'])
    def class_name(self, e):
        return 'Class' if e['cls'] == 0 else self.obj_name(e['cls'])
    def full_name(self, ref):
        parts = []
        while ref:
            parts.append(self.obj_name(ref))
            ref = self.exports[ref-1]['package'] if ref > 0 else self.imports[-ref-1]['package']
        return '.'.join(reversed(parts))
    def export_data(self, e):
        return self.data[e['offset']:e['offset']+e['size']]

PROP_TYPES = {1:'byte',2:'int',3:'bool',4:'float',5:'object',6:'name',7:'string',8:'class',9:'array',10:'struct',11:'vector',12:'rotator',13:'str',14:'map',15:'fixedarray'}

def read_props(pkg, r):
    props = []
    while True:
        start = r.p
        nm = pkg.name(r.idx())
        if nm == 'None': break
        info = r.u8(); t = info & 0x0f; szc = (info >> 4) & 7; arr = info & 0x80
        sname = pkg.name(r.idx()) if t == 10 else None
        size = {0:1,1:2,2:4,3:12,4:16}.get(szc)
        if size is None:
            size = r.u8() if szc == 5 else r.u16() if szc == 6 else r.i32()
        aidx = 0
        if arr and t != 3:
            b = r.u8()
            if b & 0x80:
                if b & 0x40: aidx = ((b & 0x3f) << 24) | (r.u8() << 16) | (r.u8() << 8) | r.u8()
                else: aidx = ((b & 0x7f) << 8) | r.u8()
            else: aidx = b
        vstart = r.p
        val = r.bytes(size)
        if t == 3: val = bool(arr)
        elif t == 2: val = struct.unpack('<i', val)[0]
        elif t == 4: val = struct.unpack('<f', val)[0]
        elif t == 1 and size == 1: val = val[0]
        elif t in (5, 8): val = Reader(val).idx()
        elif t == 6: val = pkg.name(Reader(val).idx())
        props.append(dict(name=nm, type=PROP_TYPES.get(t, t), struct=sname, index=aidx, value=val, start=start, vstart=vstart, size=size))
    return props

if __name__ == '__main__':
    p = Package(sys.argv[1])
    print('version', p.version, p.licensee, 'names', len(p.names), 'exports', len(p.exports), 'imports', len(p.imports))
    for i, e in enumerate(p.exports):
        print(i+1, p.class_name(e), p.full_name(i+1), e['size'], hex(e['offset']), hex(e['flags']))

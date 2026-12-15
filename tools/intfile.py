"""Parse and rebuild the game's .int localisation files.

The files are Windows-1252 ini text. A value is either plain text up to the end of the line, a
quoted string, or a struct/array literal such as
    Speakers=((PawnName="FBI1a",Sentences=("Line one","Line two")))
Every display string becomes one span with a stable id:
    <file>:<section>:<key>#<n>            plain or quoted value (n counts repeated keys)
    <file>:<section>:<key>#<n>/<field>.<m> m-th quoted literal inside a struct value
"""
import re
from dataclasses import dataclass, field

ENCODING = 'cp1252'

# Files the game draws on its own canvas. The others feed Windows dialogs, logs and the editor,
# which would show the two-byte encoding as mojibake, so they stay English.
CANVAS_FILES_EXCLUDED = {'core', 'editor', 'xiiied', 'uweb', 'window', 'windrv', 'd3ddrv', 'ipdrv', 'startup'}

# Quoted literals that are identifiers, not display text.
STRUCT_FIELD_DENY = {'PawnName', 'Caption', 'Parent', 'ClassName', 'Name', 'Class', 'MetaClass', 'Category'}
# In [Public] only these are shown to the player (multiplayer map and character names).
PUBLIC_FIELD_ALLOW = {'Description', 'ReadableName'}
# Whole sections that are engine plumbing.
SECTION_DENY = {('engine', 'Errors'), ('engine', 'Public'), ('engine', 'ServerCommandlet')}
KEY_DENY = {'Language', 'LangId', 'SubLangId'}

LITERAL = re.compile(r'"([^"]*)"')


@dataclass
class Span:
    id: str
    file: str
    section: str
    key: str
    text: str
    start: int          # byte range of the text inside the line
    end: int
    line: int
    context: str = ''


@dataclass
class IntFile:
    name: str
    lines: list = field(default_factory=list)   # raw lines (str, decoded cp1252, no newline)
    newline: str = '\r\n'
    spans: list = field(default_factory=list)


def _field_before(value, pos):
    """Name of the struct field a literal at pos belongs to (Sentences=( "a","b" ) -> Sentences)."""
    depth = 0
    i = pos - 1
    while i >= 0:
        ch = value[i]
        if ch == '"':
            # skip over a previous literal
            j = value.rfind('"', 0, i)
            i = j - 1
            continue
        if ch == ')':
            depth += 1
        elif ch == '(':
            if depth == 0:
                # literal directly inside an array: field is the name before "=("
                m = re.search(r'(\w+)\s*=\s*$', value[:i])
                if m:
                    return m.group(1)
            else:
                depth -= 1
        elif ch == '=' and depth == 0:
            m = re.search(r'(\w+)\s*$', value[:i])
            return m.group(1) if m else ''
        elif ch == ',' and depth == 0:
            pass
        i -= 1
    return ''


def parse(path, display_name=None):
    raw = open(path, 'rb').read()
    text = raw.decode(ENCODING, errors='strict')
    nl = '\r\n' if '\r\n' in text else '\n'
    f = IntFile(display_name or path.replace('\\', '/').split('/')[-1], text.split(nl), nl)
    base = f.name.rsplit('.', 1)[0].lower()
    section = ''
    seen_sections = {}
    counts = seen_sections.setdefault(section, {})
    for ln, line in enumerate(f.lines):
        s = line.strip()
        if not s or s.startswith(';'):
            continue
        if s.startswith('[') and s.endswith(']'):
            section = s[1:-1]
            # A section may appear more than once; keep counting keys across.
            counts = seen_sections.setdefault(section, {})
            continue
        if '=' not in line:
            continue
        eq = line.index('=')
        key = line[:eq].strip()
        n = counts.get(key, 0)
        counts[key] = n + 1
        if key in KEY_DENY or (base, section) in SECTION_DENY:
            continue
        vstart = eq + 1
        while vstart < len(line) and line[vstart] == ' ':
            vstart += 1
        value = line[vstart:]
        sid = f'{f.name}:{section}:{key}#{n}'
        if value.startswith('"(') and value.rstrip().endswith(')"'):
            # A struct literal wrapped in quotes; parse it as a struct.
            vstart += 1
            value = value[1:]
        if value.startswith('('):
            occ = {}
            for m in LITERAL.finditer(value):
                fld = _field_before(value, m.start())
                if fld in STRUCT_FIELD_DENY:
                    continue
                if section == 'Public' and fld not in PUBLIC_FIELD_ALLOW:
                    continue
                k = occ.get(fld, 0)
                occ[fld] = k + 1
                f.spans.append(Span(f'{sid}/{fld}.{k}', f.name, section, key, m.group(1),
                                    vstart + m.start(1), vstart + m.end(1), ln))
        else:
            if section == 'Public':
                continue
            if value.startswith('"') and value.rstrip().endswith('"') and len(value.rstrip()) >= 2:
                body = value.rstrip()
                f.spans.append(Span(sid, f.name, section, key, body[1:-1], vstart + 1, vstart + len(body) - 1, ln))
            else:
                body = value.rstrip(' \t')
                f.spans.append(Span(sid, f.name, section, key, body, vstart, vstart + len(body), ln))
    # Speaker context for dialogue lines.
    for sp in f.spans:
        if '/Sentences.' in sp.id:
            line = f.lines[sp.line]
            before = line[:sp.start]
            m = list(re.finditer(r'PawnName="([^"]*)"', before))
            if m:
                sp.context = f'speaker {m[-1].group(1)}'
    return f


def rebuild(f, replacements):
    """replacements: span id -> bytes (already encoded). Returns the new file as bytes."""
    by_line = {}
    for sp in f.spans:
        if sp.id in replacements:
            by_line.setdefault(sp.line, []).append(sp)
    out = []
    for ln, line in enumerate(f.lines):
        raw = line.encode(ENCODING)
        if ln in by_line:
            # Work in characters: cp1252 is one byte per character, so offsets carry over.
            parts, pos = [], 0
            for sp in sorted(by_line[ln], key=lambda s: s.start):
                parts.append(raw[pos:sp.start])
                parts.append(replacements[sp.id])
                pos = sp.end
            parts.append(raw[pos:])
            raw = b''.join(parts)
        out.append(raw)
    return f.newline.encode().join(out)

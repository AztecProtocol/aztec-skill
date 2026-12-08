#!/usr/bin/env python3
"""Render the skill body's two decision graphs as standalone interactive pages.

    python3 tools/decision-graphs/build.py            # writes tools/decision-graphs/out/*.html

Reads the live skill body every run, so the pages always match it. Each graph section
(§5.4 state variables, §8.2 private logs) is split into: the preamble (How to use it,
For every ...), the nodes and the tail (Leaves at a glance and later parts).

Two section formats are read, chosen per section by whether it has "#### GraphNode:" headings
(both graphs use the GraphNode format since 2026-11-25; the old-format reader is kept for older copies):
- old format: a node is a top-level "- **Name** ..." bullet after
  "The graph:"; a leaf is any bullet with "Support:" and "Trodden:" child lines; go-to edges come
  from "go to / back to / then run / start at **Name**".
- new format: a node is a "#### GraphNode: Name"
  heading, optionally followed directly by one plain line (a provenance note such as "(agent
  addition, ...)", or "(leaf)" for a node that is itself a leaf and has no Question: its bullets are
  all "Info: ", including its two leaf tags), then a "Question (KIND): ..." bullet. Its children are branches
  ("Answer (...): ..." or "Case (...): ...") and information bullets that start "Info: ". A leaf is any bullet with
  "Info: Support:" and "Info: Trodden:" child lines. Go-to edges come from
  "GoTo [Name](#graphnode-...)" and "then run [Name](#graphnode-...)", so the edge set matches the
  old format's. The graph ends at the first plain line after a blank line (the "Leaves at a glance" tail).
In both formats every other reference to a node (bold name or graphnode link) is still a link.
"""
import html, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = pathlib.Path(__file__).resolve().parent / "out"
GRAPHS = [
    {"sec": "5.4", "file": "state-graph.html", "title": "State Variable Graph",
     "kicker": "Aztec v6 Skill · full-skill.md §5.4", "unit": "piece of state"},
    {"sec": "8.2", "file": "logs-graph.html", "title": "Private Log Graph",
     "kicker": "Aztec v6 Skill · full-skill.md §8.2", "unit": "message"},
]
# Old format "go to **Name**"; new format "GoTo [Name](#graphnode-...)". Group 1 or 2 is the name.
EDGE_RE = re.compile(r"(?i)\b(?:go to|back to|then run|start at|goto)\s+(?:\*\*([^*]+)\*\*|\[([^\]]+)\]\(#graphnode-[^)]*\))")
LINK_RE = re.compile(r"\[([^\]]+)\]\(#graphnode-[^)]*\)")
NODE_H = "#### GraphNode: "
KW_RE = re.compile(r"^((?:Question|Answer|Case) \([^)]*\):|Info:)\s*")


def edge_name(m):
    return m.group(1) or m.group(2)


def tag_text(text, tag):
    """The leaf-tag value if text is a leaf-tag line ("Support: ..." or "Info: Support: ..."), else None."""
    for pre in (f"{tag}: ", f"Info: {tag}: "):
        if text.startswith(pre):
            return text[len(pre):]
    return None


def body_text(text):
    """A bullet's text without a leading "Info: " (to recognise Why, At the leaf, flags and so on)."""
    return text[len("Info: "):] if text.startswith("Info: ") else text


def section(lines, num):
    start = next(i for i, l in enumerate(lines) if l.startswith(f"### {num} "))
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("### ") or lines[i].startswith("## ")), len(lines))
    return lines[start], lines[start + 1:end]


def parse_blocks(lines):
    """Lines to a list of blocks: ("p", text) or ("list", [items]); item = {"text", "kids"}."""
    blocks, stack = [], []
    for raw in lines:
        if not raw.strip():
            continue
        m = re.match(r"^( *)(?:- |\d+\. )(.*)$", raw)
        if not m:
            stack = []
            blocks.append(("p", raw.strip()))
            continue
        depth = len(m.group(1)) // 2
        item = {"text": m.group(2), "kids": []}
        if depth == 0 or not stack:
            if not blocks or blocks[-1][0] != "list" or not stack:
                blocks.append(("list", []))
            blocks[-1][1].append(item)
            stack = [item]
        else:
            depth = min(depth, len(stack))
            stack = stack[:depth]
            stack[-1]["kids"].append(item)
            stack.append(item)
    return blocks


def norm(name):
    return name.strip().rstrip(".:").strip()


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return "n-" + s[:60]


def classify(item):
    sup = next((v for k in item["kids"] if (v := tag_text(k["text"], "Support")) is not None), None)
    tro = next((v for k in item["kids"] if (v := tag_text(k["text"], "Trodden")) is not None), None)
    if sup is None or tro is None:
        return None
    sl = sup.lower()
    s = "ships" if "aztec.nr ships" in sl else "partly" if sl.startswith("partly") else "not" if "not in aztec.nr" in sl else "ships"
    tl = tro.lower()
    t = "un" if "untrodden" in tl else "well" if "well trodden" in tl else "thin"
    return s, t


class R:
    def __init__(self, names):
        self.names = names  # name -> id

    def inline(self, text):
        t = html.escape(text, quote=False)
        codes = []
        t = re.sub(r"`([^`]+)`", lambda m: (codes.append(m.group(1)), f"\x00{len(codes)-1}\x00")[1], t)
        # A standalone or introduced quote is highlighted when the line ends with [Author].
        t = re.sub(
            r'(^|: )(?:"([^"]+)"|“([^”]+)”)([.!?]? \[Author\])$',
            lambda match: f'{match[1]}<q class="author">{match[2] or match[3]}</q>{match[4]}',
            t,
        )

        def bold(m):
            inner = m.group(1)
            nid = self.names.get(norm(html.unescape(inner)))
            if nid:
                return f'<a class="goto" href="#{nid}" data-to="{nid}">{inner}</a>'
            return f"<b>{inner}</b>"
        t = LINK_RE.sub(bold, t)
        t = re.sub(r"\*\*([^*]+)\*\*", bold, t)
        # New-format structure keywords: "Question (...):", "Answer (...):", "Case (...):", "Info:", "GoTo".
        t = KW_RE.sub(lambda m: f'<span class="kw">{m.group(1)}</span> ', t, count=1)
        t = re.sub(r"\bGoTo\b", '<span class="kw go">GoTo</span>', t)
        t = re.sub(r"(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])", r"<i>\1</i>", t)
        t = t.replace("(agent addition)", '<span class="tag agent">agent addition</span>')
        t = re.sub(r"§(\d+\.\d+)", r'<span class="ref">§\1</span>', t)
        t = t.replace("⚑", '<span class="flag" title="Open question">⚑</span>')
        t = re.sub(r"\x00(\d+)\x00", lambda m: "<code>" + codes[int(m.group(1))] + "</code>", t)
        return t

    def items(self, items, top=False):
        out = ["<ul>"]
        for it in items:
            cls = classify(it)
            txt = it["text"]
            kids = it["kids"]
            attrs, extra = "", ""
            if cls:
                s, t = cls
                attrs = f' class="leaf" data-s="{s}" data-t="{t}"'
                kids = [k for k in kids if tag_text(k["text"], "Support") is None and tag_text(k["text"], "Trodden") is None]
                sup = next(v for k in it["kids"] if (v := tag_text(k["text"], "Support")) is not None)
                tro = next(v for k in it["kids"] if (v := tag_text(k["text"], "Trodden")) is not None)
                extra = ('<div class="tags">'
                         f'<span class="chip s-{s}"><i class="dot"></i>{self.inline(sup)}</span>'
                         f'<span class="chip t-{t}"><i class="ring"></i>{self.inline(tro)}</span></div>')
            elif body_text(txt).startswith(("Off the beaten path", "Underexplored")):
                attrs = ' class="offpath"'
            elif body_text(txt).startswith("⚑"):
                attrs = ' class="flagline"'
            elif re.match(r"^(Why|Why ask|Why constrain|Why the go-to)\b", body_text(txt)):
                attrs = ' class="why"'
            elif body_text(txt).startswith("At the leaf"):
                attrs = ' class="atleaf"'
            elif txt.startswith("Question ("):
                attrs = ' class="question"'
            out.append(f"<li{attrs}><div class=\"t\">{self.inline(txt)}</div>{extra}")
            if kids:
                out.append(self.items(kids))
            out.append("</li>")
        out.append("</ul>")
        return "".join(out)

    def blocks(self, blocks):
        out = []
        for kind, val in blocks:
            if kind == "p":
                out.append(f"<p>{self.inline(val)}</p>")
            else:
                out.append(self.items(val))
        return "\n".join(out)


def count_leaves(item, acc):
    c = classify(item)
    if c:
        acc.append(c)
    for k in item["kids"]:
        count_leaves(k, acc)
    return acc


def has_offpath(item):
    question = next((k for k in item["kids"] if k["text"].startswith("Question (")), None)
    bullets = question["kids"] if question else item["kids"]
    return any(body_text(k["text"]).startswith(("Off the beaten path", "Underexplored")) for k in bullets)


def split_new_format(rest):
    """New format: (graph_lines, tail, nodes). Each node is (name, item) with item["text"] = "**Name**"
    plus any plain line directly under the heading, and item["kids"] = the node's bullets."""
    ti = len(rest)
    for i, l in enumerate(rest):
        if l.strip() and not l.startswith((" ", "-", "#")) and i > 0 and not rest[i - 1].strip():
            ti = i
            break
    graph_lines, tail = rest[:ti], rest[ti:]
    nodes, cur = [], None
    for l in graph_lines:
        if l.startswith(NODE_H):
            cur = {"name": l[len(NODE_H):].strip(), "intro": [], "lines": []}
            nodes.append(cur)
        elif cur is not None:
            if not cur["lines"] and l.strip() and not l.lstrip().startswith("- "):
                cur["intro"].append(l.strip())
            else:
                cur["lines"].append(l)
    out = []
    for n in nodes:
        kids = [it for kind, val in parse_blocks(n["lines"]) if kind == "list" for it in val]
        text = f"**{n['name']}**" + ("".join(" " + x for x in n["intro"]))
        out.append((norm(n["name"]), {"text": text, "kids": kids}))
    return graph_lines, tail, out


def build(g, lines, template):
    head, body = section(lines, g["sec"])
    gi = next(i for i, l in enumerate(body) if l.strip() == "The graph:")
    pre = body[:gi]
    rest = body[gi + 1:]
    for_line = next((l for l in pre if l.startswith("**For:**")), "")
    pre = [l for l in pre if l is not for_line]

    if any(l.startswith(NODE_H) for l in rest):
        graph_lines, tail, nodes = split_new_format(rest)
    else:
        ti = next((i for i, l in enumerate(rest) if l.strip() and not l.startswith((" ", "-"))), len(rest))
        graph_lines, tail = rest[:ti], rest[ti:]
        nodes = []
        for kind, val in parse_blocks(graph_lines):
            if kind == "list":
                for it in val:
                    m = re.match(r"^\*\*([^*]+)\*\*", it["text"])
                    if m:
                        nodes.append((norm(m.group(1)), it))
    names = {}
    for n, _ in nodes:
        names.setdefault(n, slug(n))
    r = R(names)

    node_html, index, edges, mm_nodes = [], [], [], []
    tot = []
    for i, (name, it) in enumerate(nodes):
        nid = names[name]
        leaves = count_leaves(it, [])
        tot += leaves
        off = has_offpath(it)
        own_leaf = classify(it) is not None
        txt = json.dumps
        targets = []
        def walk(x):
            for m in EDGE_RE.finditer(x["text"]):
                tg = norm(edge_name(m))
                if tg in names and tg != name and tg not in targets:
                    targets.append(tg)
            for k in x["kids"]:
                walk(k)
        walk(it)
        edges += [(name, t) for t in targets]
        kind = "leafnode" if own_leaf or "(leaf" in it["text"][:60] else "q"
        s_counts = {k: sum(1 for s, _ in leaves if s == k) for k in ("ships", "partly", "not")}
        t_counts = {k: sum(1 for _, t in leaves if t == k) for k in ("well", "thin", "un")}
        index.append({"id": nid, "name": name, "kind": kind, "off": off, "s": s_counts, "t": t_counts, "n": len(leaves)})
        node_html.append(
            f'<section class="node {kind}{" off" if off else ""}" id="{nid}" data-name="{html.escape(name)}">'
            f'<div class="nodehead"><span class="num">{i+1}</span>'
            f'<button class="fold" aria-label="Fold or unfold this node" title="Fold">▾</button></div>'
            f'<div class="nodebody">{r.items([it])}</div></section>')
        mm_nodes.append((name, nid, kind, off, s_counts, len(leaves)))

    # mermaid map
    idx = {n: f"N{i}" for i, (n, *_r) in enumerate(mm_nodes)}
    mm = ["flowchart TD"]
    for name, nid, kind, off, s, n in mm_nodes:
        lab = name.replace('"', "#quot;")
        if n:
            lab += f"<br/><small>{n} leaf{'s' if n != 1 else ''}: {s['ships']} ship · {s['partly']} part · {s['not']} not</small>"
        shape = f'["{lab}"]' if kind == "leafnode" else f'("{lab}")'
        mm.append(f"  {idx[name]}{shape}")
    for a, b in edges:
        mm.append(f"  {idx[a]} --> {idx[b]}")
    for name, nid, kind, off, s, n in mm_nodes:
        c = "off" if off else ("leafn" if kind == "leafnode" else ("gap" if n and s["not"] == n else "q"))
        mm.append(f"  class {idx[name]} {c}")
    mm += ["  classDef q stroke-width:1.5px",
           "  classDef leafn stroke-dasharray:4 3",
           "  classDef off stroke:#c2410c,stroke-width:2.5px",
           "  classDef gap stroke:#c2410c,stroke-width:2.5px"]

    sec_title = head[4:].strip()
    S = {k: sum(1 for s, _ in tot if s == k) for k in ("ships", "partly", "not")}
    T = {k: sum(1 for _, t in tot if t == k) for k in ("well", "thin", "un")}
    page = (template
            .replace("%%TITLE%%", g["title"])
            .replace("%%KICKER%%", html.escape(g["kicker"]))
            .replace("%%SECTITLE%%", html.escape(sec_title))
            .replace("%%FOR%%", r.inline(for_line.replace("**For:**", "").strip()))
            .replace("%%PRE%%", r.blocks(parse_blocks(pre)))
            .replace("%%NODES%%", "\n".join(node_html))
            .replace("%%TAIL%%", r.blocks(parse_blocks(tail)))
            .replace("%%MERMAID%%", html.escape("\n".join(mm)))
            .replace("%%INDEX%%", json.dumps(index))
            .replace("%%NNODES%%", str(len(nodes)))
            .replace("%%NLEAVES%%", str(len(tot)))
            .replace("%%S_SHIPS%%", str(S["ships"])).replace("%%S_PARTLY%%", str(S["partly"])).replace("%%S_NOT%%", str(S["not"]))
            .replace("%%T_WELL%%", str(T["well"])).replace("%%T_THIN%%", str(T["thin"])).replace("%%T_UN%%", str(T["un"]))
            .replace("%%UNIT%%", g["unit"]))
    OUT.mkdir(exist_ok=True)
    (OUT / g["file"]).write_text(page)
    missing = sorted({norm(edge_name(m)) for l in graph_lines for m in EDGE_RE.finditer(l) if norm(edge_name(m)) not in names})
    print(f"{g['file']}: {len(nodes)} nodes, {len(tot)} leaves, {len(edges)} edges; support {S}; trodden {T}"
          + (f"; go-to targets with no node: {missing}" if missing else ""))


def main():
    lines = (ROOT / "skills/aztec-v6/references/full-skill.md").read_text().split("\n")
    template = (pathlib.Path(__file__).resolve().parent / "template.html").read_text()
    for g in GRAPHS:
        build(g, lines, template)


if __name__ == "__main__":
    main()

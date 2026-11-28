"""Map a Lean project for human readers: what the main theorem rests on, and where to start reading.

    python3 lean_map.py PROJECT [--main riemannHypothesis] [--json atlas.json] [--markdown guide.md]

Works from the source text alone, so it needs no build and runs on a laptop even
for very large proofs. It finds every declaration, approximates which declarations
each one uses (by the names it mentions), and from the target theorems in
comparator.json (or --main) computes:

  spine        the dominators of the main theorem: declarations that every chain
               of reasoning to it passes through, in order. Read these first.
  load-bearing declarations used, directly or indirectly, by the most other
               declarations the main theorem needs
  modules      folders and files, with their own prose (module docstrings) and
               how much of the main theorem's support they contain
  reading order a path from the foundations to the main theorem through the spine

The dependency graph is approximate: it resolves names textually, so notation,
instances and tactic-found lemmas are missed. Treat it as a reading guide, not a
certificate; the trust audit is what checks the proof. Standard library only.
"""
import argparse
from collections import defaultdict, deque
import json
from pathlib import Path
import re
import sys

DECL = re.compile(
    r"^(?P<attrs>(?:@\[[^\]]*\]\s*)*)(?P<mods>(?:(?:private|protected|noncomputable|nonrec|partial|unsafe|scoped)\s+)*)"
    r"(?P<kind>theorem|lemma|def|abbrev|instance|structure|class|inductive)\b\s*(?P<name>[^\s:({\[⦃]+)?")
NAMESPACE = re.compile(r"^\s*namespace\s+(\S+)")
END = re.compile(r"^\s*end\s+(\S+)")
OPEN = re.compile(r"^\s*open\s+(?:scoped\s+)?([^(\n]+?)(?:\s+in)?\s*$")
IDENT = re.compile(r"[A-Za-z_Ͱ-Ͽᴀ-ᶿ][A-Za-z0-9_'!?.Ͱ-Ͽ₀-ₜᴀ-ᶿ]*")


def blank_comments(text):
    """Replace comments with spaces (keeping newlines); return (code, doc_by_line)."""
    out, docs, i, n, depth, doc_start, doc_buf = [], {}, 0, len(text), 0, None, []
    line = 1
    while i < n:
        c, nxt = text[i], text[i + 1] if i + 1 < n else ""
        if depth:
            if c == "/" and nxt == "-":
                depth += 1
                piece = "  "
                i += 2
            elif c == "-" and nxt == "/":
                depth -= 1
                piece = "  "
                i += 2
                if depth == 0 and doc_start is not None:
                    docs[line] = "".join(doc_buf).strip()
                    doc_start, doc_buf = None, []
            else:
                piece = c if c == "\n" else " "
                if doc_start is not None:
                    doc_buf.append(c)
                i += 1
        elif c == "/" and nxt == "-":
            depth = 1
            third = text[i + 2] if i + 2 < n else ""
            if third in "-!":
                doc_start, doc_buf = third, []
                i += 3
                piece = "   "
            else:
                i += 2
                piece = "  "
        elif c == "-" and nxt == "-":
            end = text.find("\n", i)
            end = n if end < 0 else end
            piece = " " * (end - i)
            i = end
        else:
            piece = c
            i += 1
        line += piece.count("\n")
        out.append(piece)
    return "".join(out), docs


def module_name(project, path):
    rel = path.relative_to(project).with_suffix("")
    parts = rel.parts[1:] if rel.parts and rel.parts[0] in {"src", "lib"} else rel.parts
    return ".".join(parts)


def parse(project):
    project = Path(project)
    files = sorted(p for p in project.rglob("*.lean")
                   if ".lake" not in p.parts and "lake-packages" not in p.parts and p.name != "lakefile.lean")
    decls, modules = {}, {}
    for path in files:
        raw = path.read_text(encoding="utf-8", errors="replace")
        code, docs = blank_comments(raw)
        module = module_name(project, path)
        lines = code.splitlines()
        module_doc = next((d for ln, d in sorted(docs.items()) if raw.find("/-!") >= 0 and ln <= 80), "")
        first_doc = re.search(r"/-!(.*?)-/", raw, re.S)
        modules[module] = {"file": path.relative_to(project).as_posix(), "lines": raw.count("\n") + 1,
                           "doc": " ".join(first_doc.group(1).split()) if first_doc else "",
                           "imports": re.findall(r"^\s*import\s+(\S+)", raw, re.M), "decls": []}
        namespaces, opened = [], set()
        starts = []
        for number, text in enumerate(lines, 1):
            m = NAMESPACE.match(text)
            if m:
                namespaces.extend(m.group(1).split("."))
                continue
            m = END.match(text)
            if m and namespaces:
                for _ in m.group(1).split("."):
                    if namespaces:
                        namespaces.pop()
                continue
            m = OPEN.match(text)
            if m and not text.startswith(" "):
                opened.update(w for w in m.group(1).split() if re.match(r"^[A-Z]", w))
            m = DECL.match(text)
            if m and m.group("name"):
                name = m.group("name")
                if name.startswith("_root_."):
                    full = name[len("_root_."):]
                else:
                    full = ".".join(namespaces + [name])
                doc = docs.get(number - 1) or docs.get(number - 2) or ""
                starts.append((number, full, m.group("kind"), doc, tuple(namespaces), frozenset(opened)))
        for index, (number, full, kind, doc, ns, opens) in enumerate(starts):
            end = starts[index + 1][0] - 1 if index + 1 < len(starts) else len(lines)
            body = "\n".join(lines[number - 1:end])
            decls[full] = {"name": full, "kind": kind, "module": module, "line": number, "path": str(path),
                           "length": end - number + 1, "doc": " ".join(doc.split())[:400],
                           "body": body, "namespaces": ns, "opened": opens}
            modules[module]["decls"].append(full)
    return decls, modules


def import_closure(modules):
    """Each module's transitive imports within the project, itself included."""
    closure = {}

    def visit(name, trail=()):
        if name in closure:
            return closure[name]
        seen = {name}
        for imp in modules.get(name, {}).get("imports", []):
            if imp in modules and imp not in trail:
                seen |= visit(imp, trail + (name,))
        closure[name] = seen
        return seen

    for name in modules:
        visit(name)
    return closure


def resolve_edges(decls, modules):
    closure = import_closure(modules)
    by_short = defaultdict(list)
    for full in decls:
        by_short[full.rsplit(".", 1)[-1]].append(full)
    edges = {}
    for full, d in decls.items():
        visible = closure.get(d["module"], {d["module"]})
        used = set()
        header_name = full.rsplit(".", 1)[-1]
        for token in set(IDENT.findall(d["body"])):
            token = token.rstrip(".")
            # Very short unqualified names are almost always local variables (h, n, hx, d0).
            if token == header_name or not token or ("." not in token and len(token) <= 2):
                continue
            candidates = []
            if token in decls:
                candidates = [token]
            else:
                ns = list(d["namespaces"])
                while ns and not candidates:
                    guess = ".".join(ns + [token])
                    if guess in decls:
                        candidates = [guess]
                    ns.pop()
                if not candidates:
                    for opened in d["opened"]:
                        guess = f"{opened}.{token}"
                        if guess in decls:
                            candidates = [guess]
                            break
                if not candidates and "." not in token:
                    seen_here = [c for c in by_short.get(token, []) if decls[c]["module"] in visible]
                    if len(seen_here) == 1:
                        candidates = seen_here
            # A declaration can only use what its file can see: drop matches outside its imports.
            used.update(c for c in candidates if c != full and decls[c]["module"] in visible)
        edges[full] = sorted(used)
    return edges


def reachable(edges, roots):
    seen, queue = set(roots), deque(roots)
    while queue:
        for nxt in edges.get(queue.popleft(), []):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def dominators(edges, root, nodes):
    """Cooper-Harvey-Kennedy iterative dominators on the subgraph reachable from root."""
    order, seen, stack = [], {root}, [(root, iter(edges.get(root, [])))]
    while stack:
        node, children = stack[-1]
        child = next((c for c in children if c in nodes and c not in seen), None)
        if child is None:
            order.append(node)
            stack.pop()
        else:
            seen.add(child)
            stack.append((child, iter(edges.get(child, []))))
    rpo = list(reversed(order))
    index = {n: i for i, n in enumerate(rpo)}
    preds = defaultdict(list)
    for n in rpo:
        for c in edges.get(n, []):
            if c in index:
                preds[c].append(n)
    idom = {root: root}

    def intersect(a, b):
        while a != b:
            while index[a] > index[b]:
                a = idom[a]
            while index[b] > index[a]:
                b = idom[b]
        return a

    changed = True
    while changed:
        changed = False
        for n in rpo[1:]:
            processed = [p for p in preds[n] if p in idom]
            if not processed:
                continue
            new = processed[0]
            for p in processed[1:]:
                new = intersect(p, new)
            if idom.get(n) != new:
                idom[n] = new
                changed = True
    return idom


def build_atlas(project, main=None, top=40):
    project = Path(project)
    decls, modules = parse(project)
    edges = resolve_edges(decls, modules)
    config = project / "comparator.json"
    targets = json.loads(config.read_text())["theorem_names"] if config.is_file() else []
    targets = [t for t in targets if t in decls] or ([main] if main in decls else [])
    main = main if main in decls else (targets[0] if targets else None)
    if not main:
        raise ValueError("no main theorem found; pass --main with a declaration name")
    support = reachable(edges, [main])
    idom = dominators(edges, main, support)
    dominated = defaultdict(int)
    for node in support:
        cur = node
        while cur != main and cur in idom:
            cur = idom[cur]
            dominated[cur] += 1
    # The spine: dominators ordered by how much of the proof sits below them.
    spine = sorted((n for n in dominated if n != main and dominated[n] >= 3), key=lambda n: -dominated[n])
    used_by = defaultdict(int)
    for node in support:
        for dep in edges.get(node, []):
            if dep in support:
                used_by[dep] += 1
    downstream = {}
    for node in sorted(support, key=lambda n: -used_by[n])[:400]:
        downstream[node] = len(reachable(edges, [node])) - 1
    spine_set = set(spine)
    load_bearing = sorted((n for n in support if decls[n]["kind"] in {"theorem", "lemma"}
                           and n != main and n not in spine_set),
                          key=lambda n: (-used_by[n], -downstream.get(n, 0)))[:top]
    # Areas: the first two folder levels (for example New/Selmer, Lib/GaloisRep), aggregated.
    def area(module):
        parts = module.split(".")
        return ".".join(parts[:2]) if len(parts) > 2 else parts[0]
    areas = defaultdict(lambda: {"modules": 0, "lines": 0, "declarations": 0, "support": 0, "known": 0})
    for name, m in modules.items():
        a = areas[area(name)]
        a["modules"] += 1
        a["lines"] += m["lines"]
        a["declarations"] += len(m["decls"])
    for node in support:
        areas[area(decls[node]["module"])]["support"] += 1
        if "Known result" in decls[node]["doc"]:
            areas[area(decls[node]["module"])]["known"] += 1
    area_edges = defaultdict(int)
    for node in support:
        for dep in edges.get(node, []):
            if dep in support:
                a, b = area(decls[node]["module"]), area(decls[dep]["module"])
                if a != b:
                    area_edges[(a, b)] += 1
    module_support = defaultdict(int)
    for node in support:
        module_support[decls[node]["module"]] += 1
    reading = [n for n in reversed(spine)] + [main]

    def card(n):
        d = decls[n]
        return {"name": n, "kind": d["kind"], "module": d["module"], "file": modules[d["module"]]["file"],
                "line": d["line"], "length": d["length"], "doc": d["doc"], "area": area(d["module"]),
                "known_result": "Known result" in d["doc"],
                "dominates": dominated.get(n, 0), "used_by": used_by.get(n, 0),
                "uses": [u for u in edges[n] if u in support][:30]}

    used_by_names = defaultdict(list)
    for node in support:
        for dep in edges.get(node, []):
            if dep in support:
                used_by_names[dep].append(node)
    index = [{"n": n, "k": decls[n]["kind"], "a": area(decls[n]["module"]), "f": modules[decls[n]["module"]]["file"],
              "l": decls[n]["line"], "len": decls[n]["length"], "d": decls[n]["doc"][:280],
              "dom": dominated.get(n, 0), "ub": used_by.get(n, 0),
              "u": [x for x in edges[n] if x in support][:12], "by": used_by_names.get(n, [])[:12],
              "kr": "Known result" in decls[n]["doc"]}
             for n in sorted(support)]
    total_lines = sum(m["lines"] for m in modules.values())
    return {
        "project": project.name, "main": main, "targets": targets,
        "stats": {"files": len(modules), "lines": total_lines, "declarations": len(decls),
                  "support": len(support), "edges": sum(len(v) for v in edges.values()),
                  "support_lines": sum(decls[n]["length"] for n in support)},
        "spine": [card(n) for n in spine[:top]],
        "load_bearing": [card(n) for n in load_bearing],
        "reading_order": [card(n) for n in reading[-top:]],
        "main_card": card(main),
        "targets_cards": [card(t) for t in targets],
        "modules": [{"name": name, **{k: v for k, v in m.items() if k != "decls"}, "declarations": len(m["decls"]),
                     "support": module_support.get(name, 0)}
                    for name, m in sorted(modules.items())],
        "module_edges": sorted({(m, imp) for m, info in modules.items() for imp in info["imports"] if imp in modules}),
        "areas": [{"name": k, **v} for k, v in sorted(areas.items())],
        "area_edges": [{"from": a, "to": b, "uses": n} for (a, b), n in sorted(area_edges.items(), key=lambda kv: -kv[1])],
        "known_results": sum(1 for n in support if "Known result" in decls[n]["doc"]),
        "note": "Approximate dependency graph from source text; a reading guide, not a certificate.",
        "index": index,
    }


STEP = re.compile(r"^\s*(?:·\s*)?(have|obtain|suffices|calc|set|let|show|induction|cases|rcases|by_contra|by_cases|"
                  r"refine|constructor|use|filter_upwards|intro|rintro|apply|exact)\b(.*)$")


def explain(project, name, width=110):
    """A readable outline of one declaration's proof: claims, steps, the authors' comments, results used."""
    decls, modules = parse(project)
    if name not in decls:
        matches = [d for d in decls if d.endswith("." + name) or d == name]
        if len(matches) != 1:
            raise ValueError(f"no unique declaration named {name!r}" + (f"; candidates: {matches[:5]}" if matches else ""))
        name = matches[0]
    edges = resolve_edges(decls, modules)
    d = decls[name]
    raw = Path(d["path"]).read_text(encoding="utf-8", errors="replace").splitlines()
    block = raw[d["line"] - 1:d["line"] - 1 + d["length"]]
    statement, rest = [], []
    for i, line in enumerate(block):
        statement.append(line.strip())
        if ":=" in line:
            rest = block[i + 1:]
            head, _, tail = line.partition(":=")
            statement[-1] = head.strip()
            if tail.strip():
                rest = [" " + tail] + rest
            break
    out = [f"## `{name}` ({d['kind']}, {modules[d['module']]['file']}:{d['line']})", ""]
    if d["doc"]:
        out += [f"> {d['doc']}", ""]
    out += ["**Statement**", "", "```lean", " ".join(statement), "```", "", "**Proof outline**", ""]
    base = None
    for line in rest:
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        base = indent if base is None else min(base, indent)
        text = line.strip()
        depth = "  " * min(2, max(0, (indent - base) // 2))
        if text.startswith("--"):
            out.append(f"{depth}- *note:* {text.lstrip('- ').strip()}")
            continue
        m = STEP.match(text)
        if m and m.group(1) in {"have", "obtain", "suffices", "calc", "set", "let", "show", "induction", "cases",
                                "rcases", "by_contra", "by_cases", "filter_upwards"}:
            claim = (m.group(1) + m.group(2)).split(":=")[0].rstrip(" :=by").strip()
            out.append(f"{depth}- {claim[:width]}{'…' if len(claim) > width else ''}")
    used = [u for u in edges[name]]
    out += ["", "**Results it uses**: " + (", ".join(f"`{u}`" for u in used[:25]) or "none found")]
    users = [n for n, deps in edges.items() if name in deps]
    out += ["", "**Used by**: " + (", ".join(f"`{u}`" for u in users[:15]) or "nothing in this project")]
    return "\n".join(out)


def markdown(atlas, limit=20):
    s = atlas["stats"]
    lines = [f"# Reading guide: {atlas['project']}", "",
             f"{s['files']} files, {s['lines']:,} lines, {s['declarations']:,} declarations. "
             f"The main theorem `{atlas['main']}` rests (approximately) on {s['support']:,} of them "
             f"({s['support_lines']:,} lines).", "",
             "## The spine: what every route to the main theorem passes through", ""]
    for i, c in enumerate(atlas["spine"][:limit], 1):
        lines.append(f"{i}. `{c['name']}` ({c['kind']}, {c['file']}:{c['line']}): everything below it is "
                     f"{c['dominates']:,} declarations." + (f" {c['doc']}" if c["doc"] else ""))
    lines += ["", "## Load-bearing lemmas", ""]
    for c in atlas["load_bearing"][:limit]:
        lines.append(f"- `{c['name']}` ({c['file']}:{c['line']}), used by {c['used_by']} declarations"
                     + (f": {c['doc']}" if c["doc"] else ""))
    lines += ["", "## Suggested reading order (foundations first)", ""]
    lines += [f"{i}. `{c['name']}` ({c['file']}:{c['line']})" for i, c in enumerate(atlas["reading_order"], 1)]
    lines += ["", f"_{atlas['note']}_"]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", type=Path)
    parser.add_argument("--main", help="the main theorem (default: first target in comparator.json)")
    parser.add_argument("--json", type=Path, help="write the full atlas as JSON")
    parser.add_argument("--markdown", type=Path, help="write a reading guide")
    parser.add_argument("--top", type=int, default=40)
    parser.add_argument("--explain", metavar="NAME", help="print a readable outline of one declaration's proof")
    args = parser.parse_args()
    if args.explain:
        try:
            print(explain(args.project, args.explain))
        except ValueError as exc:
            parser.error(str(exc))
        return 0
    try:
        atlas = build_atlas(args.project, args.main, args.top)
    except ValueError as exc:
        parser.error(str(exc))
    if args.json:
        args.json.write_text(json.dumps(atlas, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    guide = markdown(atlas)
    if args.markdown:
        args.markdown.write_text(guide + "\n", encoding="utf-8")
    print(guide)
    return 0


if __name__ == "__main__":
    sys.exit(main())

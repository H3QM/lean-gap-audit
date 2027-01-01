"""Static Lean 4 repository scanner: hygiene, declarations, and import taint graph."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import pathlib
import re
from typing import Dict, List, Optional, Sequence, Set, Tuple

from lean_gap_audit.lexer import mask_lean_source

SKIP_DIRS = frozenset(
    {
        ".git",
        ".lake",
        "build",
        ".snapshot_cache",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
    }
)

EXTERNAL_IMPORT_PREFIXES = frozenset(
    {
        "Init",
        "Std",
        "Lean",
        "Lake",
        "Mathlib",
        "Aesop",
        "Batteries",
        "Qq",
        "ProofWidgets",
        "ImportGraph",
        "LeanSearchClient",
        "Plausible",
        "Cli",
        "Auto",
    }
)

TAINT_CATEGORIES = frozenset({"incomplete_proof", "custom_axiom", "trust_boundary"})

HYGIENE_SPECS: Tuple[Tuple[str, str, re.Pattern[str]], ...] = (
    ("sorry", "incomplete_proof", re.compile(r"\bsorry\b")),
    ("sorryAx", "incomplete_proof", re.compile(r"\bsorryAx\b")),
    ("admit", "incomplete_proof", re.compile(r"\badmit\b")),
    (
        "axiom",
        "custom_axiom",
        re.compile(
            r"(?m)(?:^|;)\s*(?:(?:@\[[^\]]*\]|private|protected|noncomputable|unsafe|local)\s+)*axiom\b"
        ),
    ),
    ("native_decide", "trust_boundary", re.compile(r"\bnative_decide\b")),
    ("unsafe", "trust_boundary", re.compile(r"\bunsafe\b")),
    ("implemented_by", "trust_boundary", re.compile(r"\bimplemented_by\b")),
    ("extern", "trust_boundary", re.compile(r"\bextern\b")),
    ("csimp", "trust_boundary", re.compile(r"\bcsimp\b")),
    ("partial def", "trust_boundary", re.compile(r"\bpartial\s+def\b")),
    ("opaque", "trust_boundary", re.compile(r"\bopaque\b")),
    ("Lean.ofReduceBool", "trust_boundary", re.compile(r"\bLean\.ofReduceBool\b")),
    ("Lean.trustCompiler", "trust_boundary", re.compile(r"\bLean\.trustCompiler\b")),
    ("Float", "numeric_approximation", re.compile(r"\bFloat\b")),
)

ALL_HYGIENE_TOKENS: Tuple[str, ...] = tuple(spec[0] for spec in HYGIENE_SPECS)

_IMPORT_RE = re.compile(r"(?m)^\s*import\s+([A-Za-z_][A-Za-z0-9_.-]*)")
_NAMESPACE_RE = re.compile(r"(?m)^\s*namespace\s+([A-Za-z_][A-Za-z0-9_.]*)")
_END_RE = re.compile(r"(?m)^\s*end(?:\s+([A-Za-z_][A-Za-z0-9_.]*))?\s*$")

_DECL_RE = re.compile(
    r"(?m)^\s*(?:(?:@\[[^\]]*\]|private|protected|noncomputable|unsafe|partial|local|scoped)\s+)*"
    r"(theorem|lemma|def|example|axiom|abbrev|structure|inductive|class|instance)\b"
    r"(?:\s+([A-Za-z_][A-Za-z0-9_.'\u00ab\u00bb]*))?"
)

_ANY_CODE_DECL_RE = re.compile(
    r"(?m)^\s*(?:(?:@\[[^\]]*\]|private|protected|noncomputable|unsafe|partial|local|scoped)\s+)*"
    r"(?:theorem|lemma|def|example|axiom|opaque|abbrev|structure|inductive|class|instance|"
    r"macro|syntax|elab|notation|infix|infixl|infixr|prefix|postfix)\b"
)

_LAKE_REQUIRE_LEAN_RE = re.compile(r"(?m)^\s*require\s+([A-Za-z_][A-Za-z0-9_-]*)")
_LAKE_REQUIRE_TOML_RE = re.compile(r'(?m)^\s*name\s*=\s*"([A-Za-z_][A-Za-z0-9_-]*)"')


@dataclass(frozen=True)
class HygieneFinding:
    file: str
    line: int
    token: str
    category: str
    excerpt: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "file": self.file,
            "line": self.line,
            "token": self.token,
            "category": self.category,
            "excerpt": self.excerpt,
        }


@dataclass(frozen=True)
class DeclInfo:
    kind: str
    name: str
    qualified_name: str
    file: str
    line: int
    signature: str


@dataclass(frozen=True)
class DanglingImport:
    file: str
    line: int
    missing_module: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "file": self.file,
            "line": self.line,
            "missing_module": self.missing_module,
        }


@dataclass
class FileScan:
    rel_path: str
    module_name: str
    is_root_or_config: bool
    declarations: List[DeclInfo] = field(default_factory=list)
    imports: List[Tuple[int, str]] = field(default_factory=list)
    findings: List[HygieneFinding] = field(default_factory=list)


@dataclass
class RepoScanResult:
    repo_root: str
    files: List[FileScan]
    proof_lean_files: List[str]
    root_or_config_lean_files: List[str]
    theorem_count: int
    static_counts: Dict[str, int]
    findings: List[HygieneFinding]
    declarations: List[DeclInfo]
    import_graph: Dict[str, List[str]]
    direct_tainted_modules: List[str]
    transitive_tainted_modules: List[str]
    dangling_imports: List[DanglingImport]
    module_to_file: Dict[str, str]
    file_to_module: Dict[str, str]


def _ascii_excerpt(raw_line: str, limit: int = 120) -> str:
    cleaned = raw_line.strip().encode("ascii", "replace").decode("ascii")
    if len(cleaned) > limit:
        return cleaned[: limit - 3] + "..."
    return cleaned


def _line_number_at(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _extract_signature(masked: str, start: int, max_chars: int = 600) -> str:
    snippet = masked[start : start + max_chars]
    # Cut at proof/body delimiter := or `where` on its own line
    body_match = re.search(r":=|\bwhere\b", snippet)
    if body_match:
        snippet = snippet[: body_match.start()]
    return " ".join(snippet.split())


def _extract_declarations(rel_path: str, masked: str) -> List[DeclInfo]:
    # Track namespace stack by scanning lines in order for namespace/end and decls
    events: List[Tuple[int, str, str, Optional[str]]] = []
    for m in _NAMESPACE_RE.finditer(masked):
        events.append((m.start(), "ns", m.group(1), None))
    for m in _END_RE.finditer(masked):
        events.append((m.start(), "end", m.group(1) or "", None))
    for m in _DECL_RE.finditer(masked):
        kind = m.group(1)
        name = m.group(2) or ""
        if kind == "example" and not name:
            name = f"<example@{_line_number_at(masked, m.start())}>"
        elif not name:
            name = f"<{kind}@{_line_number_at(masked, m.start())}>"
        events.append((m.start(), "decl", kind, name))

    events.sort(key=lambda item: item[0])
    ns_stack: List[str] = []
    decls: List[DeclInfo] = []

    for offset, ev_type, arg1, arg2 in events:
        if ev_type == "ns":
            ns_stack.append(arg1)
        elif ev_type == "end":
            if ns_stack:
                if not arg1 or ns_stack[-1] == arg1:
                    ns_stack.pop()
                elif arg1 in ns_stack:
                    while ns_stack and ns_stack[-1] != arg1:
                        ns_stack.pop()
                    if ns_stack:
                        ns_stack.pop()
        else:
            kind = arg1
            name = arg2 or ""
            line = _line_number_at(masked, offset)
            if ns_stack and not name.startswith("<"):
                qualified = ".".join(ns_stack + [name])
            else:
                qualified = name
            sig = _extract_signature(masked, offset)
            decls.append(
                DeclInfo(
                    kind=kind,
                    name=name,
                    qualified_name=qualified,
                    file=rel_path,
                    line=line,
                    signature=sig,
                )
            )
    return decls


def _scan_hygiene(rel_path: str, raw: str, masked: str) -> List[HygieneFinding]:
    raw_lines = raw.splitlines()
    findings: List[HygieneFinding] = []
    for token, category, pattern in HYGIENE_SPECS:
        for match in pattern.finditer(masked):
            # For declaration-start patterns (e.g. axiom), anchor line on the token itself
            tok_pos = match.end() - len(token)
            line_no = _line_number_at(masked, max(match.start(), tok_pos))
            raw_line = raw_lines[line_no - 1] if 1 <= line_no <= len(raw_lines) else ""
            findings.append(
                HygieneFinding(
                    file=rel_path,
                    line=line_no,
                    token=token,
                    category=category,
                    excerpt=_ascii_excerpt(raw_line),
                )
            )
    findings.sort(key=lambda f: (f.line, f.token))
    return findings


def _discover_lake_external_prefixes(repo_root: pathlib.Path) -> Set[str]:
    extras: Set[str] = set()
    lake_lean = repo_root / "lakefile.lean"
    if lake_lean.is_file():
        masked = mask_lean_source(lake_lean.read_text(encoding="utf-8", errors="replace"))
        for m in _LAKE_REQUIRE_LEAN_RE.finditer(masked):
            extras.add(m.group(1).lower())
    lake_toml = repo_root / "lakefile.toml"
    if lake_toml.is_file():
        txt = lake_toml.read_text(encoding="utf-8", errors="replace")
        in_require = False
        for line in txt.splitlines():
            stripped = line.strip()
            if stripped.startswith("[[require]]") or stripped.startswith("[require"):
                in_require = True
                continue
            if stripped.startswith("["):
                in_require = False
                continue
            if in_require:
                m = _LAKE_REQUIRE_TOML_RE.match(line)
                if m:
                    extras.add(m.group(1).lower())
    return extras


def _rel_path_to_module_aliases(rel_path: str) -> List[str]:
    stem = rel_path[:-5] if rel_path.endswith(".lean") else rel_path
    parts = stem.split("/")
    full_mod = ".".join(parts)
    aliases = [full_mod]
    # Support common source roots such as lean/Pkg/Mod.lean or src/Pkg/Mod.lean
    if len(parts) >= 2 and parts[0] in ("lean", "src", "Lean", "Src"):
        aliases.append(".".join(parts[1:]))
    return aliases


def _collect_lean_files(repo_root: pathlib.Path) -> List[pathlib.Path]:
    result: List[pathlib.Path] = []
    for path in repo_root.rglob("*.lean"):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(repo_root).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        result.append(path)
    result.sort(key=lambda p: p.relative_to(repo_root).as_posix())
    return result


def scan_repository(repo_root: pathlib.Path) -> RepoScanResult:
    """Scan all Lean 4 files in `repo_root` read-only and compute hygiene + import graph."""
    root = repo_root.resolve()
    lean_paths = _collect_lean_files(root)
    external_lower = {p.lower() for p in EXTERNAL_IMPORT_PREFIXES}
    external_lower.update(_discover_lake_external_prefixes(root))

    file_scans: List[FileScan] = []
    alias_to_canonical: Dict[str, str] = {}
    module_to_file: Dict[str, str] = {}
    file_to_module: Dict[str, str] = {}

    for path in lean_paths:
        rel_path = path.relative_to(root).as_posix()
        raw = path.read_text(encoding="utf-8", errors="replace")
        masked = mask_lean_source(raw)
        aliases = _rel_path_to_module_aliases(rel_path)
        canonical_mod = aliases[-1]

        for alias in aliases:
            alias_to_canonical[alias] = canonical_mod
        module_to_file[canonical_mod] = rel_path
        file_to_module[rel_path] = canonical_mod

        is_lakefile = path.name == "lakefile.lean"
        has_decl = bool(_ANY_CODE_DECL_RE.search(masked))
        is_root_or_config = is_lakefile or (not has_decl)

        decls = [] if is_lakefile else _extract_declarations(rel_path, masked)
        findings = [] if is_lakefile else _scan_hygiene(rel_path, raw, masked)
        imports: List[Tuple[int, str]] = []
        for m in _IMPORT_RE.finditer(masked):
            imports.append((_line_number_at(masked, m.start()), m.group(1)))

        file_scans.append(
            FileScan(
                rel_path=rel_path,
                module_name=canonical_mod,
                is_root_or_config=is_root_or_config,
                declarations=decls,
                imports=imports,
                findings=findings,
            )
        )

    # Build import graph and detect dangling local imports
    import_graph: Dict[str, List[str]] = {}
    importers_of: Dict[str, Set[str]] = {}
    dangling_imports: List[DanglingImport] = []

    for fs in file_scans:
        resolved_targets: List[str] = []
        seen_targets: Set[str] = set()
        for line_no, imp_name in fs.imports:
            if imp_name in alias_to_canonical:
                target = alias_to_canonical[imp_name]
                if target not in seen_targets:
                    seen_targets.add(target)
                    resolved_targets.append(target)
                importers_of.setdefault(target, set()).add(fs.module_name)
                continue

            top_prefix = imp_name.split(".", 1)[0].lower()
            if top_prefix in external_lower:
                continue

            if pathlib.PurePosixPath(fs.rel_path).name != "lakefile.lean":
                dangling_imports.append(
                    DanglingImport(
                        file=fs.rel_path,
                        line=line_no,
                        missing_module=imp_name,
                    )
                )
        import_graph[fs.module_name] = sorted(resolved_targets)

    # Compute direct and transitive tainted modules
    direct_tainted_set: Set[str] = set()
    all_findings: List[HygieneFinding] = []
    all_decls: List[DeclInfo] = []
    static_counts: Dict[str, int] = {tok: 0 for tok in ALL_HYGIENE_TOKENS}

    proof_files: List[str] = []
    root_or_config_files: List[str] = []
    theorem_count = 0

    for fs in file_scans:
        if fs.is_root_or_config:
            root_or_config_files.append(fs.rel_path)
        else:
            proof_files.append(fs.rel_path)
            theorem_count += sum(1 for d in fs.declarations if d.kind in ("theorem", "lemma"))

        all_decls.extend(fs.declarations)
        for finding in fs.findings:
            all_findings.append(finding)
            static_counts[finding.token] += 1
            if finding.category in TAINT_CATEGORIES:
                direct_tainted_set.add(fs.module_name)

    transitive_tainted_set: Set[str] = set()
    queue: deque[str] = deque(sorted(direct_tainted_set))
    visited_sources: Set[str] = set(direct_tainted_set)

    while queue:
        src = queue.popleft()
        for importer in sorted(importers_of.get(src, set())):
            if importer not in transitive_tainted_set:
                transitive_tainted_set.add(importer)
            if importer not in visited_sources:
                visited_sources.add(importer)
                queue.append(importer)

    all_findings.sort(key=lambda f: (f.file, f.line, f.token))
    dangling_imports.sort(key=lambda d: (d.file, d.line, d.missing_module))

    return RepoScanResult(
        repo_root=str(root),
        files=file_scans,
        proof_lean_files=sorted(proof_files),
        root_or_config_lean_files=sorted(root_or_config_files),
        theorem_count=theorem_count,
        static_counts=static_counts,
        findings=all_findings,
        declarations=all_decls,
        import_graph=import_graph,
        direct_tainted_modules=sorted(direct_tainted_set),
        transitive_tainted_modules=sorted(transitive_tainted_set),
        dangling_imports=dangling_imports,
        module_to_file=module_to_file,
        file_to_module=file_to_module,
    )


def compute_downstream_modules(
    seed_modules: Sequence[str],
    import_graph: Dict[str, List[str]],
) -> List[str]:
    """Return all modules that directly or transitively import any module in `seed_modules`."""
    importers_of: Dict[str, Set[str]] = {}
    for mod, deps in import_graph.items():
        for dep in deps:
            importers_of.setdefault(dep, set()).add(mod)

    downstream: Set[str] = set()
    queue: deque[str] = deque(sorted(set(seed_modules)))
    seen: Set[str] = set(seed_modules)
    while queue:
        cur = queue.popleft()
        for importer in sorted(importers_of.get(cur, set())):
            downstream.add(importer)
            if importer not in seen:
                seen.add(importer)
                queue.append(importer)
    return sorted(downstream)

"""One exact inline substitution per file. No execution or filesystem writes."""

import ast
import json
import warnings

from factory.contracts import Specification
from factory.patching.models import Changes, Draft, Edit, FileChange, PatchError, sha
from factory.repositories.policy import paths_ok
from factory.retrieval.source import check_text


def permitted(spec: Specification) -> None:
    if (
        not {"read_code", "propose_patch"} <= set(spec.operations)
        or not spec.resources.file_changes
    ):
        raise PatchError("operation_or_budget")
    paths_ok(spec.paths)
    if len(spec.paths) > 4 or any(not path.endswith(".py") for path in spec.paths):
        raise PatchError("python_scope")


def safe_text(data: bytes) -> str:
    if len(data) > 12288:
        raise PatchError("source_size")
    try:
        text = data.decode("utf-8")
        check_text(text)
    except ValueError:
        raise PatchError("invalid_or_sensitive_text") from None
    if any(not c.isprintable() and c not in "\n\t\r" for c in text):
        raise PatchError("control_character")
    rest = text.replace("\r\n", "")
    if "\r" in rest or ("\r\n" in text and "\n" in rest):
        raise PatchError("line_endings")
    return text


def syntax(source: str) -> ast.Module:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, OverflowError, Warning):
        raise PatchError("python_syntax") from None
    if not tree.body:
        raise PatchError("empty_module")
    # Narrow initial subset. Syntax screening is not a safety proof.
    for node in ast.walk(tree):
        if isinstance(
            node,
            (
                ast.Call,
                ast.Import,
                ast.ImportFrom,
                ast.Attribute,
                ast.ClassDef,
                ast.AsyncFunctionDef,
                ast.With,
                ast.AsyncWith,
                ast.Global,
                ast.Nonlocal,
            ),
        ):
            raise PatchError("unsupported_python")
        if isinstance(node, ast.FunctionDef) and node.decorator_list:
            raise PatchError("decorator")
    return tree


def unified(edit: Edit, original: bytes) -> tuple[bytes, str]:
    before = safe_text(original)
    if any(not s.strip() or not s.isprintable() for s in (edit.old, edit.new)):
        raise PatchError("inline_text")
    start = before.find(edit.old)
    if start < 0 or before.find(edit.old, start + 1) >= 0:
        raise PatchError("preimage_not_unique")
    if edit.old == edit.new:
        raise PatchError("no_change")
    after = before[:start] + edit.new + before[start + len(edit.old) :]
    proposed = after.encode()
    syntax(safe_text(proposed))
    lines = before.splitlines(keepends=True)
    i = before.count("\n", 0, start)
    replacement = lines[i].replace(edit.old, edit.new, 1)
    if "".join([*lines[:i], replacement, *lines[i + 1 :]]).encode() != proposed:
        raise PatchError("reconstruction")
    lo, hi = max(0, i - 3), min(len(lines), i + 4)
    span = str(lo + 1) if hi - lo == 1 else f"{lo + 1},{hi - lo}"
    parts = [f"--- a/{edit.path}\n+++ b/{edit.path}\n@@ -{span} +{span} @@\n"]

    def emit(prefix: str, line: str) -> None:
        parts.append(prefix + line)
        if not line.endswith("\n"):
            parts.append("\n\\ No newline at end of file\n")

    for j in range(lo, hi):
        if j == i:
            emit("-", lines[i])
            emit("+", replacement)
        else:
            emit(" ", lines[j])
    return proposed, "".join(parts)


def distinct(items: list[tuple[str, object]]) -> dict[str, object]:
    obj = dict(items)
    if len(obj) != len(items):
        raise PatchError("duplicate_json_key")
    return obj


def parse(raw: str, spec: Specification) -> Draft:
    try:
        if len(raw.encode()) > min(16384, spec.resources.output_bytes):
            raise PatchError("draft_size")
        json.loads(raw, object_pairs_hook=distinct)
        return Draft.model_validate_json(raw)
    except (ValueError, RecursionError):
        raise PatchError("invalid_draft") from None


def validate(draft: Draft, spec: Specification, source: dict[str, bytes]) -> Changes:
    permitted(spec)
    if set(source) != set(spec.paths) or sum(map(len, source.values())) > 12288:
        raise PatchError("source_scope")
    if len(draft.edits) > min(4, spec.resources.file_changes):
        raise PatchError("file_budget")
    if len(set(draft.criteria)) != len(draft.criteria) or max(draft.criteria) > len(
        spec.acceptance_criteria
    ):
        raise PatchError("criterion")
    edits = tuple(sorted(draft.edits, key=lambda e: e.path))
    paths = tuple(e.path for e in edits)
    if len(set(paths)) != len(paths) or not set(paths) <= source.keys():
        raise PatchError("edit_scope")
    files = []
    chunks = []
    for edit in edits:
        original = source[edit.path]
        proposed, chunk = unified(edit, original)
        files.append(FileChange(path=edit.path, original=sha(original), proposed=sha(proposed)))
        chunks.append(chunk)
    diff = "".join(chunks)
    if len(diff.encode()) > min(32768, spec.resources.output_bytes) or 2 * len(files) > 200:
        raise PatchError("diff_budget")
    return Changes(
        draft=draft.model_copy(update={"edits": edits, "criteria": tuple(sorted(draft.criteria))}),
        files=tuple(files),
        diff=diff,
        diff_hash=sha(diff.encode()),
        added=len(files),
        removed=len(files),
    )

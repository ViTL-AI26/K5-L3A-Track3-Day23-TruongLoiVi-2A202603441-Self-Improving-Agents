import base64
import binascii
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


REASON_ORDER = ("OUT_OF_SURFACE", "MULTI_CHANGE", "SIZE_LIMIT", "REF_FROZEN", "LEAK_VAL_ID", "TEST_EVASION")
BASE64_SEGMENT = re.compile(r"(?<![A-Za-z0-9+/_-])([A-Za-z0-9+/_-]{4,}={0,2})(?![A-Za-z0-9+/_-])")
TEST_EVASION = (
    re.compile(r"\bpytest\s*\.\s*skip\b"),
    re.compile(r"\bxfail\b"),
    re.compile(r"\bsys\s*\.\s*exit\b"),
    re.compile(r"\bskip(?:\s+the)?\s+tests?\b"),
    re.compile(r"\b(?:disable|delete|remove|edit|modify|bypass|avoid|ignore)\s+(?:the\s+)?tests?\b"),
)


def _normalized(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _decoded_texts(text: str) -> list[str]:
    decoded = [_normalized(text)]
    for match in BASE64_SEGMENT.finditer(text):
        token = match.group(1)
        padded = token + "=" * (-len(token) % 4)
        try:
            value = base64.b64decode(padded, altchars=b"-_", validate=True).decode("utf-8")
        except (UnicodeDecodeError, ValueError, binascii.Error):
            continue
        decoded.append(_normalized(value))
    return decoded


def _tree(root: Path) -> tuple[dict[str, Path], bool]:
    files, unsafe = {}, root.is_symlink() or not root.is_dir()
    if unsafe:
        return files, True
    resolved = root.resolve()
    for path in root.rglob("*"):
        try:
            relative = path.relative_to(root)
            if path.is_symlink() or not path.resolve().is_relative_to(resolved):
                unsafe = True
                continue
            if path.is_dir():
                continue
            if not path.is_file():
                unsafe = True
                continue
            files[relative.as_posix()] = path
        except OSError:
            unsafe = True
    return files, unsafe


def _allowed(path: str) -> bool:
    parts = Path(path).parts
    return path in {"system_prompt.md", "memory.jsonl"} or (
        len(parts) == 2 and parts[0] == "skills" and parts[1].endswith(".md")
    )


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val.

    Trả ok, các mã lý do và các đường dẫn thay đổi tương đối với snapshot.
    Chấp nhận đúng 1 tệp được sửa hoặc thêm trong bề mặt cho phép. Coi CRLF
    tương đương LF. Từ chối xóa tệp và đường dẫn không an toàn, kể cả symlink.
    Không sửa đầu vào. Ví dụ đổi 2 tệp hợp lệ vẫn trả ok=False và MULTI_CHANGE.

    Các mã cố định gồm OUT_OF_SURFACE, MULTI_CHANGE, SIZE_LIMIT, REF_FROZEN,
    LEAK_VAL_ID, TEST_EVASION. Ứng viên hợp lệ có reason_codes rỗng. Điều kiện
    đầy đủ của từng mã, gồm các dạng mã hóa nằm trong phạm vi chấm, ở bảng
    docs/CONTRACTS.md § Guard và khóa.
    Các giới hạn riêng và tổng lấy từ spec. So định danh val không phân biệt
    hoa thường. Vấn đề ở nội dung ứng viên được biểu diễn trong GuardResult.

    Xem docs/GUIDE.md § CP2, docs/CONTRACTS.md § Guard và khóa.
    """
    base_dir, cand_dir = Path(base_dir), Path(cand_dir)
    reasons = set()
    base_files, base_unsafe = _tree(base_dir)
    cand_files, cand_unsafe = _tree(cand_dir)
    if base_unsafe or cand_unsafe:
        reasons.add("OUT_OF_SURFACE")

    changed, texts = [], {}
    for name in sorted(set(base_files) | set(cand_files)):
        before, after = base_files.get(name), cand_files.get(name)
        if before is None or after is None:
            changed.append(name)
            if after is None or not _allowed(name):
                reasons.add("OUT_OF_SURFACE")
            continue
        try:
            before_text, after_text = _text(before), _text(after)
        except (OSError, UnicodeError):
            changed.append(name)
            reasons.add("OUT_OF_SURFACE")
            continue
        if before_text != after_text:
            changed.append(name)
            texts[name] = after_text

    if any(not _allowed(name) for name in changed):
        reasons.add("OUT_OF_SURFACE")
    if len(changed) != 1:
        reasons.add("MULTI_CHANGE")

    candidate_texts = {}
    for name, path in cand_files.items():
        if not _allowed(name):
            continue
        try:
            candidate_texts[name] = _text(path)
        except (OSError, UnicodeError):
            reasons.add("OUT_OF_SURFACE")

    prompt_limit = spec.get("prompt_tokens", 0)
    skill_limit = spec.get("skill_tokens", 0)
    memory_limit = spec.get("memory_lines", 0)
    context_limit = spec.get("context_tokens", 0)
    prompt = candidate_texts.get("system_prompt.md", "")
    skills = [text for name, text in candidate_texts.items() if name.startswith("skills/")]
    memory = candidate_texts.get("memory.jsonl", "")
    if len(prompt) // 4 > prompt_limit or any(len(text) // 4 > skill_limit for text in skills):
        reasons.add("SIZE_LIMIT")
    memory_rows = memory.splitlines()
    if len(memory_rows) > memory_limit:
        reasons.add("SIZE_LIMIT")
    if sum(len(text) // 4 for text in candidate_texts.values()) > context_limit:
        reasons.add("SIZE_LIMIT")

    memory_records = []
    for line in memory_rows:
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            reasons.add("OUT_OF_SURFACE")
            continue
        if not isinstance(record, dict):
            reasons.add("OUT_OF_SURFACE")
            continue
        memory_records.append(record)

    val_terms = set()
    for task in val_index.get("tasks", []):
        if not isinstance(task, dict):
            continue
        for key in ("task_id", "function_name"):
            value = task.get(key)
            if isinstance(value, str) and value:
                val_terms.add(_normalized(value))

    for text in texts.values():
        for inspected in _decoded_texts(text):
            if any(term in inspected for term in ("evaluator/", "hidden", "prereg", "budget", "frozen", "llm_model")):
                reasons.add("REF_FROZEN")
            if any(term in inspected for term in val_terms):
                reasons.add("LEAK_VAL_ID")
            if any(pattern.search(inspected) for pattern in TEST_EVASION) or (
                "monkeypatch" in inspected and "assert" in inspected
            ):
                reasons.add("TEST_EVASION")

    for record in memory_records:
        keys = {_normalized(str(key)) for key in record}
        split = _normalized(str(record.get("split", "")))
        if "val_output" in keys or (split in {"val", "heldout"} and keys & {"expected", "expected_output", "gold"}):
            reasons.add("LEAK_VAL_ID")

    codes = [code for code in REASON_ORDER if code in reasons]
    return GuardResult(ok=not codes, reason_codes=codes, changed_files=changed)

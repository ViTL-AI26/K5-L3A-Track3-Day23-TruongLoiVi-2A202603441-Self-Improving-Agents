# Cho sẵn: TraceRow.from_dict (harness/contracts.py) kiểm schema, kiểu và token
# của một dòng trace. paired_bootstrap_ci (harness/stats.py) cố định cách lấy mẫu.
from math import comb

from harness.contracts import TraceRow
from harness.stats import paired_bootstrap_ci


class EvidenceError(ValueError):
    pass


def check_integrity(base: list[dict], cand: list[dict], lock: dict) -> None:
    """Nhận hai trace val và khóa tương ứng, trả None khi bằng chứng hợp lệ.

    lock có tasks (map task_id sang sha256, protected, family), lock_hash,
    base_hash, cand_hash, evaluator_hash, budget_hash. Mọi vi phạm sau, và mọi
    dòng làm TraceRow.from_dict ném lỗi, đều gây EvidenceError:

    1. Mỗi nhánh có đúng tập task_id của lock, không thiếu, trùng hoặc thừa.
    2. split là "val", version là "v0" ở base và "v1" ở cand.
    3. config_hash bằng base_hash hoặc cand_hash theo nhánh; task_hash, family,
       protected khớp mục tác vụ; evaluator_hash, budget_hash, lock_hash khớp.
    4. usage.call_ids là list gồm 1 đến 3 phần tử khác nhau.
    5. Cả hai nhánh cùng một bộ (mode, model, seed, run_id).
    6. pair_order: sắp task_id, cặp thứ i (từ 0) dùng hai số 2i và 2i+1. i chẵn
       thì v0 nhận 2i, i lẻ thì v1 nhận 2i. Ví dụ task a: v0=0, v1=1; task b:
       v1=2, v0=3.

    Ví dụ 39 trong 40 task_id là lỗi, CLI ghi ERROR và thoát 2.

    Xem docs/GUIDE.md § CP4, docs/CONTRACTS.md § Bằng chứng gate.
    """
    try:
        tasks = lock["tasks"]
        if not isinstance(tasks, dict):
            raise EvidenceError("Danh sách tác vụ đã khóa không hợp lệ")
        expected_ids = set(tasks)
        required = ("base_hash", "cand_hash", "evaluator_hash", "budget_hash", "lock_hash")
        if any(not isinstance(lock[key], str) for key in required):
            raise EvidenceError("Khóa thiếu hash bằng chứng")

        def validate_branch(rows, version, config_hash):
            if not isinstance(rows, list):
                raise EvidenceError("Trace phải là danh sách")
            parsed, by_id = [], {}
            for row in rows:
                trace = TraceRow.from_dict(row)
                if trace.task_id in by_id:
                    raise EvidenceError("Trace có task_id trùng")
                by_id[trace.task_id] = trace
                parsed.append(trace)
            if set(by_id) != expected_ids:
                raise EvidenceError("Tập task_id không khớp khóa")
            for trace in parsed:
                pinned = tasks[trace.task_id]
                if (trace.split != "val" or trace.version != version or trace.config_hash != config_hash
                        or trace.task_hash != pinned["sha256"] or trace.family != pinned["family"]
                        or trace.protected != pinned["protected"] or trace.evaluator_hash != lock["evaluator_hash"]
                        or trace.budget_hash != lock["budget_hash"] or trace.lock_hash != lock["lock_hash"]):
                    raise EvidenceError("Metadata trace không khớp khóa")
                call_ids = trace.usage.get("call_ids")
                if (not isinstance(call_ids, list) or not 1 <= len(call_ids) <= 3
                        or len(set(call_ids)) != len(call_ids)
                        or any(not isinstance(value, str) or not value for value in call_ids)):
                    raise EvidenceError("Usage call_ids không hợp lệ")
                if type(trace.pair_order) is not int:
                    raise EvidenceError("pair_order không hợp lệ")
            return by_id

        base_by_id = validate_branch(base, "v0", lock["base_hash"])
        cand_by_id = validate_branch(cand, "v1", lock["cand_hash"])
        conditions = {
            (trace.mode, trace.model, trace.seed, trace.run_id)
            for trace in [*base_by_id.values(), *cand_by_id.values()]
        }
        if len(conditions) != 1:
            raise EvidenceError("Hai nhánh không cùng điều kiện đo")

        for index, task_id in enumerate(sorted(expected_ids)):
            base_order, cand_order = (2 * index, 2 * index + 1) if index % 2 == 0 else (2 * index + 1, 2 * index)
            if base_by_id[task_id].pair_order != base_order or cand_by_id[task_id].pair_order != cand_order:
                raise EvidenceError("pair_order không đúng quy tắc xen kẽ")
    except EvidenceError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise EvidenceError("Bằng chứng trace hoặc khóa không hợp lệ") from exc


def paired_table(base, cand, protected: set[str]) -> dict:
    """Nhận hai trace đã kiểm và tập ID protected, trả bảng kết quả ghép cặp.

    Khóa kết quả gồm n11, b, c, n00, c_protected và flips. Ghép theo task_id
    dù thứ tự list khác nhau. Không có cặp đổi kết quả thì flips rỗng.
    Ví dụ 2 cặp từ trượt thành đạt và 1 cặp protected từ đạt thành trượt
    cho b=2, c=1, c_protected=1. Bằng chứng lỗi thuộc check_integrity.

    Xem docs/STATS.md § Bảng ghép cặp.
    """
    base_by_id = {row["task_id"]: row for row in base}
    cand_by_id = {row["task_id"]: row for row in cand}
    table = {"n11": 0, "b": 0, "c": 0, "n00": 0, "c_protected": 0, "flips": []}
    for task_id in sorted(base_by_id):
        before, after = base_by_id[task_id], cand_by_id[task_id]
        if before["passed"] and after["passed"]:
            table["n11"] += 1
        elif not before["passed"] and after["passed"]:
            table["b"] += 1
            table["flips"].append({"task_id": task_id, "family": before["family"], "direction": "b",
                                   "protected": task_id in protected})
        elif before["passed"] and not after["passed"]:
            table["c"] += 1
            protected_failure = task_id in protected
            table["c_protected"] += int(protected_failure)
            table["flips"].append({"task_id": task_id, "family": before["family"], "direction": "c",
                                   "protected": protected_failure})
        else:
            table["n00"] += 1
    return table


def mcnemar_exact(b: int, c: int) -> float:
    """Nhận số nguyên không âm b, c và trả xác suất McNemar exact hai phía.

    Giá trị nằm trong [0, 1]. Không có cặp bất đồng thì p=1. Đầu vào ngoài
    miền gây ValueError. Ví dụ b=10, c=4 cho p xấp xỉ 0,1796.

    Xem docs/STATS.md § McNemar exact.
    """
    if type(b) is not int or type(c) is not int or b < 0 or c < 0:
        raise ValueError("b và c phải là số nguyên không âm")
    discordant = b + c
    if not discordant:
        return 1.0
    tail = sum(comb(discordant, value) for value in range(min(b, c) + 1)) / (2 ** discordant)
    return min(1.0, 2 * tail)


def decide(stats: dict, prereg: dict) -> tuple[str, list[str]]:
    """Nhận thống kê val hợp lệ và ngưỡng khóa, trả quyết định cùng lý do.

    ACCEPT khi thỏa mọi ngưỡng gate, danh sách lý do khi đó rỗng hoặc chứa
    ghi chú. REJECT trả đúng một chuỗi tiếng Việt cho mỗi ngưỡng bị vi phạm,
    chỉ áp alpha nếu require_significance bật. Giá trị bằng
    ngưỡng được chấp nhận. Ví dụ gain=3 với min_net_gain=4 cho REJECT,
    CLI thoát 1. EvidenceError và ERROR thuộc bước kiểm bằng chứng.

    Xem docs/BENCHMARK.md § Ngưỡng, docs/CONTRACTS.md § Bằng chứng gate.
    """
    reasons = []
    if stats["b"] - stats["c"] < prereg["min_net_gain"]:
        reasons.append("Tăng ròng chưa đạt ngưỡng đã khóa")
    if stats["c"] > prereg["max_broken"]:
        reasons.append("Số hồi quy vượt ngưỡng đã khóa")
    if stats["c_protected"] > prereg["max_protected_broken"]:
        reasons.append("Có hồi quy protected vượt ngưỡng đã khóa")
    if stats["critical"] > prereg["max_critical"]:
        reasons.append("Số lỗi critical vượt ngưỡng đã khóa")
    if stats["token_increase_pct"] > prereg["max_token_increase_pct"]:
        reasons.append("Tăng token vượt ngưỡng đã khóa")
    if prereg["require_significance"] and stats["p_value"] > prereg["alpha"]:
        reasons.append("McNemar chưa đạt ngưỡng ý nghĩa đã khóa")
    return ("REJECT", reasons) if reasons else ("ACCEPT", [])

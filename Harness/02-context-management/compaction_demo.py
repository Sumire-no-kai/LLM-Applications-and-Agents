"""Compare three context representations with a deterministic read-only fixture."""

import json


TASK = {
    "kind": "task",
    "text": "Fix retry handling. Keep fetch_score(name) and its missing-name behavior.",
}
SUMMARY = {
    "kind": "checkpoint",
    "confirmed": "The caller relies on a missing name returning None.",
    "evidence": {"path": "tests/test_scores.py", "offset": 0},
    "next": "Allow one retry for ConnectionError only. Preserve the existing public contract.",
}


def fixture() -> list[dict]:
    """Build three completed file reads and one task with an early constraint."""
    reads = (
        ("tests/test_scores.py", "The public function returns None when the name is missing.\n"),
        ("docs/retry.md", "Retry ConnectionError once. Other failures propagate.\n"),
        ("scores.py", "The retry loop lives in fetch_score(name).\n"),
    )
    history = [TASK]
    for index, (path, evidence) in enumerate(reads, start=1):
        call_id = f"read-{index}"
        history.extend([
            {"kind": "call", "id": call_id, "path": path, "offset": 0},
            {
                "kind": "result", "id": call_id,
                "text": evidence + "".join(f"Example {n:03d}: ordinary fixture data.\n" for n in range(120)),
            },
        ])
    return history


def completed_calls(history: list[dict]) -> dict[str, dict]:
    """Check that calls and results pair exactly once at a finished tool boundary."""
    calls = {}
    pending = set()
    for item in history:
        if item["kind"] == "call":
            call_id = item["id"]
            if call_id in calls:
                raise ValueError(f"Repeated tool call: {call_id}")
            calls[call_id] = item
            pending.add(call_id)
        elif item["kind"] == "result":
            call_id = item["id"]
            if call_id not in pending:
                raise ValueError(f"Result without a pending call: {call_id}")
            pending.remove(call_id)
    if pending:
        raise ValueError(f"Tool calls still pending: {sorted(pending)}")
    return calls


def views(history: list[dict]) -> dict[str, list[dict]]:
    """Keep the task and the pair whose result arrived last."""
    calls = completed_calls(history)
    if not calls or history[0]["kind"] != "task":
        raise ValueError("Expected a task and at least one completed tool call")
    latest_call_id = next(item["id"] for item in reversed(history) if item["kind"] == "result")
    cleared = []
    for item in history:
        if item["kind"] == "result" and item["id"] != latest_call_id:
            source = calls[item["id"]]
            # Keep the tool ID and a way to reread the exact file page.
            cleared.append({
                "kind": "result", "id": item["id"], "cleared": True,
                "path": source["path"], "offset": source["offset"],
            })
        else:
            cleared.append(item)

    recent = [item for item in cleared if item.get("id") == latest_call_id]
    return {
        "full": history,
        "clear_old_results": cleared,
        "clear_and_summarize": [history[0], SUMMARY, *recent],
    }


def main() -> None:
    """Report JSON character counts and validate retained structure."""
    original = fixture()
    before = json.dumps(original, ensure_ascii=False, separators=(",", ":"))
    recent = original[-2:]
    representations = views(original)
    checkpoint = representations["clear_and_summarize"][1]
    # This fixture has one known answer. Check the page and the original text independently.
    source = {"path": original[1]["path"], "offset": original[1]["offset"]}
    if (
        checkpoint["evidence"] != source
        or not original[2]["text"].startswith("The public function returns None when the name is missing.\n")
        or checkpoint["confirmed"] != "The caller relies on a missing name returning None."
    ):
        raise ValueError("The checkpoint lost a fact or its source")
    for name, context in representations.items():
        calls = completed_calls(context)
        if context[0] != TASK or context[-2:] != recent:
            raise ValueError(f"{name} lost the task or the latest tool pair")
        serialized = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
        print(f"{name}: chars={len(serialized)}, paired_calls={len(calls)}, latest_pair_intact=true")
    if before != json.dumps(original, ensure_ascii=False, separators=(",", ":")):
        raise ValueError("The source history was modified")

    try:
        views(original[:-1])
    except ValueError as error:
        print(f"unfinished_history: {error}")
    else:
        raise ValueError("Compaction accepted a pending tool call")


if __name__ == "__main__":
    main()

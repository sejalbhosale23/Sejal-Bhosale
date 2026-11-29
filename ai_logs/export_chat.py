"""Inspect or export an existing VS Code saved-chat journal without inventing messages."""

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


def read_journal(data):
    state = None
    records = 0
    for line in data.decode("utf-8-sig").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        records += 1
        if record["kind"] == 0:
            state = record["v"]
            continue
        if state is None or record["kind"] not in (1, 2) or not record["k"]:
            raise ValueError("Unsupported saved-chat journal operation")
        parent = state
        for key in record["k"][:-1]:
            parent = parent[key]
        key = record["k"][-1]
        if record["kind"] == 1:
            parent[key] = record["v"]
        elif isinstance(parent[key], list) and isinstance(record["v"], list):
            parent[key].extend(record["v"])
        elif isinstance(parent[key], str) and isinstance(record["v"], str):
            parent[key] += record["v"]
        else:
            raise ValueError("Unsupported append operation; no export has been written")
    if not isinstance(state, dict) or not state.get("requests"):
        raise ValueError("The journal contains no saved requests")
    return state, records


def visible_export(state, source_digest, record_count):
    requests = []
    hidden_requests = 0
    internal_parts = 0
    fields = ("requestId", "timestamp", "responseId", "responseTimestamp", "message", "variableData", "contentReferences", "codeCitations")
    for request in state["requests"]:
        if request.get("hiddenFromTranscript"):
            hidden_requests += 1
            continue
        exported = {field: request[field] for field in fields if field in request}
        exported["response"] = []
        for part in request.get("response", []):
            if isinstance(part, dict) and part.get("kind") in {"thinking", "reasoning"}:
                internal_parts += 1
                continue
            exported["response"].append(part)
        requests.append(exported)
    return {
        "format": "vscode-saved-visible-chat-v1",
        "sessionId": state.get("sessionId"),
        "title": state.get("customTitle"),
        "exportInfo": {
            "capturedAtUtc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "sourceJournalSha256": source_digest,
            "sourceJournalRecords": record_count,
            "savedVisibleRequests": len(requests),
            "omittedInternalReasoningParts": internal_parts,
            "omittedHiddenRequests": hidden_requests,
            "scope": "Saved user messages, context references, ordinary assistant responses and tool records are copied without rewriting; internal reasoning, output buffers and machine bookkeeping are omitted.",
            "coverage": "This is a saved-session snapshot, not proof that an active turn has finished; refresh after the final response and retain any native chat export required by the recipient.",
            "attachments": "References are preserved as stored; external files and the restricted source data pack are not copied into this export.",
        },
        "requests": requests,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path)
    parser.add_argument("--output", type=Path, help="Write a saved user-facing transcript; omit for inspection only")
    args = parser.parse_args()
    if args.output and args.output.resolve() == args.journal.resolve():
        parser.error("The source journal must not be overwritten")
    data = args.journal.read_bytes()
    state, records = read_journal(data)
    requests = state["requests"]
    parts = [part for request in requests for part in request.get("response", [])]
    kinds = Counter(part.get("kind", "markdown") for part in parts if isinstance(part, dict))
    print("Journal records:", records)
    print("Saved requests:", len(requests))
    print("First user prompt:", requests[0].get("message", {}).get("text", ""))
    print("Last user prompt:", requests[-1].get("message", {}).get("text", ""))
    print("Response kinds:", dict(kinds))
    print("Hidden requests:", sum(bool(request.get("hiddenFromTranscript")) for request in requests))
    print("Nonempty output buffers:", sum(bool(request.get("outputBuffer")) for request in requests))
    markdown = [part["value"] for part in requests[-1].get("response", []) if isinstance(part, dict) and isinstance(part.get("value"), str) and part["value"].strip()]
    print("Last saved visible reply:", markdown[-1][-700:] if markdown else "No plain markdown reply found")
    if args.output:
        exported = visible_export(state, hashlib.sha256(data).hexdigest(), records)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(exported, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("Wrote:", args.output.resolve())
        print("Source journal SHA-256:", exported["exportInfo"]["sourceJournalSha256"])
        print("Refresh after the final response; this snapshot may not include the active turn's completion.")


if __name__ == "__main__":
    main()
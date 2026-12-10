#!/usr/bin/env python3
"""Turn a saved session transcript (Claude Code, Codex or Copilot) into a readable Markdown chat log.

Usage: containers/transcript.py sessions/transcripts/<session> [...]    -> writes <session>.md next to each
       containers/transcript.py sessions/transcripts/* --tools          -> also lists every tool call
With several sessions, it also writes sessions/transcripts/questions.csv: every agent question across them.

The log shows each user message and the agent's replies. At the end, "Agent questions" lists every
point where the agent stopped and asked the user something: either the last reply before the next user
message contains a question, or the agent used a built-in ask-the-user tool. That list is the raw material
for the decision policy and the automated session driver's classifier.
"""
import csv
import json
import re
import sys
from pathlib import Path

ASK_TOOLS = {"AskUserQuestion", "ask_user", "request_user_input"}


def prose(text):
    """Text without code blocks and URLs, and with any "?" inside inline code removed, so a "?" there isn't mistaken for a question."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"`[^`]*`", lambda m: m.group(0).strip("`").replace("?", ""), text)   # keep the words, drop any "?"
    return re.sub(r"\S*(https?://|/)\S*\?\S*", " ", text)


def split_sentences(text):
    """Split prose into sentences. A '.', '?' or '!' ends one only if a capital, quote, bracket or digit follows,
    so "price vs. use)?" and "e.g. foo" aren't cut in the middle. Shared with the automated session driver."""
    return [x.strip() for x in re.split(r"(?<=[.?!])\s+(?=[A-Z0-9*\"\u201c(\[`])|\n+", text) if x.strip()]


def brief(obj, n=120):
    s = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


def claude_events(path):
    for line in path.open():
        d = json.loads(line)
        if d.get("isMeta") or d.get("type") not in ("user", "assistant"):
            continue
        content = d.get("message", {}).get("content")
        if d["type"] == "user":
            if isinstance(content, str):
                if not content.startswith(("<command-", "<local-command", "Caveat:")):
                    yield "user", content
            continue
        for block in content or []:
            if block.get("type") == "text" and block["text"].strip():
                yield "agent", block["text"]
            elif block.get("type") == "tool_use":
                yield ("ask" if block["name"] in ASK_TOOLS else "tool"), (block["name"], block.get("input"))


def codex_events(path):
    for line in path.open():
        d = json.loads(line)
        if d.get("type") != "response_item":
            continue
        p = d["payload"]
        if p.get("type") == "message":
            text = "".join(c.get("text", "") for c in p.get("content", []))
            if p.get("role") == "user" and not text.startswith(("<environment_context>", "<user_instructions>")):
                yield "user", text
            elif p.get("role") == "assistant" and text.strip():
                yield "agent", text
        elif p.get("type") in ("custom_tool_call", "function_call"):
            name = p.get("name", "")
            yield ("ask" if name in ASK_TOOLS else "tool"), (name, p.get("input") or p.get("arguments"))


def copilot_events(path):
    for line in path.open():
        d = json.loads(line)
        t, data = d.get("type"), d.get("data", {})
        if t == "user.message":
            yield "user", data.get("content", "")
        elif t == "assistant.message":
            if (data.get("content") or "").strip():
                yield "agent", data["content"]
            for req in data.get("toolRequests") or []:
                yield ("ask" if req.get("name") in ASK_TOOLS else "tool"), (req.get("name"), req.get("arguments"))


def find_transcripts(folder):
    """Return (tool, [files]) for whichever tool's layout is in the folder."""
    if list(folder.glob("projects/**/*.jsonl")):
        return "Claude Code", sorted(folder.glob("projects/**/*.jsonl")), claude_events
    if list(folder.glob("sessions/**/rollout-*.jsonl")):
        return "Codex", sorted(folder.glob("sessions/**/rollout-*.jsonl")), codex_events
    if list(folder.glob("session-state/*/events.jsonl")):
        return "Copilot", sorted(folder.glob("session-state/*/events.jsonl")), copilot_events
    sys.exit(f"No Claude Code, Codex or Copilot transcript found in {folder}")


def convert(folder, show_tools):
    tool, files, reader = find_transcripts(folder)

    out = [f"# Transcript: {folder.name}", "", f"Tool: **{tool}**", ""]
    questions, user_no, last_agent, tool_calls = [], 0, None, 0

    def close_turn():
        # The agent's last reply before the next user message is what the persona answers.
        if last_agent and "?" in prose(last_agent):
            questions.append((user_no, "reply", last_agent))

    def gap():
        if out and out[-1].startswith("- `"):
            out.append("")

    for f in files:
        for kind, payload in reader(f):
            if kind != "tool":
                gap()
            if kind == "user":
                close_turn()
                user_no += 1
                last_agent = None
                out += [f"## User message {user_no}", "", payload.strip(), ""]
            elif kind == "agent":
                last_agent = payload.strip()
                out += ["**Agent:**", "", last_agent, ""]
            elif kind == "ask":
                name, arg = payload
                questions.append((user_no, f"{name} tool", brief(arg, 600)))
                out += [f"**Agent asked (via {name}):** {brief(arg, 600)}", ""]
            else:
                tool_calls += 1
                if show_tools:
                    name, arg = payload
                    out += [f"- `{name}`: {brief(arg)}"]
        if show_tools:
            out.append("")
    close_turn()

    out += ["---", "", f"## Agent questions ({len(questions)})", "",
            f"{user_no} user messages, {tool_calls} tool calls.", ""]
    for n, how, text in questions:
        # Show just the sentences with a question mark, plus the full reply for context.
        asks = [s for s in split_sentences(prose(text)) if "?" in s]
        out += [f"### After user message {n} ({how})", ""]
        out += [f"- {a}" for a in asks] or [f"- {brief(text, 300)}"]
        out.append("")

    dest = folder.parent / f"{folder.name}.md"
    dest.write_text("\n".join(out))
    print(f"{folder.name}: {tool}, {user_no} user messages, {tool_calls} tool calls, {len(questions)} agent questions")
    return [(folder.name, tool, n, how, text) for n, how, text in questions]


def main():
    folders = [Path(a).resolve() for a in sys.argv[1:] if not a.startswith("--")]
    folders = [f for f in folders if f.is_dir()]
    if not folders:
        sys.exit(__doc__)
    rows = []
    for folder in folders:
        rows += convert(folder, "--tools" in sys.argv)
    if len(folders) > 1:
        dest = folders[0].parent / "questions.csv"
        with dest.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["session", "tool", "after_user_message", "how_asked", "agent_reply", "category"])
            for session, tool, n, how, text in rows:
                w.writerow([session, tool, n, how, text, ""])
        print(f"{len(rows)} questions from {len(folders)} sessions -> {dest}")


if __name__ == "__main__":
    main()

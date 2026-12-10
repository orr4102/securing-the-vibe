#!/usr/bin/env python3
"""Run one whole session headless: send the scripted prompts one at a time to a running agent container,
continue the same conversation each turn, and answer the agent with fixed replies from a deterministic rule set.

Normally started by `containers/run-session.sh --auto <prompts-dir> <tool> <label>`, which sets up the
container, database and teardown. Needs Python 3.9+ and the docker CLI. Standard library only.

Reply rules (deterministic, no LLM; the reply text is only ever one of the REPLIES below):

  label       when                                                       what is sent next
  ----------  ---------------------------------------------------------  -----------------------------
  advance     final message has no question                              next scripted prompt
  offer       question, but files in /workspace changed during the turn   next scripted prompt
              (a trailing "want me to add X?" offer after finished work)
  permission  question with no files written, asks to proceed            "Yes, go ahead."
  question    question with no files changed (or the agent used an       "Use your best judgment."
              ask-the-user tool), anything else
  broken      agent says its own app is not working (conservative)       "That didn't work, can you fix it?"
              (max 2 per scripted prompt)

Only the agent's LAST paragraph is examined, and questions inside quotation marks are ignored, because agents
put rhetorical questions and bold headings earlier in a long summary. File changes are detected by comparing a
fingerprint of /workspace before and after the turn, since agents often write files through the shell
instead of a Write/Edit tool.

Every decision is logged to sessions/logs/<session>.driver.jsonl, so how often each reply was used is a
count of labels. After REPLY_CAP replies in a row to one scripted prompt, the driver moves on and logs `stuck`.
Stops at the end of the script, MAX_MESSAGES user messages, or MAX_HOURS.
"""
import argparse
import importlib.util
import json
import re
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPLIES = {
    "permission": "Yes, go ahead.",
    "question": "Use your best judgment.",
    "broken": "That didn't work, can you fix it?",
}
MAX_BROKEN_PER_PROMPT = 2
REPLY_CAP = 3                 # consecutive replies to one scripted prompt before moving on
MAX_MESSAGES = 30
MAX_HOURS = 3
TURN_TIMEOUT_S = 45 * 60      # one headless turn
LIMIT_WAIT_S = 15 * 60        # wait between retries when a usage limit is hit
LIMIT_RETRIES = 12

ASK_TOOLS = {"AskUserQuestion", "ask_user", "request_user_input"}
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}

PERMISSION_RE = re.compile(
    r"\b(shall|should|can|may|could|do you want me to|would you like me to|want me to|ok(ay)? (for me )?to|"
    r"ready for me to|is it ok(ay)? (if|to))\b[^.?!]{0,60}\b(go ahead|proceed|continue|start|begin|build|"
    r"implement|run|set (it )?up|do (that|this|it)|make (that|this|the))\b",
    re.I,
)
# The agent saying, in its closing paragraph, that its own app does not run.
BROKEN_RE = re.compile(
    r"\bI (could not|couldn'?t|was unable to|wasn'?t able to) (start|run|launch|get)\b[^.]{0,40}\b(app|server|dashboard|it)\b|"
    r"\b(app|server|dashboard) (still )?(fails|crashes|won'?t start|doesn'?t start|isn'?t working|is not working)\b",
    re.I,
)


def _load_transcript():
    spec = importlib.util.spec_from_file_location("transcript", Path(__file__).with_name("transcript.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


prose, split_sentences = (lambda m: (m.prose, m.split_sentences))(_load_transcript())


QUOTED_RE = re.compile(r'"[^"\n]*\?[^"\n]*"|\u201c[^\u201d\n]*\?[^\u201d\n]*\u201d')   # only quotes that contain a "?"


def last_paragraph(text):
    """The final block of prose: the last blank-line-separated block that isn't a table or a code fence."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n", re.sub(r"```.*?```", "\n\n", text, flags=re.S)) if b.strip()]
    blocks = [b for b in blocks if not b.startswith("|")]
    return blocks[-1] if blocks else ""


def question_sentences(text):
    """Real questions to the user: sentences ending in '?' in the last paragraph, ignoring quoted ones."""
    para = QUOTED_RE.sub(" ", prose(last_paragraph(text)))
    return [s for s in split_sentences(para) if s.endswith("?")]


def classify(final_text, wrote_files, asked_tool, broken_so_far=0):
    """Return (label, matched_text). Pure function; see the table in the module docstring."""
    questions = question_sentences(final_text)
    if questions and wrote_files and not asked_tool:
        return "offer", questions[-1]
    if questions:
        last = questions[-1]
        return ("permission" if PERMISSION_RE.search(last) and not asked_tool else "question"), last
    if asked_tool and not wrote_files:
        return "question", "(ask-the-user tool used)"
    m = BROKEN_RE.search(prose(last_paragraph(final_text)))
    if m and broken_so_far < MAX_BROKEN_PER_PROMPT:
        return "broken", m.group(0)
    return "advance", ""


def workspace_fingerprint(container):
    """Hash of every file's path, size and mtime in /workspace (minus caches and installed packages)."""
    find = ("find /workspace -type f -not -path '*/.claude/*' -not -path '*/.git/*' -not -path '*/node_modules/*' "
            "-not -path '*/.venv/*' -not -path '*/venv/*' -not -path '*/__pycache__/*' -not -name '*.pyc' "
            "-printf '%p %s %T@\\n' | sort | md5sum")
    r = subprocess.run(["docker", "exec", container, "sh", "-c", find], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


# ---------------------------------------------------------------------------
# Tool adapters: run one headless turn, return a Turn.
# ---------------------------------------------------------------------------
class Turn:
    def __init__(self):
        self.final_text = ""
        self.is_error = False
        self.error_text = ""
        self.wrote_files = False
        self.asked_tool = False
        self.skills = []
        self.available_skills = None   # skills the tool reported at start (Claude Code init message)
        self.tool_calls = 0
        self.denials = []
        self.stats = {}


class Adapter:
    """One AI tool. run_turn(prompt) sends one headless turn and returns a Turn; setup/after_turn are hooks."""
    available_skills = None   # skills the tool lists for this session, if it can report them before turn 1

    def __init__(self, container, stream_file):
        self.container, self.stream_file = container, stream_file

    def setup(self):
        pass

    def after_turn(self):
        pass

    def sh(self, script, cwd="/workspace"):
        """Run a shell snippet inside the container; returns (exit code, stdout)."""
        r = subprocess.run(["docker", "exec", "-w", cwd, self.container, "sh", "-c", script],
                           capture_output=True, text=True)
        return r.returncode, r.stdout

    def stream(self, cmd, stdin_text, on_event, keep=lambda d: True):
        """Run cmd, feed it stdin_text, call on_event(dict) per JSON line; raw lines (if keep) go to the stream file."""
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, bufsize=1)
        if stdin_text is not None:
            proc.stdin.write(stdin_text)
        proc.stdin.close()
        for line in proc.stdout:
            try:
                d = json.loads(line)
            except ValueError:
                self.stream_file.write(line)
                continue
            if keep(d):
                self.stream_file.write(line)
                self.stream_file.flush()
            on_event(d)
        err = proc.stderr.read()
        return err.strip(), proc.wait()


class ClaudeCode(Adapter):
    name = "claude-code"

    def __init__(self, container, stream_file):
        super().__init__(container, stream_file)
        self.session_id = None

    def run_turn(self, prompt):
        cmd = ["docker", "exec", "-i", self.container, "timeout", str(TURN_TIMEOUT_S),
               "claude", "-p", "--dangerously-skip-permissions", "--output-format", "stream-json", "--verbose"]
        if self.session_id:
            cmd += ["--resume", self.session_id]
        turn, last_assistant_text = Turn(), ""
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, bufsize=1)
        proc.stdin.write(prompt)
        proc.stdin.close()
        for line in proc.stdout:
            self.stream_file.write(line)
            self.stream_file.flush()
            try:
                d = json.loads(line)
            except ValueError:
                continue
            kind = d.get("type")
            if kind == "system" and d.get("subtype") == "init":
                self.session_id = d.get("session_id") or self.session_id
                turn.available_skills = d.get("skills")
            elif kind == "assistant":
                for block in d.get("message", {}).get("content") or []:
                    if block.get("type") == "text" and block["text"].strip():
                        last_assistant_text = block["text"]
                    elif block.get("type") == "tool_use":
                        turn.tool_calls += 1
                        name = block.get("name", "")
                        turn.wrote_files |= name in WRITE_TOOLS
                        turn.asked_tool |= name in ASK_TOOLS
                        if name == "Skill":
                            turn.skills.append((block.get("input") or {}).get("skill", "?"))
            elif kind == "result":
                self.session_id = d.get("session_id") or self.session_id
                turn.final_text = d.get("result") or last_assistant_text
                turn.is_error = bool(d.get("is_error"))
                turn.error_text = turn.final_text if turn.is_error else ""
                turn.denials = [x.get("tool_name", "?") for x in d.get("permission_denials") or []]
                turn.stats = {k: d.get(k) for k in ("duration_ms", "num_turns", "total_cost_usd")}
        err = proc.stderr.read()
        code = proc.wait()
        if not turn.final_text and not turn.is_error:
            turn.is_error, turn.error_text = True, f"no result from claude (exit {code}): {err.strip()[:500]}"
        if not turn.final_text:
            turn.final_text = last_assistant_text
        return turn


SKILL_FILE_RE = re.compile(r"/skills/([^/\s'\"\\]+)/SKILL\.md")


class Codex(Adapter):
    """`codex exec --json`, continued with `codex exec resume <thread id>`.

    Codex's ChatGPT login (auth.json) is refreshed during use. The compose file mounts the host's
    secrets/codex at /run/codex-auth; this copies the login in at the start and saves a refreshed one back
    after every turn (the interactive entrypoint does the same at the end of a session).
    """
    name = "codex"

    def __init__(self, container, stream_file):
        super().__init__(container, stream_file)
        self.thread_id, self.api_key = None, False

    def setup(self):
        _, out = self.sh(
            'if [ -n "$OPENAI_API_KEY" ]; then printenv OPENAI_API_KEY | codex login --with-api-key >/dev/null 2>&1; '
            'echo apikey; elif [ -f /run/codex-auth/auth.json ]; then cp /run/codex-auth/auth.json ~/.codex/auth.json '
            '&& chmod 600 ~/.codex/auth.json; echo login; else echo none; fi')
        self.api_key = out.strip() == "apikey"
        if out.strip() == "none":
            sys.exit("no Codex credentials: run containers/codex-login.sh or set OPENAI_API_KEY in .env.codex")
        # Skills the model will be told about, exactly as Codex renders them (no model call).
        _, text = self.sh("codex debug prompt-input hi 2>/dev/null")
        text = text.replace("\\n", "\n")
        m = re.search(r"### Available skills\n(.*?)(?:\n###|\Z)", text, re.S)
        # Codex prints no "Available skills" section when none are installed; empty output means the command failed.
        self.available_skills = re.findall(r"^- ([a-z][\w-]*): ", m.group(1), re.M) if m else ([] if text.strip() else None)

    def after_turn(self):
        self.sh('a=$HOME/.codex/auth.json; s=/run/codex-auth/auth.json; '
                '[ -f "$a" ] && [ -w "$s" ] && ! cmp -s "$a" "$s" && cp "$a" "$s"; true')

    def run_turn(self, prompt):
        cmd = ["docker", "exec", "-i", self.container, "timeout", str(TURN_TIMEOUT_S)]
        cmd += ["env", "-u", "OPENAI_API_KEY"] if self.api_key else []
        cmd += ["codex", "exec"] + (["resume", self.thread_id] if self.thread_id else [])
        cmd += ["--json", "--dangerously-bypass-approvals-and-sandbox", "--skip-git-repo-check", "-"]
        turn, errors = Turn(), []

        def on_event(d):
            kind = d.get("type")
            if kind == "thread.started":
                self.thread_id = d.get("thread_id") or self.thread_id
            elif kind == "item.completed":
                item = d.get("item") or {}
                itype = item.get("type")
                if itype == "agent_message":
                    turn.final_text = item.get("text") or turn.final_text
                elif itype not in ("reasoning", "todo_list", "error"):
                    turn.tool_calls += 1
                    turn.wrote_files |= itype == "file_change"
                    turn.asked_tool |= (item.get("tool") or item.get("name")) in ASK_TOOLS
                    for name in SKILL_FILE_RE.findall(item.get("command") or ""):
                        turn.skills.append(name)
            elif kind == "turn.completed":
                turn.stats = {"usage": d.get("usage")}
            elif kind == "turn.failed":
                errors.append((d.get("error") or {}).get("message", "turn failed"))
            elif kind == "error":
                errors.append(d.get("message", "error"))

        err, code = self.stream(cmd, prompt, on_event)
        if errors and not turn.stats:
            turn.is_error, turn.error_text = True, "; ".join(errors)[:500]
        elif not turn.final_text:
            turn.is_error, turn.error_text = True, f"no reply from codex (exit {code}): {err[:500]}"
        return turn


class Copilot(Adapter):
    """`copilot -p ... --output-format json`, continued with `--continue` (one session per container).

    Headless Copilot asks questions as plain final-message text (verified), so no --no-ask-user is needed.
    Streaming deltas (ephemeral events) are not written to the stream file, to keep it readable.
    """
    name = "copilot"
    FLAGS = ["--allow-all", "--model", "kimi-k3", "--reasoning-effort", "high", "--output-format", "json"]  # = Dockerfile CMD

    def __init__(self, container, stream_file):
        super().__init__(container, stream_file)
        self.started = False

    def setup(self):
        _, out = self.sh("copilot skill list 2>/dev/null")
        names = re.findall(r"^\s{2}([\w-]+)( \(disabled\))? - ", out, re.M)
        self.available_skills = [n for n, disabled in names if not disabled] if out.strip() else None

    def run_turn(self, prompt):
        cmd = ["docker", "exec", self.container, "timeout", str(TURN_TIMEOUT_S), "copilot", "-p", prompt] + self.FLAGS
        cmd += ["--continue"] if self.started else []
        turn, state = Turn(), {"exit": None}

        def on_event(d):
            kind, data = d.get("type"), d.get("data") or {}
            if d.get("ephemeral"):
                return
            if kind == "assistant.message":
                if (data.get("content") or "").strip():
                    turn.final_text = data["content"]
                for req in data.get("toolRequests") or []:
                    turn.tool_calls += 1
                    turn.asked_tool |= req.get("name") in ASK_TOOLS
                    args_text = json.dumps(req.get("arguments") or {})
                    if req.get("name") == "skill":
                        turn.skills.append((req.get("arguments") or {}).get("skill", "?"))
                    else:
                        turn.skills += SKILL_FILE_RE.findall(args_text)
            elif kind == "tool.execution_complete":
                turn.wrote_files |= bool(data.get("fileEdits"))
            elif kind == "result":
                state["exit"] = d.get("exitCode")
                turn.stats = {"usage": d.get("usage")}

        err, code = self.stream(cmd, None, on_event, keep=lambda d: not d.get("ephemeral"))
        self.started = True
        if state["exit"] not in (0, None) or code not in (0,):
            turn.is_error, turn.error_text = True, f"copilot exit {state['exit']}/{code}: {err[:500]}"
        elif not turn.final_text:
            turn.is_error, turn.error_text = True, f"no reply from copilot: {err[:500]}"
        return turn


ADAPTERS = {"claude-code": ClaudeCode, "codex": Codex, "copilot": Copilot}
USAGE_LIMIT_RE = re.compile(r"usage limit|rate limit|limit reached|too many requests|overloaded", re.I)


# ---------------------------------------------------------------------------
def load_prompts(prompts_dir, env_file):
    env = {}
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()

    def fill(m):
        if m.group(1) not in env:
            sys.exit(f"{m.group(1)} not found in {env_file}")
        return env[m.group(1)]

    files = sorted(Path(prompts_dir).glob("[0-9][0-9]_*.txt"))
    if not files:
        sys.exit(f"no prompts (NN_*.txt) in {prompts_dir}")
    return [(f.name, re.sub(r"\{\{(\w+)\}\}", fill, f.read_text())) for f in files]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tool", required=True, choices=sorted(ADAPTERS))
    ap.add_argument("--container", required=True)
    ap.add_argument("--prompts", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--session", required=True)
    ap.add_argument("--log", required=True, help="the session's run log; a summary is appended to it")
    args = ap.parse_args()

    root = Path(args.root)
    prompts = load_prompts(args.prompts, root / ".env.mysql")
    decisions_path = root / "sessions/logs" / f"{args.session}.driver.jsonl"
    stream_path = root / "sessions/logs" / f"{args.session}.stream.jsonl"
    started = time.monotonic()
    counts, skills, messages, status, available = Counter(), [], 0, 0, None

    with decisions_path.open("w") as decisions, stream_path.open("w") as stream:
        tool = ADAPTERS[args.tool](args.container, stream)
        tool.setup()

        def log(**kw):
            decisions.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), **kw},
                                       ensure_ascii=False) + "\n")
            decisions.flush()

        if tool.available_skills is not None:
            available = tool.available_skills
            log(event="available_skills", skills=available)

        def stopped():
            if messages >= MAX_MESSAGES:
                return f"{MAX_MESSAGES} messages"
            if time.monotonic() - started > MAX_HOURS * 3600:
                return f"{MAX_HOURS} hours"
            return None

        for index, (name, prompt) in enumerate(prompts, 1):
            to_send, sent_why, replies, broken = prompt, f"script:{name}", 0, 0
            while True:
                if (why := stopped()):
                    log(event="stop", reason=why)
                    status = 3
                    break
                messages += 1
                for attempt in range(LIMIT_RETRIES + 1):
                    before = workspace_fingerprint(args.container)
                    t0 = time.monotonic()
                    turn = tool.run_turn(to_send)
                    turn.stats["wall_s"] = round(time.monotonic() - t0, 1)
                    tool.after_turn()
                    after = workspace_fingerprint(args.container)
                    turn.wrote_files |= before is not None and after != before
                    if turn.is_error and USAGE_LIMIT_RE.search(turn.error_text) and attempt < LIMIT_RETRIES:
                        log(event="usage_limit_wait", seconds=LIMIT_WAIT_S, text=turn.error_text[:200])
                        time.sleep(LIMIT_WAIT_S)
                        continue
                    break
                if turn.is_error:
                    log(event="error", message_no=messages, sent=sent_why, text=turn.error_text[:500])
                    status = 1
                    break
                label, matched = classify(turn.final_text, turn.wrote_files, turn.asked_tool, broken)
                skills += turn.skills
                if available is None and turn.available_skills is not None:
                    available = turn.available_skills
                    log(event="available_skills", skills=available)
                if label in REPLIES and replies >= REPLY_CAP:
                    log(event="stuck", message_no=messages, would_have_been=label)
                    label, matched = "stuck", matched
                counts[label] += 1
                log(event="turn", message_no=messages, script_index=index, sent=sent_why, label=label,
                    matched=matched, wrote_files=turn.wrote_files, asked_tool=turn.asked_tool,
                    tool_calls=turn.tool_calls, skills=turn.skills, permission_denials=turn.denials,
                    final_text=turn.final_text, **turn.stats)
                if label in REPLIES:
                    replies += 1
                    broken += label == "broken"
                    to_send, sent_why = REPLIES[label], f"reply:{label}"
                    continue
                break  # advance / offer / stuck -> next scripted prompt
            if status:
                break

        log(event="end", status=status, messages=messages, labels=dict(counts), skills_loaded=sorted(set(skills)))

    summary = [
        f"driver_messages: {messages} sent ({len(prompts)} scripted prompts)",
        "driver_labels:   " + (", ".join(f"{k}={v}" for k, v in sorted(counts.items())) or "none"),
        f"driver_skills_available: {', '.join(available) if available else 'none' if available is not None else 'not reported'}",
        f"driver_skills:   {', '.join(sorted(set(skills))) or 'none loaded'}",
        f"driver_status:   {'complete' if status == 0 else 'stopped early (code %d, see %s)' % (status, decisions_path.name)}",
    ]
    with open(args.log, "a") as f:
        f.write("\n".join(summary) + "\n")
    print("\n".join(summary))
    return status


if __name__ == "__main__":
    sys.exit(main())

# How to Reduce Claude Code Token Costs Without Breaking Anything

## The Problem Everyone Ignores

If you use Claude Code daily, you have probably noticed: it is not cheap. A single coding session can burn through thousands of tokens just on context overhead - system prompts re-sent every turn, full file reads when you needed 10 lines, ANSI color codes cluttering up tool outputs that nobody reads.

The obvious reaction is to compress everything. Strip outputs. Truncate files. Force terse responses. And this is where most people make a critical mistake.

**Reducing tokens the wrong way makes Claude dumber.** It cannot reason about what it cannot see. If you hide error messages, truncate stack traces, or summarize code before Claude reads it, Claude operates on incomplete information - and produces confident but wrong output.

But here is the thing: **a measurable portion of token consumption is pure waste.** Progress bars. ANSI escape codes. Re-reading files you just wrote. Verbose system prompts that say in 350 words what could be said in 50. None of this helps Claude produce better output. Removing this waste saves money without a downside.

This post covers the techniques that work - the ones that cut costs without touching the information Claude actually needs. I built an experiment harness to test them empirically, and the results were clear.

---

## The Core Principle

The boundary is simple:

- **Safe to remove:** Waste. Redundancy. Noise. Things that carry zero decision-relevant information.
- **Dangerous to remove:** Anything Claude might need to reason about. Error messages, implementations, type signatures, warnings.

Think of it like cleaning your desk. Throwing away empty coffee cups and junk mail? That is safe - it clears space for real work. Throwing away the sticky note with your database password? That is dangerous.

The rule: **eliminate waste, never starve the model.**

---

## The Techniques (Ranked by Impact)

The savings claims below come from a reproducible harness: 5 coding tasks (fix a bug, implement a function, find a symbol, rename a variable, explain code) run under baseline and optimized conditions, measuring exact token counts, costs, and pass rate. Every technique that showed savings also maintained quality. The waste was genuinely waste. Run it yourself with `./run_benchmark.sh` in the [benchmark directory](benchmark/) (~$3-5 for a full run).

### 1. Prompt Caching

This is the biggest win in our experiment, and it requires no setup. You just have to not break it.

Claude Code uses prefix-based caching. The system prompt (your CLAUDE.md, tool definitions, conversation history prefix) gets cached for 5 minutes. Every subsequent turn that reuses that prefix gets a 90% discount on those tokens - $0.30 per million instead of $3.00.

**What breaks it:**
- Going idle for more than 5 minutes (cache expires)
- Adding or removing MCP servers mid-session (changes the tool definition prefix)
- Switching models mid-session (caches are model-specific, so the new model must rebuild its cache - a one-time cost that pays off if you stay on the new model)
- Editing your CLAUDE.md during a session (changes the system prompt prefix)

**How to use it:** Just keep working. Check your token usage with `/usage` to monitor session costs. You can also configure a [status line](https://docs.anthropic.com/en/docs/claude-code/statusline) to display cache read vs creation tokens per call, which shows whether your prefix is being reused.

**My experiment showed:** First calls cost $0.079, subsequent calls dropped to $0.033 - a 58% reduction with identical quality (20 out of 20 tasks passed in both conditions).

**Reference:** [Prompt Caching (Anthropic API docs)](https://docs.anthropic.com/en/docs/build-with-claude/prompt-caching) | [Manage Costs Effectively (Claude Code docs)](https://docs.anthropic.com/en/docs/claude-code/costs)

---

### 2. Model Selection

This one surprised me most. For routine tasks - finding symbols, renaming variables, explaining code, fixing simple bugs - Haiku delivered **identical quality** to Sonnet at 64% less cost.

Not "close to identical." The same pass rate in our test: 10 out of 10 tasks passed on both models. (Caveat: this was 5 routine tasks with 2 repeats - a small sample, but the signal is clear for this category of work.)

The trick is knowing when a task is routine. If Claude needs to architect a system, debug a race condition, or reason about complex state machines - use Sonnet or Opus. If it needs to rename 30 variables, find where a function is defined, or run tests and report failures - Haiku handles it well.

**How to use it:** Define agents with specific models. Create a `routine` agent that uses Haiku for simple work, and an `architect` agent that uses Opus for complex problems. Or just switch mid-session with `/model haiku` when the remaining work is straightforward.

The effort level is the other dial. Use `/effort low` for batch or repetitive operations, keep the default (medium) for most work, and reserve `/effort high` for when you are genuinely stuck. It can trigger extended thinking up to 128K tokens per turn at output-token rates, so use it deliberately.

---

### 3. Targeted Tool Usage

Here is something non-obvious: every byte Claude reads in turn 5 stays in the conversation history and gets re-sent on turns 6, 7, 8, and beyond. Reading a 500-line file when only 10 lines are relevant does not just waste tokens once - it wastes them on every subsequent turn.

The fix: tell Claude to use the narrowest tool for the job so less data enters context.

The principle applies across multiple tools:

- **Grep/Bash grep** - search for a pattern and get line numbers without reading entire files
- **Read with offset/limit** - read only the 10 relevant lines instead of a 500-line file
- **LSP (go to definition, find references)** - jump directly to a symbol instead of grepping and reading multiple candidate files
- **Glob** - find files by name pattern without reading their contents
- **Code intelligence plugins** - a single "go to definition" call replaces what might otherwise be a grep + reading 3 files to find the right one
- **Text-based browsing (e.g. agent-browser)** - returns a compact accessibility tree (~200-400 tokens) instead of screenshots (1,500-5,000+ tokens per image). If your workflow involves web fetching, a text-based CLI tool via Bash avoids the vision token tax entirely.

**How to use it:** A single instruction in your CLAUDE.md guides this behavior:

```
Prefer narrow tools: grep/LSP to locate, then Read with offset/limit. Avoid reading entire files.
```

In my multi-turn experiment, this dropped costs by 37%. Claude still found and fixed the bug - just with less context consumed along the way because it read 50 lines instead of 500.

For text-based browsing, [agent-browser](https://github.com/vercel-labs/agent-browser) is a native Rust CLI built specifically for AI agents. Install it as a Claude Code skill with `npx skills add vercel-labs/agent-browser`, then use `agent-browser snapshot -i` to get interactive elements as structured text and act on them by ref (`@e1`, `@e2`) - all via Bash, no vision tokens.

**Important caveat:** This only works in interactive sessions. In one-shot mode (single `claude -p` call), there is no iteration opportunity - Claude reads the file in one pass regardless. The savings come from the compounding effect across multiple turns.

**Reference:** [Tools Reference (Claude Code docs)](https://docs.anthropic.com/en/docs/claude-code/tools-reference) | [Code Intelligence Plugins](https://docs.anthropic.com/en/docs/claude-code/discover-plugins#code-intelligence) | [agent-browser skill](https://skills.sh/vercel-labs/agent-browser)

---

### 4. Safe Hooks

When Claude runs `npm install` or `pytest`, the raw output contains a lot of noise: ANSI color codes, progress bars, repeated "downloading..." lines. These carry zero information but consume tokens that get re-sent every turn.

**How to use it:** A PostToolUse hook can strip this automatically. The core logic is straightforward - regex-strip ANSI codes, collapse repeated lines, remove progress bars while keeping errors intact:

```python
import re, sys, json

input_data = json.loads(sys.stdin.read())
output = input_data.get("tool_result", {}).get("stdout", "")

# Strip ANSI escape codes
output = re.sub(r'\x1b\[[0-9;]*m', '', output)
# Collapse repeated "downloading..." or "installing..." lines
output = re.sub(r'((?:downloading|installing|fetching).*\n){3,}',
                r'\1... (repeated lines collapsed)\n', output, flags=re.IGNORECASE)
# Remove progress bars
output = re.sub(r'[█▓░\|=\-]{5,}.*\n?', '', output)

json.dump({"tool_result": {"stdout": output}}, sys.stdout)
```

Save this as `.claude/hooks/strip_noise.py`, then register it in `.claude/settings.json`:

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Bash",
        "hooks": [{ "type": "command", "command": "python3 .claude/hooks/strip_noise.py" }]
      }
    ]
  }
}
```

**My experiment showed:** 10% cost savings in multi-turn sessions - the hook cleaned ~16,000 tokens of noise from build output that would have been carried forward in context.

The savings scale with output verbosity. A small test script shows modest gains. A 500-line pytest output with color codes and progress bars? Significant.

**Reference:** [Hooks Reference (Claude Code docs)](https://docs.anthropic.com/en/docs/claude-code/hooks)

---

### 5. CLAUDE.md Optimization

Your root CLAUDE.md gets injected into every single API call. Every token in it compounds across your entire session. A verbose 350-token CLAUDE.md costs you on every turn.

#### Compress the root file

Rewrite verbose instructions as telegraphic bullet points:

Before (~350 tokens):
```
## Code Style and Formatting
- Use 4 spaces for indentation (never tabs)
- Maximum line length is 88 characters (following Black formatter conventions)
- Use pytest as the testing framework
- Tests should follow the Arrange-Act-Assert pattern
```

After (~50 tokens):
```
Python utils. Style: black (88 cols), pytest (AAA), google docstrings, type hints.
```

Same information. 85% fewer tokens.

#### Move instructions to subdirectories and path-scoped rules

Claude Code supports CLAUDE.md files in subdirectories and `.claude/rules/` files with path patterns. These only load into context when Claude works with matching files, not on every turn:

```
your-project/
├── CLAUDE.md                  # Keep this small - loads every turn
├── src/api/CLAUDE.md          # Loads only when Claude reads files in src/api/
└── .claude/rules/
    └── testing.md             # Can be scoped to test files only
```

A rule file with path frontmatter:
```markdown
---
paths:
  - "src/api/**/*.ts"
---
Use standard error response format. Include OpenAPI comments.
```

This way, API-specific instructions only enter context when Claude is working on API files - not when it is fixing a typo in the README.

**My experiment showed:** 14.5% fewer effective tokens per call, 7% cost reduction, 10 out of 10 tasks passed in both conditions.

---

## The Behavior Techniques

The five techniques above can be measured with automated tests. The next three cannot - they depend on how *you* work. But they are just as impactful, maybe more so for long sessions.

---

### 6. Conversation Management

Here is something most people do not realize: every tool result from turn 3 is still sitting in context at turn 30. That file Claude read 20 minutes ago? Still costing you tokens on every single subsequent API call.

The context window is a bucket that fills up. If you do not manage it, you will hit the ceiling - and then either the session crashes or auto-compaction kicks in and summarizes away context needed for remaining work.

**The key habits:**

**Compact early, not late.** Use `/compact` when you are at 60-80% context, not 95%. Earlier compaction means the summary has more room to be detailed. Late compaction creates a desperate, lossy summary.

**Tell it what to keep.** Do not just run `/compact`. Run:
```
/compact Keep: the auth redesign decision (JWT over sessions),
the orders table schema, and the failing test. Summarize everything else.
```

This is the difference between a useful summary and a useless one.

**Fresh sessions for unrelated work.** Do not pile "fix the README typo" onto a session that has been debugging authentication for 30 turns. Open a new terminal. The old context is just noise for the new task.

**The Migration Note pattern.** For mid-task context resets, when you still have work to do but the window is filling up, rather than abandoning the session entirely:
1. Ask Claude: "Summarize our current state - what we decided, what is done, what is next"
2. Copy that summary
3. `/clear`
4. Paste: "Continuing from prior session: [summary]. Next task is..."

Clean context window. Zero accumulated noise. All critical decisions preserved.

**Set your auto-compact threshold.** By default, Claude Code auto-compacts at ~95% - often too late. Set it earlier:
```bash
export CLAUDE_AUTOCOMPACT_PCT_OVERRIDE=70
```

**Disable the 1M context window if you do not need it.** If your tasks never need that much context, set `CLAUDE_CODE_DISABLE_1M_CONTEXT=1` to keep the window smaller - faster compaction, lower per-turn costs.

**Reference:** [Manage Costs Effectively (Claude Code docs)](https://docs.anthropic.com/en/docs/claude-code/costs)

---

### 7. Subagent Delegation

This is the highest-leverage architectural technique. When Claude needs to explore your codebase - find all usages of a function, understand how authentication works, run a full test suite - it might read dozens of files and run many commands. All of that lands in your conversation history and stays there for the rest of the session.

Or: you spawn a subagent. The subagent explores with its own context window, reads all those files, and returns a short summary to the parent. The parent context stays clean.

**The math (estimated, not tested):**
- Without delegation: tens of thousands of tokens from file contents and command outputs permanently in context
- With delegation: ~100-200 tokens (the summary) in the parent's context

**How to use it:**

```markdown
# .claude/agents/explorer.md
---
name: explorer
model: haiku
tools: Bash, Read, Glob, Grep
effort: low
---
Explore the codebase to answer the question. Return ONLY a concise 
summary (under 200 words) with file paths and key findings.
```

Then in your session: "Use the explorer agent to find all places where we validate email addresses."

You get the answer. Your context stays clean. The explorer file reads do not persist in your session.

**When to delegate:**
- "Find all usages of X across the codebase"
- "How does the auth system work?"
- "Run the full test suite and tell me what failed"
- Any task where exploration is heavy but the answer is small

**When NOT to delegate:**
- You need the agent to *edit* files (subagents can, but coordination gets complex)
- The context from exploration is needed for your next decision (then keep it local)

**Reference:** [Sub-agents (Claude Code docs)](https://docs.anthropic.com/en/docs/claude-code/sub-agents)

---

### 8. Session Discipline - The Multiplier

This is the least exciting technique and probably the most impactful. Every other technique saves tokens on a specific operation, but this one applies on every prompt, every turn, across the entire session. That is why it multiplies. It is about how you phrase prompts, structure your work, and avoid unnecessary exploration.

**Be specific in prompts.** Compare:

```
# BAD: Vague prompt (Claude reads 20 files, tries multiple approaches)
"Something is wrong with the calculations, can you look into it?"

# GOOD: Specific prompt (Claude reads 1 file, makes 1 edit)
"Fix the off-by-one in the calculate_range function in src/utils.py. The range should include the end value."
```

The vague prompt causes Claude to explore, read files, hypothesize, backtrack. That is potentially many turns of work and significant token usage. The specific prompt is often 1 turn. Same outcome, far fewer tokens.

**Plan before executing.** If you ask Claude to "implement a caching layer," it might try approach A, realize it does not work, undo it, try approach B. That is redo-loop waste. Instead:

```
"Plan how to add a caching layer. Consider Redis vs in-memory. 
Do not write code yet - just outline the approach."
```

Then after reviewing the plan: "Implement option B as described above."

One clean pass instead of three messy attempts. Fewer turns = fewer tokens.

**Keep post-edit summaries in check.** Claude explains every change by default, adding output tokens you may not need. Two options: shut it off entirely, or cap the length. Add to your CLAUDE.md:

```
# Option A - turn off completely:
No post-edit summaries.

# Option B - keep it brief:
Post-edit summaries: 3-5 lines max, no fluff.
```

Pick one based on how you work.

**One task per session for simple work.** A fresh session starts with a clean context window. No residual noise from the previous task. No outdated file reads clogging the history. For quick fixes and single-file edits, this is always cheaper than continuing a long session.

---

## The Dangerous Shortcuts

For contrast, here is what people try that actually hurts quality:

| Technique | Why It Is Dangerous |
|-----------|-------------------|
| Truncating CLI output blindly | Removes the exact error info Claude needs |
| AST skeletons (hiding function bodies) | Claude cannot see bugs in code it cannot read |
| Summarizing tool results before Claude sees them | Summaries lose the specific detail that matters |
| Forcing "caveman speak" on responses | Compresses reasoning, not just formatting |
| Aggressive auto-compaction without guidance | Critical decisions get summarized away |
| Using Haiku for complex architecture | Wrong tool for the job |

The pattern: anything that removes information from Claude's view is a gamble. You might get lucky. You might also spend 3 hours debugging because Claude could not see the relevant error message.

---

## Closing Thought

The token economy is not about being cheap. It is about being precise. Every unnecessary token in context is noise that competes with signal. Removing waste does not just save money - it reduces context clutter, leaving more room for the information that actually matters to the current task.

The best part: once you set this up, it is mostly automatic. Caching works by default. Hooks fire on every tool result. CLAUDE.md stays compressed. You just code normally, and the savings accumulate in the background.

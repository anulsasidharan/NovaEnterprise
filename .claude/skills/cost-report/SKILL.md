---
name: cost-report
description: Report token and agent-spawn costs for this project.
argument-hint: "[session id]"
context: fork
agent: general-purpose
model: haiku
background: false
disable-model-invocation: true
allowed-tools: Read, Grep, Glob, Bash
---

Your task: produce a cost report for this project. Scope, if any: $ARGUMENTS

1. If `scripts/claude_usage/report.py` exists, run it and summarise its output. Otherwise, read the newest session transcript (`*.jsonl`) and its `subagents/` folder under `~/.claude/projects/<project>/` (the folder name is the project path with separators replaced by `-`), and total input, output, cache-read and cache-creation tokens per model.
2. In both cases, read `.claude/agent-calls.jsonl` and list, per agent type: spawn count, models requested, blocked calls, and the `description` of every general-purpose spawn.
3. End by noting that `/usage` shows the main session's totals for free.

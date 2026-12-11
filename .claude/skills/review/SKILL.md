---
name: review
description: Review the current uncommitted diff.
argument-hint: "[focus area]"
context: fork
agent: code-reviewer
background: false
---

Your task: review the current `git diff`. Focus, if any: $ARGUMENTS

Return findings ranked blocker, major, minor, each with file:line.

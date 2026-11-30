# Project Agent Guidelines & Active Skills

This project incorporates five core skill systems in `.agents/skills/`. The agent must **always activate and adhere to these skills in their respective required situations**:

---

## 1. Ponytail — Minimalist Senior Engineering
- **Skills**: `ponytail`, `ponytail-review`, `ponytail-audit`, `ponytail-debt`, `ponytail-gain`, `ponytail-help`
- **When to Use**:
  - Any coding task (writing, refactoring, bug fixing, selecting dependencies, reviewing changes).
  - Whenever simplicity, YAGNI, or avoiding over-engineering is needed.
- **Rules of Engagement**:
  - The best code is code never written. Solve the whole problem with the least new code.
  - Check existing patterns, helpers, standard library, and installed dependencies first before creating anything new.
  - Never introduce unrequested abstractions, wrapper layers, or speculative options.
  - Keep solutions robust: never cut error handling, security boundaries, or test validation.
  - End replies with what was skipped or unverified, and any residual risks.

---

## 2. Unslop — Crafted UI & Frontend Polish
- **Skills**: `unslop`
- **When to Use**:
  - Designing, building, refactoring, or polishing user interfaces (React, Tailwind, HTML, CSS).
  - Whenever UI looks "AI-generated" or vibecoded (purple gradients, glowing borders, emoji badges, inconsistent padding, bloated copy).
- **Rules of Engagement**:
  - Follow the 9 deliberate passes: Spacing, Color, Icons, Copy, Type, Layout, Details, Visuals, Motion.
  - Replace generic templates with distinct, product-specific craft.
  - Keep chrome quiet (calm, neutral backgrounds and structural elements) and focus richness on one hero element or visual.

---

## 3. Elephant-Goldfish Model (EGM) — Spec-Driven Architecture & Review
- **Skills**: `egm-draft`, `egm-review`, `egm-review-loop`, `egm-resolve`, `egm-lite`, `egm-drift-report`, `egm-brainstorm`, `egm-bootstrap`
- **When to Use**:
  - Creating system architecture, feature specifications, API contracts, or high-level design docs.
  - Conducting design reviews, adversarial testing of technical proposals, or checking implementation drift against documentation.
- **Rules of Engagement**:
  - **Elephant**: Gathers complete context, constraints, and requirements to formulate thorough design specifications.
  - **Goldfish**: Reviews designs with fresh, unbiased eyes (subagents or independent evaluation) to catch logical oversights, edge cases, and ambiguity.
  - Detect and fix structural divergence between code and specs with `egm-drift-report`.

---

## 4. Agent-Reach — Multi-Platform Web Content Reader
- **Skills**: `agent-reach`
- **When to Use**:
  - Reading, extracting, or searching content from supported external platforms:
    - YouTube (transcripts, subtitles, video details)
    - Reddit, Twitter/X, GitHub
    - Bilibili, Xiaohongshu, V2EX, Xueqiu, LinkedIn/job listings
  - When standard search or web scraping returns 403/captcha/incomplete content or misses transcripts/comments.
- **Rules of Engagement**:
  - Read-only operations. Never attempt writing, posting, commenting, or credential harvesting.
  - Use project runner: `.agents/skills/agent-reach/scripts/agent-reach <channel> <action> [args]` or `.agents/skills/agent-reach/venv/bin/agent-reach`.

---

## 5. Claude-Code-Setup — Project Automation & Workflow Optimization
- **Skills**: `claude-code-setup`, `claude-automation-recommender`
- **When to Use**:
  - Configuring, evaluating, or recommending automations, hooks, MCP servers, subagents, and development workflows for the repository.
  - Onboarding new toolings or creating repeatable operational runbooks.
- **Rules of Engagement**:
  - Analyze project files and dependencies, recommending targeted 1–2 automations per category to avoid tooling bloat.
  - Follow patterns in `.agents/skills/claude-automation-recommender/references/`.

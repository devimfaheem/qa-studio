"""browser-use engine (pinned 0.13.14). Replay-first:

1. Stored replay script -> re-execute recorded actions with no LLM (assertions included).
2. A replayed step fails -> heal: a new agent continues in the same browser from that point.
3. No script (or force_agent) -> full agent run.
Tests made only of open/click/verify steps need no model at all (mode "direct").
A pass (agent or healed) stores the action history as the new replay script.
"""
import asyncio
import os

os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")
os.environ.setdefault("BROWSER_USE_CLOUD_SYNC", "false")

from browser_use import ActionResult, Agent, AgentHistoryList, BrowserProfile, BrowserSession, Tools  # noqa: E402
from . import checks, llm_factory, replay_match  # noqa: E402
from .task import build_task, heal_task, origin  # noqa: E402
from .types import Outcome, RunContext, TestSpec  # noqa: E402

PAGE_TEXT_JS = "() => document.body ? document.body.innerText : ''"
NEXT = "If every expected result is now confirmed, call done with success=true now."

# Small local models can't follow browser-use's full ~26-action union schema; a UI test only
# needs these. Fewer actions = a much smaller structured-output schema per step.
EXCLUDED_ACTIONS = ["search", "upload_file", "switch", "close", "extract", "search_page",
                    "find_elements", "find_text", "screenshot", "save_as_pdf", "write_file",
                    "replace_file", "read_file", "evaluate"]


def make_tools(allow_navigate: bool = True) -> Tools:
    """Deterministic checks. Recorded like any action, so replay re-verifies without the LLM."""
    blocked = [] if allow_navigate else ["navigate", "go_back"]
    tools = Tools(exclude_actions=EXCLUDED_ACTIONS + blocked)

    @tools.action("Check that the visible page text contains `text` (case-insensitive). "
                  "Use it to confirm each expected result.")
    async def assert_text(text: str, browser_session: BrowserSession):
        page = await browser_session.must_get_current_page()
        body = await page.evaluate(PAGE_TEXT_JS)
        if text.strip().lower() in (body or "").lower():
            return ActionResult(extracted_content=f"PASS: page shows '{text}'. {NEXT}")
        return ActionResult(error=f"CHECK FAILED: page does not show '{text}'")

    @tools.action("Check that the current page URL contains `fragment`, e.g. '/dashboard'.")
    async def assert_url(fragment: str, browser_session: BrowserSession):
        url = await browser_session.get_current_page_url()
        if fragment in url:
            return ActionResult(extracted_content=f"PASS: URL {url} contains '{fragment}'. {NEXT}")
        return ActionResult(error=f"CHECK FAILED: URL {url} does not contain '{fragment}'")

    return tools


def _secrets(ctx: RunContext) -> dict | None:
    vals = {k: v for k, v in (("username", ctx.username), ("password", ctx.password)) if v}
    return {origin(ctx.base_url): vals} if vals else None  # only typed on the app's own origin


def _agent(task: str, ctx: RunContext, session: BrowserSession, tools: Tools, max_steps: int) -> Agent:
    llm = llm_factory.build(ctx)
    return Agent(
        task=task, llm=llm, browser_session=session, tools=tools, sensitive_data=_secrets(ctx),
        use_vision=False, use_judge=False, enable_planning=False, flash_mode=True,
        use_thinking=False, max_actions_per_step=3, max_failures=3, max_history_items=6,
        max_clickable_elements_length=6000,  # keeps page text inside an ~8k context
        directly_open_url=False,  # _open() does it, so navigate can be withheld llm_timeout=240, step_timeout=300,
        enable_signal_handler=False, register_should_stop_callback=ctx.should_stop,
        include_recent_events=False, calculate_cost=False, generate_gif=False)


def _session() -> BrowserSession:
    profile = BrowserProfile(headless=True, chromium_sandbox=False, keep_alive=True,
                             window_size={"width": 1280, "height": 900})
    return BrowserSession(browser_profile=profile)


class StepLog:
    def __init__(self, ctx: RunContext, spec: TestSpec):
        self.ctx, self.spec, self.steps = ctx, spec, []

    async def add(self, session: BrowserSession, mode: str, item, error: str | None = None):
        n = len(self.steps) + 1
        name = f"tc{self.spec.id}_{n:02d}.png"
        shot = None
        try:
            await session.take_screenshot(path=os.path.join(self.ctx.screenshot_dir, name))
            shot = f"{self.ctx.screenshot_url}/{name}"
        except Exception:
            pass
        try:
            url = await session.get_current_page_url()
        except Exception:
            url = None
        out = item.model_output if item else None
        self.steps.append({
            "n": n, "mode": mode, "url": url, "screenshot": shot,
            "goal": getattr(getattr(out, "current_state", None), "next_goal", None) or
                    getattr(getattr(out, "current_state", None), "memory", None),
            "actions": [a.model_dump(exclude_unset=True, exclude_none=True) for a in (out.action if out else [])],
            "results": [r.extracted_content for r in (item.result if item else []) if r.extracted_content][:3],
            "error": error or next((r.error for r in (item.result if item else []) if r.error), None),
        })


def _max_steps(spec: TestSpec) -> int:
    return min(40, 6 + 2 * (len(spec.steps) + len(spec.expected)))


def _checks(history: AgentHistoryList) -> tuple[int, bool]:
    """(passed checks, a failed check was never followed by a passing one)."""
    passed, open_failure = 0, False
    for item in history.history:
        for r in item.result:
            if (r.extracted_content or "").startswith("PASS:"):
                passed, open_failure = passed + 1, False
            elif (r.error or "").startswith("CHECK FAILED"):
                open_failure = True
    return passed, open_failure


def _verdict(history: AgentHistoryList, spec: TestSpec) -> tuple[bool, str | None]:
    """Don't trust the agent's own 'success': small models claim it without doing the steps.
    A pass needs passing assert_* checks; those are also what replay re-verifies."""
    passed, open_failure = _checks(history)
    if history.is_done() and history.is_successful():
        if open_failure:
            return False, "Agent reported success but its last check failed"
        if spec.expected and passed == 0:
            return False, "Agent reported success without confirming any expected result (no passing check)"
        return True, None
    reason = history.final_result() or next((e for e in reversed(history.errors()) if e), None)
    return False, (reason or "Agent did not finish within the step limit")[:2000]


# Clicks the visible link/button with this label: exact match first, else a single partial match.
CLICK_JS = """(label) => {
  const norm = s => (s || '').replace(/\\s+/g, ' ').trim().toLowerCase();
  const all = [...document.querySelectorAll('a,button,summary,[role=button],[role=link],[role=tab],input[type=submit],input[type=button]')]
    .filter(e => e.getClientRects().length);
  const name = e => norm(e.innerText || e.value || e.getAttribute('aria-label'));
  const want = norm(label);
  const exact = all.filter(e => name(e) === want);
  const part = all.filter(e => name(e).includes(want));
  const el = exact[0] || (part.length === 1 ? part[0] : null);
  if (!el) return false;
  el.scrollIntoView({block: 'center'});
  el.click();
  return true;
}"""


async def _failed_checks(session: BrowserSession, wanted: list, ctx: RunContext) -> list[str]:
    """Run the expected results against the page ourselves; retries while the page settles."""
    real = {"<username>": ctx.username or "", "<password>": ctx.password or ""}
    failed: list[str] = []
    for _ in range(5):
        page = await session.must_get_current_page()
        body = checks.squash(await page.evaluate(PAGE_TEXT_JS) or "")
        url = await session.get_current_page_url()
        title = (await page.evaluate("() => document.title") or "").lower()
        failed = []
        for kind, value in wanted:
            actual = value
            for k, v in real.items():
                actual = actual.replace(k, v)
            found = actual in url if kind == "url" else checks.squash(actual) in (title if kind == "title" else body)
            if not found:
                where = {"url": "URL", "title": "Page title", "text": "Page"}[kind]
                failed.append(f'{where} does not contain "{value}"')
        if not failed:
            break
        await asyncio.sleep(1)
    return failed


async def _judge(history: AgentHistoryList, spec: TestSpec, session: BrowserSession,
                 ctx: RunContext) -> tuple[bool, str | None]:
    """Checkable expectations are decided by the code; otherwise fall back to the agent's checks."""
    wanted = checks.parse_all(spec.expected)
    if wanted is None:
        return _verdict(history, spec)
    performed = [name for item in history.history if item.model_output
                 for a in item.model_output.action for name in a.model_dump(exclude_unset=True)]
    skipped = checks.skipped_actions(spec.steps, performed)
    if skipped:
        return False, f"Steps were not performed: the test needs {', '.join(skipped)} but the agent did not"
    failed = await _failed_checks(session, wanted, ctx)
    if failed:
        return False, "; ".join(failed)
    if history.is_done() and history.is_successful():
        return True, None
    return _verdict(history, spec)


def _trim(items: list) -> list:
    """Replay only what the pass needed: drop what the agent did after its last passing check
    (small models wander after passing), keeping the final done step."""
    last_pass = max((i for i, it in enumerate(items)
                     if any((r.extracted_content or "").startswith("PASS:") for r in it.result)), default=None)
    if last_pass is None or last_pass >= len(items) - 1:
        return items
    return items[:last_pass + 1] + [items[-1]]


def _scrub(obj, ctx: RunContext):
    """browser-use writes real secret values into action results; put placeholders back before storing."""
    secrets = (("password", ctx.password), ("username", ctx.username), ("api_key", ctx.api_key))
    pairs = [(v, f"<secret>{k}</secret>") for k, v in secrets if v and len(v) >= 3]
    if not pairs:
        return obj
    if isinstance(obj, str):
        for v, ph in pairs:
            obj = obj.replace(v, ph)
        return obj
    if isinstance(obj, list):
        return [_scrub(x, ctx) for x in obj]
    if isinstance(obj, dict):
        return {k: _scrub(v, ctx) for k, v in obj.items()}
    return obj


def history_with(recorded: AgentHistoryList, upto: int, healed: AgentHistoryList) -> AgentHistoryList:
    """The replayed part plus what the healer did, so skipped-step detection sees both."""
    return AgentHistoryList(history=recorded.history[:upto] + healed.history)


async def _open(session: BrowserSession, url: str) -> None:
    await session.start()
    for attempt in (1, 2, 3):  # DNS or a slow host can fail once
        try:
            return await session.navigate_to(url)
        except Exception:
            if attempt == 3:
                raise
            await asyncio.sleep(2)


async def _run_direct(plan: list, spec: TestSpec, ctx: RunContext, session: BrowserSession,
                      log: StepLog) -> Outcome:
    """Run open/click/verify steps and the expected results in code: seconds, no model."""
    await _open(session, ctx.base_url)
    error = None
    for (op, value), step in zip(plan, spec.steps):
        if op == "click":
            page = await session.must_get_current_page()
            if str(await page.evaluate(CLICK_JS, value)).lower() != "true":
                error = f'No visible link or button labelled "{value}"'
            await asyncio.sleep(1)
        elif op != "open":
            error = "; ".join(await _failed_checks(session, [(op, value)], ctx)) or None
        await log.add(session, "direct", None, error=error)
        log.steps[-1]["goal"] = step
        if error:
            break
    if not error:
        error = "; ".join(await _failed_checks(session, checks.parse_all(spec.expected), ctx)) or None
        await log.add(session, "direct", None, error=error)
        log.steps[-1]["goal"] = "Check the expected results"
    return Outcome("failed" if error else "passed", "direct", failure_reason=error, steps=log.steps)


async def _run_agent(agent: Agent, log: StepLog, session: BrowserSession, mode: str, max_steps: int):
    async def on_end(a: Agent):
        if a.history.history:
            await log.add(session, mode, a.history.history[-1])
    return await agent.run(max_steps=max_steps, on_step_end=on_end)


async def _replay(agent: Agent, history: AgentHistoryList, log: StepLog, session: BrowserSession,
                  ctx: RunContext):
    """Re-execute recorded steps. Returns (failed_index, error) or (None, None) on success."""
    agent.state.session_initialized = True
    await session.start()
    for i, item in enumerate(history.history):
        if ctx.should_stop and await ctx.should_stop():
            return i, "Run cancelled"
        if not item.model_output or not item.model_output.action or item.model_output.action == [None]:
            continue
        if any(r.error for r in item.result):  # the agent recovered from this step originally
            continue
        try:
            results = await agent._execute_history_step(item, delay=1.0)
        except Exception as e:
            await log.add(session, "replay", item, error=str(e)[:500])
            return i, str(e)
        err = next((r.error for r in results if r.error), None)
        item_copy = item.model_copy(update={"result": results})
        await log.add(session, "replay", item_copy, error=err)
        if err:
            return i, err
    return None, None


async def execute(spec: TestSpec, ctx: RunContext) -> Outcome:
    out = await _execute(spec, ctx)
    out.steps = _scrub(out.steps, ctx)
    out.failure_reason = _scrub(out.failure_reason, ctx)
    out.replay_script = _scrub(out.replay_script, ctx)
    return out


async def _execute(spec: TestSpec, ctx: RunContext) -> Outcome:
    os.makedirs(ctx.screenshot_dir, exist_ok=True)
    task = build_task(spec.title, ctx.base_url, spec.steps, spec.expected)
    tools, session, log = make_tools(checks.may_navigate(spec.steps)), _session(), StepLog(ctx, spec)
    max_steps = _max_steps(spec)
    try:
        if (plan := checks.plan(spec.steps, spec.expected)) is not None:
            return await _run_direct(plan, spec, ctx, session, log)
        if spec.replay_script and not ctx.force_agent:
            replayer = _agent(task, ctx, session, tools, max_steps)
            replay_match.install(replayer)
            history = AgentHistoryList.load_from_dict(spec.replay_script, replayer.AgentOutput)
            await _open(session, ctx.base_url)
            failed_at, err = await _replay(replayer, history, log, session, ctx)
            if err == "Run cancelled":
                return Outcome("failed", "replay", failure_reason=err, steps=log.steps)
            if failed_at is None:
                wanted = checks.parse_all(spec.expected)
                failed = await _failed_checks(session, wanted, ctx) if wanted else []
                if failed:
                    return Outcome("failed", "replay", failure_reason="; ".join(failed), steps=log.steps)
                return Outcome("passed", "replay", steps=log.steps)
            # heal: continue from the failing step with the LLM, same browser
            goals = [log.steps[j]["goal"] or str(log.steps[j]["actions"]) for j in range(len(log.steps) - 1)]
            healer = _agent(heal_task(task, goals, err), ctx, session, tools, max_steps)
            healed = await _run_agent(healer, log, session, "heal", max_steps)
            ok, reason = await _judge(history_with(history, failed_at, healed), spec, session, ctx)
            if ok:
                script = {"history": [h.model_dump(sensitive_data=_secrets(ctx)) for h in
                                      _trim(history.history[:failed_at] + healed.history)]}
                return Outcome("passed", "healed", steps=log.steps, replay_script=script)
            return Outcome("failed", "healed", failure_reason=f"Replay failed ({err[:300]}); heal failed: {reason}",
                           steps=log.steps, clear_replay=False)

        await _open(session, ctx.base_url)
        agent = _agent(task, ctx, session, tools, max_steps)
        history = await _run_agent(agent, log, session, "agent", max_steps)
        ok, reason = await _judge(history, spec, session, ctx)
        if ok:
            script = {"history": [h.model_dump(sensitive_data=_secrets(ctx)) for h in _trim(history.history)]}
            return Outcome("passed", "agent", steps=log.steps, replay_script=script)
        return Outcome("failed", "agent", failure_reason=reason, steps=log.steps)
    finally:
        try:
            await session.kill()
        except Exception:
            pass

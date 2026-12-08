"""Run context, budgets, live events, user questions/approvals, step memo, and the state machine runner."""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from idea_schemas.tracing import emit

from orchestrator.clients import Services
from orchestrator.config import APPROVAL_TIMEOUT_S, BUDGETS, QUESTION_TIMEOUT_S


class BudgetExceeded(Exception):
    pass


class RunStopped(Exception):
    pass


@dataclass
class Budget:
    kind: str
    steps: int = 0
    tokens: int = 0
    cost_usd: float = 0.0
    scale: int = 1  # raised by one each time the user approves going past the budget

    @property
    def limits(self) -> dict[str, Any]:
        lim = BUDGETS[self.kind]
        return {k: lim[k] * self.scale for k in ("max_steps", "max_tokens", "max_cost_usd", "max_pages")}

    def over(self) -> str | None:
        lim = self.limits
        if self.steps > lim["max_steps"]:
            return f"{self.steps} steps (limit {lim['max_steps']})"
        if self.tokens > lim["max_tokens"]:
            return f"{self.tokens} tokens (limit {lim['max_tokens']})"
        if self.cost_usd > lim["max_cost_usd"]:
            return f"${self.cost_usd:.4f} (limit ${lim['max_cost_usd']:.2f})"
        return None


class StepMemo:
    """Remembers step outputs by their inputs, so a re-run repeats only the steps whose inputs changed."""

    def __init__(self, ttl_s: float = 6 * 3600):
        self.ttl = ttl_s
        self.data: dict[str, tuple[float, Any]] = {}

    @staticmethod
    def key(step: str, inputs: Any) -> str:
        return step + ":" + hashlib.sha256(json.dumps(inputs, sort_keys=True, default=str).encode()).hexdigest()[:24]

    def get(self, key: str) -> Any | None:
        hit = self.data.get(key)
        return hit[1] if hit and hit[0] > time.time() else None

    def put(self, key: str, value: Any) -> None:
        self.data[key] = (time.time() + self.ttl, value)


MEMO = StepMemo()
SPEND_REFRESH_S = 5.0


@dataclass
class RunContext:
    run_id: str
    kind: str
    user_id: str
    services: Services
    request: dict[str, Any]
    budget: Budget = field(init=False)
    state: str = "START"
    status: str = "running"
    history: list[dict[str, Any]] = field(default_factory=list)
    subscribers: list[asyncio.Queue] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    answers: dict[str, str] = field(default_factory=dict)
    pending_question: list[dict[str, str]] | None = None
    pending_approval: dict[str, Any] | None = None
    approval_decision: bool | None = None
    _answered: asyncio.Event = field(default_factory=asyncio.Event)
    _decided: asyncio.Event = field(default_factory=asyncio.Event)
    step: int = 0
    interactive: bool = True

    def __post_init__(self) -> None:
        self.budget = Budget(self.kind)

    # ---- live events (U3) -------------------------------------------------------------------
    async def event(self, type_: str, **payload: Any) -> None:
        ev = {"type": type_, "state": self.state, "ts": time.time(), **payload}
        self.history.append(ev)
        for q in list(self.subscribers):
            q.put_nowait(ev)

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        for ev in self.history:
            q.put_nowait(ev)
        self.subscribers.append(q)
        return q

    # ---- tracing --------------------------------------------------------------------------------
    async def decide(self, what: str, **extra: Any) -> None:
        self.step += 1
        await emit(run_id=self.run_id, step_id=0, agent="orchestrator", kind="decision", tool=extra.pop("tool", None),
                   input=self.state, output=what + (" " + json.dumps(extra, default=str) if extra else ""))

    async def tool(self, agent: str, service: str, method: str, path: str, body: Any = None, **kw: Any) -> Any:
        """One agent step: count it against the budget, show it live, then call the service."""
        self.budget.steps += 1
        if (why := self.budget.over()) is not None:
            await self._over_budget(why)
        await self.event("tool_call", agent=agent, tool=f"{service}{path}")
        start = time.perf_counter()
        ticker = asyncio.create_task(self._spend_ticker(agent))
        try:
            out = await self.services.call(service, method, path, body, **kw)
        finally:
            ticker.cancel()
        usage = out.get("usage") if isinstance(out, dict) else None
        if isinstance(usage, dict):
            self.budget.tokens += int(usage.get("tokens", 0))
            self.budget.cost_usd += float(usage.get("cost_usd", 0.0))
        await self.refresh_spend()
        await self.event("spend", agent=agent, cost_usd=round(self.budget.cost_usd, 5), tokens=self.budget.tokens,
                         steps=self.budget.steps, ms=int((time.perf_counter() - start) * 1000))
        return out

    async def _spend_ticker(self, agent: str) -> None:
        """While a long step runs, re-read the traced spend so the live badge keeps counting."""
        while True:
            await asyncio.sleep(SPEND_REFRESH_S)
            await self.refresh_spend()
            await self.event("spend", agent=agent, cost_usd=round(self.budget.cost_usd, 5), tokens=self.budget.tokens,
                             steps=self.budget.steps)

    async def refresh_spend(self) -> None:
        """Model calls are traced by the services; their summed cost is the run's real spend."""
        try:
            tr = await self.services.call("agentops", "GET", f"/runs/{self.run_id}/trace", timeout=3, retries=0)
            s = tr["summary"]
            self.budget.cost_usd = max(self.budget.cost_usd, float(s["cost_usd"]))
            self.budget.tokens = max(self.budget.tokens, int(s["tokens"]))
        except Exception:  # noqa: BLE001  spend display must never break a run
            pass

    async def _over_budget(self, why: str) -> None:
        ok = await self.approve(f"continue past the budget: {why}", 0.0)
        if not ok:
            raise BudgetExceeded(why)
        self.budget.scale += 1  # the user allowed one more budget's worth

    # ---- user questions and approvals (U4, U5) --------------------------------------------------
    async def ask(self, questions: list[dict[str, str]]) -> dict[str, str]:
        if not self.interactive:
            return {}
        self.pending_question = questions
        self.status = "waiting_for_answer"
        await self.event("question", questions=questions)
        await self.decide("asked clarifying questions", n=len(questions))
        try:
            await asyncio.wait_for(self._answered.wait(), QUESTION_TIMEOUT_S)
        except TimeoutError:
            await self.decide("no answer in time; continuing with defaults")
        self._answered.clear()
        self.pending_question = None
        self.status = "running"
        return dict(self.answers)

    def answer(self, answers: dict[str, str]) -> None:
        self.answers.update(answers)
        self._answered.set()

    async def approve(self, action: str, cost_usd: float) -> bool:
        if not self.interactive:
            return False
        self.pending_approval = {"action": action, "cost_usd": round(cost_usd, 4),
                                 "spent_usd": round(self.budget.cost_usd, 4)}
        self.status = "waiting_for_approval"
        try:
            await self.services.call("profile", "POST", f"/runs/{self.run_id}/approvals",
                                     {"action": action[:100], "cost_usd": cost_usd})
        except Exception:  # noqa: BLE001
            pass
        await self.event("approval_needed", **self.pending_approval)
        try:
            await asyncio.wait_for(self._decided.wait(), APPROVAL_TIMEOUT_S)
            ok = bool(self.approval_decision)
        except TimeoutError:
            ok = False
        self._decided.clear()
        decision = "approved" if ok else "declined"
        await self.decide(f"approval {decision}: {action}", tool="approval")
        await self.event("approval_result", decision=decision)
        self.pending_approval = None
        self.status = "running"
        return ok

    def decide_approval(self, ok: bool) -> None:
        self.approval_decision = ok
        self._decided.set()


Handler = Callable[[RunContext], Awaitable[str]]


class StateMachine:
    """A small explicit state machine. Each handler returns the next state; only listed transitions are allowed."""

    def __init__(self, name: str, transitions: dict[str, set[str]], handlers: dict[str, Handler]):
        missing = set(transitions) - set(handlers) - {"DONE", "FAILED", "STOPPED"}
        if missing:
            raise ValueError(f"no handler for states {missing}")
        self.name, self.transitions, self.handlers = name, transitions, handlers

    async def run(self, ctx: RunContext, start: str) -> RunContext:
        ctx.state = start
        while ctx.state not in ("DONE", "FAILED", "STOPPED"):
            await ctx.event("step", agent=ctx.state.lower())
            stopped = False
            try:
                nxt = await self.handlers[ctx.state](ctx)
            except BudgetExceeded as exc:
                await ctx.decide(f"stopped: over budget ({exc})")
                ctx.data["error"] = f"stopped over budget: {exc}"
                nxt, stopped = "STOPPED", True
            except RunStopped as exc:
                ctx.data["error"] = str(exc)
                nxt, stopped = "STOPPED", True
            # A stop can happen in any state; every other move must be a listed transition.
            if not stopped and nxt not in self.transitions.get(ctx.state, set()):
                raise RuntimeError(f"{self.name}: illegal transition {ctx.state} -> {nxt}")
            await ctx.decide(f"{ctx.state} -> {nxt}")
            ctx.state = nxt
        ctx.status = {"DONE": "done", "FAILED": "failed", "STOPPED": "stopped"}[ctx.state]
        return ctx

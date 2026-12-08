import asyncio

import httpx
from orchestrator import runtime
from orchestrator.clients import Services
from orchestrator.runtime import RunContext


def test_spend_updates_while_a_long_step_runs(monkeypatch):
    monkeypatch.setattr(runtime, "SPEND_REFRESH_S", 0.05)
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={}))
    ctx = RunContext(run_id="run_s", kind="validate", user_id="u_1", services=Services("run_s", transport),
                     request={"title": "t", "text": "a planner for exam revision"})
    traced = {"tokens": 0}

    async def slow_call(service, method, path, body=None, **kw):
        if service == "agentops":
            traced["tokens"] += 100
            return {"summary": {"cost_usd": traced["tokens"] / 1e6, "tokens": traced["tokens"]}}
        await asyncio.sleep(0.3)
        return {}

    monkeypatch.setattr(ctx.services, "call", slow_call)
    asyncio.run(ctx.tool("validators", "validators", "POST", "/validate", {}))
    during = [e["tokens"] for e in ctx.history if e["type"] == "spend"][:-1]
    assert len(during) >= 3 and during == sorted(during) and during[-1] > during[0]

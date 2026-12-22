from types import SimpleNamespace
import pytest
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from app.agents import Context, build_team, respond
from app.config import Settings
from app.db import User
from app.rag import Embedder
from sqlalchemy import select


def test_production_refuses_unsafe_defaults():
    with pytest.raises(ValueError):
        Settings(_env_file=None, app_env="production")
    with pytest.raises(ValueError):
        Settings(_env_file=None, engine_mode="gemini", google_api_key="")


def test_provider_failure_escalates_without_leaking(client, monkeypatch):
    async def broken(*args):
        raise RuntimeError("SECRET PROVIDER CREDENTIAL")
    monkeypatch.setattr("app.agents.live_reply",broken)
    settings = Settings(_env_file=None, engine_mode="gemini",google_api_key="test-key")
    with client.app.state.sessions() as db:
        user=db.scalar(select(User).where(User.email=="customer@demo.omniops"))
        ctx=Context(db,user,Embedder(client.app.state.settings),"en")
        # Keep this novel request on the ADK path; common order questions now
        # use the verified database fast path and should not invoke Gemini.
        result=respond(ctx,settings,"Please analyze an unusual account reconciliation exception.",[])
        assert result["outcome"]=="escalated"
        assert "SECRET" not in str(result)


def test_fabricated_citation_rejected(client, monkeypatch):
    async def fabricated(*args):
        return "You get a million dollars [made-up-source]"
    monkeypatch.setattr("app.agents.live_reply",fabricated)
    settings=Settings(_env_file=None,engine_mode="gemini",google_api_key="test-key")
    with client.app.state.sessions() as db:
        user=db.scalar(select(User).where(User.email=="customer@demo.omniops"))
        result=respond(Context(db,user,Embedder(client.app.state.settings),"en"),settings,"Refund?",[])
        assert result["outcome"]=="escalated" and not result["citations"]
        assert "million" not in result["answer"]


def test_verified_order_status_uses_database_fast_path(client, monkeypatch):
    async def unexpected(*args):
        raise AssertionError("A verified order status lookup should not call Gemini")

    monkeypatch.setattr("app.agents.live_reply", unexpected)
    settings=Settings(_env_file=None,engine_mode="gemini",google_api_key="test-key")
    with client.app.state.sessions() as db:
        user=db.scalar(select(User).where(User.email=="customer@demo.omniops"))
        result=respond(Context(db,user,Embedder(client.app.state.settings),"hi-en"),
                       settings,"Mera ORD-1001 abhi kahan hai?",[])
    assert result["outcome"]=="answered"
    assert result["route"]=="orders"
    assert "ORD-1001" in result["answer"] and "In transit" in result["answer"]
    assert result["citations"][0]["source_id"]=="order:ORD-1001"


def test_order_details_request_uses_scoped_fast_path(client, monkeypatch):
    async def unexpected(*args):
        raise AssertionError("A scoped order lookup should not call Gemini")

    monkeypatch.setattr("app.agents.live_reply", unexpected)
    settings=Settings(_env_file=None,engine_mode="gemini",google_api_key="test-key")
    with client.app.state.sessions() as db:
        user=db.scalar(select(User).where(User.email=="customer@demo.omniops"))
        result=respond(Context(db,user,Embedder(client.app.state.settings),"en"),
                       settings,"Tell me about ORD-2001",[])
    assert result["outcome"]=="escalated"
    assert result["route"]=="escalation"
    assert not result["citations"]
    assert "ORD-2001" not in result["answer"]


def test_verified_order_does_not_bypass_refund_handoff(client, monkeypatch):
    async def action_request(ctx, settings, message, history):
        ctx.lookup_order("ORD-1001")
        ctx.request_escalation("Refund requires human review")
        return "I approved your refund."

    monkeypatch.setattr("app.agents.live_reply", action_request)
    settings=Settings(_env_file=None,engine_mode="gemini",google_api_key="test-key")
    with client.app.state.sessions() as db:
        user=db.scalar(select(User).where(User.email=="customer@demo.omniops"))
        result=respond(Context(db,user,Embedder(client.app.state.settings),"en"),
                       settings,"Please refund ORD-1001",[])
    assert result["outcome"]=="escalated"
    assert result["route"]=="escalation"
    assert not result["citations"]
    assert "approved" not in result["answer"].lower()


def test_synthetic_policy_uses_retrieved_localized_source_without_generation(client, monkeypatch):
    async def unexpected(*args):
        raise AssertionError("A source-backed synthetic FAQ should not call Gemini")

    monkeypatch.setattr("app.agents.live_reply", unexpected)
    settings=Settings(_env_file=None,engine_mode="gemini",google_api_key="test-key")
    with client.app.state.sessions() as db:
        user=db.scalar(select(User).where(User.email=="customer@demo.omniops"))
        result=respond(Context(db,user,Embedder(client.app.state.settings),"te-en"),
                       settings,"Return cheyadaniki enni days unnayi?",[])
    assert result["outcome"]=="answered"
    assert "30 rojullo" in result["answer"]
    assert len(result["citations"])==1
    assert result["citations"][0]["source_id"]=="policy-returns"


def test_hinglish_wapas_return_faq_uses_source_without_generation(client, monkeypatch):
    async def unexpected(*args):
        raise AssertionError("A supported Hinglish return FAQ should not call Gemini")

    monkeypatch.setattr("app.agents.live_reply", unexpected)
    settings=Settings(_env_file=None,engine_mode="gemini",google_api_key="test-key")
    with client.app.state.sessions() as db:
        user=db.scalar(select(User).where(User.email=="customer@demo.omniops"))
        result=respond(Context(db,user,Embedder(client.app.state.settings),"hi-en"),
                       settings,"Item wapas karne ke liye kitne din milte hain?",[])
    assert result["outcome"]=="answered"
    assert "30 din" in result["answer"]
    assert result["citations"][0]["source_id"]=="policy-returns"


class ScriptedLlm(BaseLlm):
    """Exercises real ADK supervisor -> specialist -> scoped tool without calling Gemini."""
    model: str = "scripted-test"

    async def generate_content_async(self, llm_request, stream=False):
        tools = llm_request.tools_dict
        last_response = None
        for content in llm_request.contents:
            for part in content.parts or []:
                if part.function_response:
                    last_response = part.function_response
        if last_response:
            text = str(last_response.response)
            yield LlmResponse(content=types.Content(role="model",parts=[types.Part(text=text)]))
        elif "order_specialist" in tools:
            yield LlmResponse(content=types.Content(role="model",parts=[types.Part(function_call=types.FunctionCall(name="order_specialist",args={"request":"Track ORD-1001"}))]))
        else:
            yield LlmResponse(content=types.Content(role="model",parts=[types.Part(function_call=types.FunctionCall(name="lookup_order",args={"order_number":"ORD-1001"}))]))


@pytest.mark.asyncio
async def test_real_adk_hierarchy_with_scripted_model(client):
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.adk.agents.run_config import RunConfig
    with client.app.state.sessions() as db:
        user=db.scalar(select(User).where(User.email=="customer@demo.omniops"))
        ctx=Context(db,user,Embedder(client.app.state.settings),"en")
        team=build_team(ctx,ScriptedLlm())
        assert len(team.tools)==3
        sessions=InMemorySessionService()
        await sessions.create_session(app_name="test",user_id=user.id,session_id="test-session")
        runner=Runner(agent=team,app_name="test",session_service=sessions)
        events=[event async for event in runner.run_async(user_id=user.id,session_id="test-session",
                new_message=types.Content(role="user",parts=[types.Part(text="Track ORD-1001")]),run_config=RunConfig(max_llm_calls=8))]
        assert "order:ORD-1001" in ctx.sources
        assert ctx.route=="orders"
        assert any(event.is_final_response() for event in events)


@pytest.mark.asyncio
async def test_live_orchestration_lifecycle_without_network(client, monkeypatch):
    from app.agents import live_reply
    monkeypatch.setattr("google.adk.models.google_llm.Gemini.generate_content_async", ScriptedLlm.generate_content_async)
    settings=Settings(_env_file=None,engine_mode="gemini",google_api_key="synthetic-test-key")
    with client.app.state.sessions() as db:
        user=db.scalar(select(User).where(User.email=="customer@demo.omniops"))
        ctx=Context(db,user,Embedder(client.app.state.settings),"en")
        answer=await live_reply(ctx,settings,"Track ORD-1001",[])
        assert "ORD-1001" in answer
        assert "order:ORD-1001" in ctx.sources


def test_model_timeout_escalates(client, monkeypatch):
    import asyncio
    async def slow(*args):
        await asyncio.sleep(5)
        return "Never returned"
    monkeypatch.setattr("app.agents.live_reply",slow)
    settings=Settings(_env_file=None,engine_mode="gemini",google_api_key="synthetic-test-key",model_timeout_seconds=1)
    with client.app.state.sessions() as db:
        user=db.scalar(select(User).where(User.email=="customer@demo.omniops"))
        result=respond(Context(db,user,Embedder(client.app.state.settings),"en"),settings,
                       "Please analyze an unusual account reconciliation exception.",[])
        assert result["outcome"]=="escalated"
        assert "TimeoutError" in result["escalation_reason"]

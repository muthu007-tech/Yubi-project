from sqlalchemy import inspect
from src.models import Role, User, Agent


def test_all_required_tables_exist(db_session):
    inspector = inspect(db_session.bind)
    tables = set(inspector.get_table_names())
    expected = {
        "roles",
        "users",
        "agents",
        "conversations",
        "transcript_segments",
        "policies",
        "policy_versions",
        "evaluations",
        "violations",
        "invariant_results",
        "review_records",
        "audit_logs",
        "processing_jobs",
    }
    assert expected.issubset(tables)


def test_role_user_agent_relationships(db_session):
    role = Role(name="reviewer", description="Safety Reviewer")
    db_session.add(role)
    db_session.flush()

    user = User(
        username="alice_rev",
        email="alice@yubi.test",
        full_name="Alice Reviewer",
        role_id=role.id,
    )
    agent = Agent(
        agent_code="voice-agent-01",
        name="Loan Collections Agent",
        domain="collections",
        version="1.0.0",
    )
    db_session.add_all([user, agent])
    db_session.commit()

    assert user.role.name == "reviewer"
    assert agent.agent_code == "voice-agent-01"

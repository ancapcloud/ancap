from uuid import uuid4

from sqlalchemy import create_engine, text

from app.services.agency_reports import business_report_history_query


def test_history_projection_filters_before_limit():
    owner, other = uuid4(), uuid4()
    older, newer, mixed, foreign = [uuid4() for _ in range(4)]
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("""CREATE TABLE workflow_runs (
            id CHAR(32), owner_user_id CHAR(32), workflow_slug VARCHAR(120),
            status VARCHAR(32), created_at DATETIME, inputs_json VARCHAR
        )"""))
        for run, user, slug, date in [
            (older, owner, "agency-cart-review", "2026-12-01"),
            (newer, owner, "agency-lead-review", "2026-12-02"),
            (mixed, owner, "token-risk-report", "2026-12-03"),
            (foreign, other, "agency-lead-review", "2026-12-04"),
        ]:
            conn.execute(text("""INSERT INTO workflow_runs VALUES
                (:id, :owner, :slug, 'quoted', :date, 'private data')"""),
                {"id": run.hex, "owner": user.hex, "slug": slug, "date": date})
        rows = conn.execute(business_report_history_query(str(owner), 1)).mappings().all()
        assert [row["id"] for row in rows] == [str(newer), str(older)]
        assert set(rows[0]) == {"id", "workflow_slug", "status", "created_at"}
        assert [row["id"] for row in conn.execute(
            business_report_history_query(str(other), 1)).mappings()] == [str(foreign)]
    engine.dispose()

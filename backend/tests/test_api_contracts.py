from app.schemas.lead import LeadResponse, LeadStatusUpdate
from app.schemas.pagination import PaginatedResponse
from app.schemas.stats import StatsResponse
from app.schemas.tracking import TrackBatch


def test_stats_response_contract():
    response = StatsResponse(
        totalVisitors=1,
        totalLeads=0,
        totalEvents=1,
        activeNow=1,
        leadsToday=0,
        highIntentLeads=0,
        leadsByStatus={},
        leadsByIntent={},
    )

    assert response.totalVisitors == 1
    assert response.totalEvents == 1


def test_lead_status_contract():
    payload = LeadStatusUpdate(
        status="qualified"
    )

    assert payload.status == "qualified"


def test_tracking_batch_contract():
    payload = TrackBatch(
        events=[
            {
                "type": "page_view",
                "page": "https://example.com",
                "timestamp": 1779403800000,
                "anonymous_id": "v_test",
                "session_id": "s_test",
                "metadata": {},
            }
        ]
    )

    assert len(payload.events) == 1


def test_lead_response_includes_score_breakdown():
    lead = LeadResponse(
        id=1,
        visitor_id="v_test",
        score=24,
        intent_level="medium",
        score_breakdown={"visited_pricing_page": 10, "unique_pages": 6, "returning_visitor": 8},
        status="new",
        created_at="2026-01-01T00:00:00Z",
    )

    assert lead.score_breakdown["visited_pricing_page"] == 10


def test_paginated_response_contract():
    page = PaginatedResponse[dict](
        items=[{"id": 1}],
        total=42,
        page=2,
        limit=20,
        pages=3,
    )

    assert page.total == 42
    assert page.page == 2
    assert page.pages == 3
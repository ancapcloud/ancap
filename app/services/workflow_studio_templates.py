"""Read-only Studio starter templates. Drafts copy structure, never secrets."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

STUDIO_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "token-risk",
        "title": "Token risk draft",
        "summary": "Starter Studio draft for a token risk report. Read-only until copied.",
        "steps": [{"slug": "token-risk-report", "inputs": {"audience": "internal reviewers"}}],
        "test_cases": [{"name": "Risk sections", "required_text": ["Risk snapshot", "Evidence gaps"]}],
        "require_review": True,
    },
    {
        "id": "listing-pack",
        "title": "Listing pack draft",
        "summary": "Starter Studio draft for reusable listing answers.",
        "steps": [{"slug": "token-listing-pack", "inputs": {"audience": "listing editors"}}],
        "test_cases": [{"name": "Listing sections", "required_text": ["Token bio", "Listing answers"]}],
        "require_review": True,
    },
    {
        "id": "campaign-plan",
        "title": "Campaign plan draft",
        "summary": "Starter Studio draft for a 14-day campaign plan.",
        "steps": [{"slug": "crypto-campaign-builder", "inputs": {"audience": "community operators"}}],
        "test_cases": [{"name": "Campaign sections", "required_text": ["Campaign plan", "Post ideas"]}],
        "require_review": True,
    },
]


def list_studio_templates() -> list[dict[str, Any]]:
    return [public_studio_template(item) for item in STUDIO_TEMPLATES]


def get_studio_template(template_id: str) -> dict[str, Any] | None:
    for item in STUDIO_TEMPLATES:
        if item["id"] == template_id:
            return public_studio_template(item)
    return None


def public_studio_template(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item["id"],
        "title": item["title"],
        "summary": item["summary"],
        "steps": deepcopy(item["steps"]),
        "test_cases": deepcopy(item["test_cases"]),
        "require_review": item["require_review"],
        "sellable": False,
        "executes": False,
        "connection_ids": [],
        "provider_connection_id": None,
        "note": "Copying creates a draft with your project id. The template is not sold and is not executed.",
    }


def draft_definition(item: dict[str, Any], *, project_id: str, project_name: str) -> dict[str, Any]:
    return {
        "name": item["title"],
        "project_id": project_id,
        "steps": deepcopy(item["steps"]),
        "inputs": {"project_name": project_name, "task_description": item["summary"]},
        "coin_ids": [],
        "require_review": True,
        "connection_ids": [],
        "provider_connection_id": None,
        "test_cases": deepcopy(item["test_cases"]),
    }

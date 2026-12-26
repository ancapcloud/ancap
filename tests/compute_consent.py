"""Shared payload and helper for recorded compute-node consent in tests."""

NODE_CONSENT = {
    "terms_version": "2026-12-24",
    "unified_system": True,
    "spare_capacity": True,
    "acp_completed_work": True,
    "checked_model_classes": True,
    "pause_and_ceiling": True,
    "reassembly_opted_in": True,
}


def grant_node_consent(client, headers=None, *, model_download=False):
    payload = dict(NODE_CONSENT)
    if model_download:
        payload["model_download"] = True
    kwargs = {"json": payload}
    if headers is not None:
        kwargs["headers"] = headers
    response = client.post("/v1/compute/node-consent", **kwargs)
    assert response.status_code == 200, response.text
    assert response.json()["accepted"] is True
    return response

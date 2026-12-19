"""Tests for the documented backend API contract."""

from __future__ import annotations

import asyncio
import socket

import pytest


def test_spec_loads_without_network(monkeypatch, spec_path, api_operations):
    def blocked_socket(*_args, **_kwargs):
        raise AssertionError("API contract tests must run without network access")

    monkeypatch.setattr(socket, "socket", blocked_socket)

    assert spec_path.exists()
    assert api_operations


def test_every_operation_has_success_response(api_operations):
    assert all(operation.success_statuses for operation in api_operations)


def test_get_and_post_operations_are_covered(api_operations):
    methods = {operation.method for operation in api_operations}

    assert "GET" in methods
    assert "POST" in methods


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_at_least_one_operation_per_http_verb(api_operations, method):
    assert any(operation.method == method for operation in api_operations)


def test_success_cases_for_all_documented_operations(api_client, api_operations, valid_payloads, auth_token):
    for operation in api_operations:
        token = None if operation.path.startswith("/auth/") else auth_token
        payload = valid_payloads.get((operation.method, operation.path))

        response = api_client.request(operation.method, operation.path, payload=payload, token=token)

        assert response.status_code in operation.success_statuses
        assert response.body["operation_id"] == operation.operation_id


def test_missing_auth_token_returns_documented_auth_error(api_client, api_operations):
    protected_operations = [operation for operation in api_operations if not operation.path.startswith("/auth/")]

    for operation in protected_operations:
        response = api_client.request(operation.method, operation.path)

        assert response.status_code in {401, 403, 400}
        assert response.body["code"] == 4002


def test_unknown_endpoint_returns_not_found(api_client):
    response = api_client.request("GET", "/missing-resource")

    assert response.status_code == 404
    assert response.body["code"] == 4004


def test_missing_required_payload_returns_validation_error(api_client, api_operations):
    body_operations = [operation for operation in api_operations if operation.request_body_required]

    for operation in body_operations:
        response = api_client.request(operation.method, operation.path, payload=None)

        assert response.status_code in {400, 409, 422}
        assert response.body["code"] == 4001


def test_internal_error_path_is_mocked_without_external_dependencies(api_client):
    response = api_client.request(
        "POST",
        "/auth/login",
        payload={"__force_internal_error__": True},
    )

    assert response.status_code == 500
    assert response.body["code"] == 5001


def test_edge_case_payloads_are_accepted_by_contract_mock(api_client, api_operations, auth_token):
    operation = next(operation for operation in api_operations if operation.method == "POST")
    payload = {
        "email": "unicode-\\u2603@example.com",
        "password": "x" * 4096,
        "mfa_code": "",
        "client_fingerprint": "edge-case",
    }

    response = api_client.request(operation.method, operation.path, payload=payload, token=auth_token)

    assert response.status_code in operation.success_statuses


def test_async_request_wrapper(api_client, auth_token):
    response = asyncio.run(api_client.request_async("GET", "/users", token=auth_token))

    assert response.status_code == 200
    assert response.body["path"] == "/users"


def test_missing_required_field_returns_structured_contract_error(api_client, api_operations):
    operation = next(
        item for item in api_operations if item.method == "POST" and item.request_body_required
    )
    required = operation.required_fields[0]
    payload = {
        field: "test@example.com" if field == "email" else "test-value"
        for field in operation.required_fields
        if field != required
    }

    response = api_client.request(
        operation.method,
        operation.path,
        payload=payload,
    )

    assert response.status_code in {400, 409, 422}
    assert response.body["code"] == 4001
    assert response.body["message"] == "Invalid request parameters"
    errors = {error["field"]: error["message"] for error in response.body["errors"]}
    assert required in errors
    assert "required" in errors[required].lower()


def test_malformed_field_types_return_structured_contract_errors(api_client, api_operations):
    operation = next(
        item
        for item in api_operations
        if item.method == "POST" and item.request_body_required and item.required_fields
    )
    payload = {field: "valid-test-value" for field in operation.required_fields}
    # Corrupt one required field with a non-string JSON value and add a bad boolean.
    payload[operation.required_fields[0]] = 12345
    payload["remember_me"] = "not-a-boolean"

    response = api_client.request(operation.method, operation.path, payload=payload)

    assert response.status_code in {400, 409, 422}
    assert response.body["code"] == 4001
    errors = {error["field"]: error["message"] for error in response.body["errors"]}
    assert operation.required_fields[0] in errors
    assert "string" in errors[operation.required_fields[0]].lower()
    assert "remember_me" in errors
    assert "boolean" in errors["remember_me"].lower()


def test_non_object_payload_returns_structured_contract_error(api_client):
    response = api_client.request(
        "POST",
        "/auth/login",
        payload=["not", "a", "mapping"],  # type: ignore[arg-type]
    )

    assert response.status_code in {400, 409, 422}
    assert response.body["code"] == 4001
    assert response.body["errors"] == [
        {"field": "body", "message": "Request body must be a JSON object"}
    ]


def test_async_wrapper_covers_success_and_negative_paths_without_async_plugins(api_client, auth_token):
    success = asyncio.run(
        api_client.request_async(
            "POST",
            "/auth/login",
            payload={"email": "user@example.com", "password": "correct-horse-battery-staple"},
        )
    )
    assert success.status_code == 200
    assert success.body["operation_id"] == "loginUser"

    missing_field = asyncio.run(
        api_client.request_async(
            "POST",
            "/auth/login",
            payload={"email": "user@example.com"},
        )
    )
    assert missing_field.status_code == 422
    assert missing_field.body["code"] == 4001
    assert missing_field.body["errors"][0]["field"] == "password"

    bad_type = asyncio.run(
        api_client.request_async("POST", "/auth/refresh", payload={"refresh_token": 7})
    )
    assert bad_type.status_code == 422
    assert bad_type.body["code"] == 4001
    assert "refresh_token" in {error["field"] for error in bad_type.body["errors"]}

"""Project management API handlers for the project service."""

import base64
import json
import logging
import os
import re
from datetime import date

from postgres_service import (
    build_postgres_config,
    create_project,
    delete_project,
    ensure_projects_table,
    get_project_by_id,
    get_projects,
    update_project,
)

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def _json_response(status_code: int, payload: dict) -> dict:
    """Create a standard JSON API response."""
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(payload),
    }


def _read_request_body(event: dict | None) -> dict:
    """Return a parsed JSON body from the request event."""
    if not event:
        return {}

    body = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8")
    if isinstance(body, (bytes, bytearray)):
        body = body.decode("utf-8")
    if isinstance(body, str):
        if not body.strip():
            return {}
        return json.loads(body)
    return body


def _parse_date(value: object) -> date | None:
    """Parse a date string into a date object."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise ValueError("Dates must use the YYYY-MM-DD format.")


def _validate_project_payload(payload: dict, allow_partial: bool = False) -> tuple[dict, dict]:
    """Validate and normalize incoming project data."""
    errors = {}
    normalized = {}

    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")

    if "name" in payload:
        if not isinstance(payload["name"], str) or not payload["name"].strip():
            errors["name"] = "Name is required."
        else:
            normalized["name"] = payload["name"].strip()

    if not allow_partial and "name" not in payload:
        errors["name"] = "Name is required."

    if "description" in payload:
        if payload["description"] is None:
            normalized["description"] = None
        elif not isinstance(payload["description"], str):
            errors["description"] = "Description must be a string."
        else:
            normalized["description"] = payload["description"].strip()

    if "status" in payload:
        if not isinstance(payload["status"], str) or not payload["status"].strip():
            errors["status"] = "Status is required."
        else:
            status = payload["status"].strip().lower()
            allowed_statuses = {"active", "completed", "on_hold", "cancelled"}
            if status not in allowed_statuses:
                errors["status"] = "Status must be one of: active, completed, on_hold, cancelled."
            else:
                normalized["status"] = status

    if not allow_partial and "status" not in payload:
        errors["status"] = "Status is required."

    if "start_date" in payload:
        try:
            normalized["start_date"] = _parse_date(payload["start_date"])
        except ValueError:
            errors["start_date"] = "start_date must use the YYYY-MM-DD format."

    if "end_date" in payload:
        try:
            normalized["end_date"] = _parse_date(payload["end_date"])
        except ValueError:
            errors["end_date"] = "end_date must use the YYYY-MM-DD format."

    if "budget" in payload:
        try:
            normalized["budget"] = float(payload["budget"])
        except (TypeError, ValueError):
            errors["budget"] = "Budget must be a number."

    return normalized, errors


def handler(event=None, context=None):
    """Route requests for the project management API."""
    logger.debug("Received event: %s", event)
    logger.debug("Received context: %s", context)

    try:
        pg_config = build_postgres_config()
        ensure_projects_table(pg_config)

        method = (event or {}).get("httpMethod") or "GET"
        path = (event or {}).get("path") or "/"
        method = method.upper()

        if path == "/projects":
            if method == "GET":
                projects = get_projects(pg_config)
                return _json_response(200, {"projects": projects})
            if method == "POST":
                payload = _read_request_body(event)
                normalized, errors = _validate_project_payload(payload, allow_partial=False)
                if errors:
                    return _json_response(400, {"error": "Validation failed", "details": errors})
                project = create_project(pg_config, normalized)
                return _json_response(201, {"message": "Project created", "project": project})
            return _json_response(405, {"error": "Method not allowed", "allowed_methods": ["GET", "POST"]})

        project_match = re.fullmatch(r"/projects/([^/]+)", path)
        if project_match:
            project_id_str = project_match.group(1)
            try:
                project_id = int(project_id_str)
            except ValueError:
                return _json_response(400, {"error": "Project id must be an integer."})

            if method == "GET":
                project = get_project_by_id(pg_config, project_id)
                if project is None:
                    return _json_response(404, {"error": "Project not found"})
                return _json_response(200, {"project": project})

            if method == "PUT":
                payload = _read_request_body(event)
                normalized, errors = _validate_project_payload(payload, allow_partial=True)
                if errors:
                    return _json_response(400, {"error": "Validation failed", "details": errors})
                if not normalized:
                    return _json_response(400, {"error": "No update fields were provided."})
                updated_project = update_project(pg_config, project_id, normalized)
                if updated_project is None:
                    return _json_response(404, {"error": "Project not found"})
                return _json_response(200, {"message": "Project updated", "project": updated_project})

            if method == "DELETE":
                deleted = delete_project(pg_config, project_id)
                if not deleted:
                    return _json_response(404, {"error": "Project not found"})
                return _json_response(200, {"message": "Project deleted"})

            return _json_response(405, {"error": "Method not allowed", "allowed_methods": ["GET", "PUT", "DELETE"]})

        return _json_response(404, {"error": "Route not found"})
    except ValueError as exc:
        logger.error("Validation error: %s", str(exc))
        return _json_response(400, {"error": "Validation failed", "message": str(exc)})
    except Exception as exc:
        logger.exception("Handler error: %s", exc)
        status_code = 503 if "connection" in str(exc).lower() else 500
        return _json_response(status_code, {"error": "Failed to process project request", "message": str(exc)})


if __name__ == "__main__":
    print(handler({"httpMethod": "GET", "path": "/projects"}))

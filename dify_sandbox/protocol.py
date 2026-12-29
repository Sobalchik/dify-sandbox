"""Validate the direct Jinja2 protocol used by the Dify fork."""

import json


def extract_job(payload):
    if (
        set(payload) != {"language", "code", "inputs"}
        or payload["language"] != "jinja2"
    ):
        raise ValueError
    if not isinstance(payload["code"], str) or not isinstance(payload["inputs"], dict):
        raise TypeError
    return json.dumps(
        {"template": payload["code"], "inputs": payload["inputs"]}, allow_nan=False
    )

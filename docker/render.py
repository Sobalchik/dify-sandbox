"""Fixed entry point inside the isolated worker. Only JSON crosses stdin."""

import json
import sys

from jinja2 import TemplateError
from jinja2.sandbox import ImmutableSandboxedEnvironment


def render(job):
    env = ImmutableSandboxedEnvironment()
    template = env.from_string(job["template"])
    return template.render(**job["inputs"])


if __name__ == "__main__":
    try:
        output = render(json.load(sys.stdin.buffer))
        sys.stdout.buffer.write(output.encode("utf-8"))
    except (
        TemplateError,
        ValueError,
        TypeError,
        ArithmeticError,
        RecursionError,
    ) as exc:
        sys.exit(f"Jinja2 {type(exc).__name__}: {exc}")

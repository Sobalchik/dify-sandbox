import os

import uvicorn


def main():
    uvicorn.run(
        "dify_sandbox.api:app",
        host=os.getenv("SANDBOX_HOST", "127.0.0.1"),
        port=int(os.getenv("SANDBOX_PORT", "8194")),
        limit_concurrency=100,
    )


if __name__ == "__main__":
    main()

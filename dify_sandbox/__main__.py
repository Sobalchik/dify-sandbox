import os

import uvicorn


def main():
    if not os.getenv("API_KEY"):
        raise SystemExit("Set API_KEY before starting the server")
    uvicorn.run("dify_sandbox.api:app", host=os.getenv("SANDBOX_HOST", "127.0.0.1"),
                port=int(os.getenv("SANDBOX_PORT", "8194")), limit_concurrency=100)


if __name__ == "__main__":
    main()

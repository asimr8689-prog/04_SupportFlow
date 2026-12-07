"""`python -m supportflow.api.server` - uses FastAPI when installed, otherwise Starlette."""

import argparse
import importlib.util

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the SupportFlow API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    adapter = "fastapi_app" if importlib.util.find_spec("fastapi") else "starlette_app"
    print(f"Starting with the {adapter.split('_')[0]} adapter")
    uvicorn.run(
        f"supportflow.api.{adapter}:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        access_log=False,
    )


if __name__ == "__main__":
    main()

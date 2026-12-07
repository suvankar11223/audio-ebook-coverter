"""Read-only HTTP readiness and release identity check; safe for a public URL."""
import argparse
import json
import sys
import urllib.request


def read_json(base_url, path):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(base_url.rstrip("/") + path, timeout=10) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--expected-commit")
    args = parser.parse_args()
    try:
        assert read_json(args.base_url, "/health/live")["status"] == "alive"
        assert read_json(args.base_url, "/health/ready")["status"] == "ready"
        version = read_json(args.base_url, "/api/v1/version")
        assert version["service"] == "katharupustaka"
        if args.expected_commit:
            assert version["commit"] == args.expected_commit, "Running commit does not match release"
        print(json.dumps({"status": "passed", "version": version}))
        return 0
    except Exception as exc:
        print(f"Health check failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

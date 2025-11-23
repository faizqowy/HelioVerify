import os
import subprocess
import argparse
from pathlib import Path
import json

COMMON_ROUTE_PATTERNS = [
    "routes.js","routes.ts","routes.py","router.js","router.py","routes/*.js","app/routes",
    "controllers/routes","routes/index.js","server/routes.js","router.go"
]
OPENAPI_NAMES = ["openapi.yaml","openapi.yml","openapi.json","swagger.yaml","swagger.yml","swagger.json","api.yaml","api.yml","api.json"]
DOCKER_COMPOSE_NAMES = ["docker-compose.yml","docker-compose.yaml","compose.yml"]

def find_files(root, names):
    matches = []
    for dirpath, _, filenames in os.walk(root):
        for name in filenames:
            if name.lower() in names:
                matches.append(os.path.join(dirpath, name))
    return matches

def find_route_files(root):
    matches = []
    for dirpath, dirnames, filenames in os.walk(root):
        # quick heuristic: check filenames and directories
        for f in filenames:
            if f in COMMON_ROUTE_PATTERNS:
                matches.append(os.path.join(dirpath, f))
        # directory checks
        for d in dirnames:
            if any(p.rstrip("/*") == d for p in COMMON_ROUTE_PATTERNS if "/" in p or "*" in p):
                matches.append(os.path.join(dirpath, d))
    return matches

def run_cmd(cmd, cwd=None):
    try:
        out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True)
        return out.stdout
    except subprocess.CalledProcessError as e:
        return f"ERROR (exit {e.returncode}): {e.stderr.strip()}"

def scan_repo(path, args):
    info = {"repo": path, "docker_compose": [], "dockerfiles": [], "openapi": [], "routes": [], "notes": []}

    # find docker compose
    for name in DOCKER_COMPOSE_NAMES:
        info["docker_compose"].extend(find_files(path, [name]))
    # Dockerfiles
    for dirpath, _, filenames in os.walk(path):
        for f in filenames:
            if f == "Dockerfile":
                info["dockerfiles"].append(os.path.join(dirpath, f))
    # openapi
    info["openapi"].extend(find_files(path, OPENAPI_NAMES))
    # routes
    info["routes"].extend(find_route_files(path))

    # optional validations
    if args.validate_docker:
        for dc in info["docker_compose"]:
            # run docker-compose config to verify syntax (won't start containers)
            cmd = ["docker-compose", "-f", dc, "config"]
            info.setdefault("docker_validate", {})[dc] = run_cmd(cmd, cwd=path)

    if args.spectral:
        # spectral requires `spectral` in PATH (npm i -g @stoplight/spectral-cli)
        for oa in info["openapi"]:
            cmd = ["spectral", "lint", oa, "--format", "json"]
            info.setdefault("spectral_results", {})[oa] = run_cmd(cmd, cwd=path)

    return info

def main():
    ap = argparse.ArgumentParser(description="Scan cloned repos for docker-compose, OpenAPI, routes.")
    ap.add_argument("dir", help="Directory with cloned repos (default: cloned_repos)")
    ap.add_argument("--validate-docker", action="store_true", help="Run `docker-compose config` on found compose files (requires docker-compose)")
    ap.add_argument("--spectral", action="store_true", help="Run Spectral lint on OpenAPI files (requires spectral CLI installed)")
    ap.add_argument("--output", default="scan_report.json", help="JSON output file")
    args = ap.parse_args()

    root = args.dir
    report = []
    for entry in sorted(os.listdir(root)):
        repo_path = os.path.join(root, entry)
        if os.path.isdir(repo_path):
            print("Scanning:", repo_path)
            info = scan_repo(repo_path, args)
            report.append(info)

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print("Scan finished. JSON saved to", args.output)

if __name__ == "__main__":
    main()

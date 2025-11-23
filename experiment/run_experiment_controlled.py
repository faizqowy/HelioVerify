import os
import subprocess
import argparse
from pathlib import Path
import json
import sys
import random

EXCLUDE_DIRS = {'.git', 'venv', 'env', 'node_modules', '__pycache__', '.vscode'}

SCRIPT_DIR = Path(__file__).resolve().parent
TOOLS_DIR = SCRIPT_DIR / ".." / "tools"
PARSER_DIR = TOOLS_DIR / "parser"
SOLVER_DIR = TOOLS_DIR / "solver"

ROUTES_PARSER_SCRIPT = PARSER_DIR / "routes_parser.py"
MAIN_PARSER_SCRIPT = PARSER_DIR / "main_parser.py"
MAIN_SOLVER_SCRIPT = SOLVER_DIR / "main_solver.py"

# Dummy OpenAPI templates
DUMMY_OPENAPI_SAT = {
    "openapi": "3.0.0",
    "info": {"title": "Dummy SAT API", "version": "1.0.0"},
    "paths": {
        "/hello": {
            "get": {
                "summary": "Simple SAT endpoint",
                "responses": {
                    "200": {"description": "OK"}
                }
            }
        }
    }
}

DUMMY_OPENAPI_UNSAT = {
    "openapi": "3.0.0",
    "info": {"title": "Dummy UNSAT API", "version": "1.0.0"},
    "paths": {
        "/goodbye": {
            "post": {
                "summary": "Conflicting UNSAT endpoint",
                "responses": {
                    "404": {"description": "Not Found"}
                }
            }
        }
    }
}

def find_files(repo_path: Path) -> dict:
    docker_file = None
    openapi_files = []
    route_files = []

    for ext in ['*.yml', '*.yaml']:
        found_docker = list(repo_path.rglob(ext))
        if found_docker:
            specific = [f for f in found_docker if f.name.startswith('docker-compose')]
            docker_file = specific[0] if specific else found_docker[0]
            break

    if not docker_file:
        if (repo_path / "docker-compose.yml").exists():
            docker_file = repo_path / "docker-compose.yml"
        elif (repo_path / "docker-compose.yaml").exists():
            docker_file = repo_path / "docker-compose.yaml"

    openapi_patterns = ['*openapi.json*', '*openapi.yml*', '*openapi.yaml*',
                        '*swagger.json*', '*swagger.yml*', '*swagger.yaml*']
    for name in openapi_patterns:
        for f in repo_path.rglob(name):
            if not any(part in EXCLUDE_DIRS for part in f.parts):
                openapi_files.append(f)

    for ext in ['*.py', '*.js', '*.go']:
        for f in repo_path.rglob(ext):
            if not any(part in EXCLUDE_DIRS for part in f.parts):
                route_files.append(f)

    return {
        "docker_compose": docker_file,
        "openapi_files": list(set(openapi_files)),
        "route_files": list(set(route_files))
    }

def create_dummy_openapi(output_dir: Path, version: str) -> Path:
    # Buat file OpenAPI dummy SAT atau UNSAT
    if version == "sat":
        data = DUMMY_OPENAPI_SAT
    else:
        data = DUMMY_OPENAPI_UNSAT
    out_path = output_dir / f"dummy_openapi_{version}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return out_path

def run_single_test(repo_path: Path, output_dir: Path, openapi_files, docker_file, route_files):
    log_path = output_dir / "experiment.log"
    with open(log_path, "w", encoding="utf-8") as log:
        log.write(f"--- [START CONTROLLED] {repo_path.name} ---\n")

        if not docker_file or not docker_file.exists():
            log.write("FAIL: docker-compose.yml tidak ditemukan.\n")
            print(f"  [FAIL] {repo_path.name}: Tidak ada docker-compose.")
            return

        if not route_files:
            log.write("FAIL: Tidak ada file route.\n")
            print(f"  [FAIL] {repo_path.name}: Tidak ada file route.")
            return

        routes_json = output_dir / "routes.json"
        spec_json = output_dir / "system_spec.json"
        result_json = output_dir / "verification_result.json"
        routes_list = output_dir / "route_files.txt"

        # Tulis daftar file route
        with open(routes_list, "w", encoding="utf-8") as f_list:
            for rf in route_files:
                f_list.write(str(rf) + "\n")

        # routes_parser
        cmd_routes = [
            sys.executable, str(ROUTES_PARSER_SCRIPT),
            "--output", str(routes_json),
            "--files-from-list", str(routes_list)
        ]
        proc1 = subprocess.run(cmd_routes, capture_output=True, text=True, encoding="utf-8")
        log.write(proc1.stdout + proc1.stderr + "\n")
        if proc1.returncode != 0:
            log.write("FAIL: routes_parser.py gagal.\n")
            print(f"  [FAIL] {repo_path.name}: routes_parser.py gagal.")
            return

        # main_parser
        cmd_parser = [
            sys.executable, str(MAIN_PARSER_SCRIPT),
            "--compose", str(docker_file),
            "--output", str(spec_json),
            "--openapi"
        ] + [str(f) for f in openapi_files]
        proc2 = subprocess.run(cmd_parser, capture_output=True, text=True, encoding="utf-8")
        log.write(proc2.stdout + proc2.stderr + "\n")
        if proc2.returncode != 0:
            log.write("FAIL: main_parser.py gagal.\n")
            print(f"  [FAIL] {repo_path.name}: main_parser.py gagal.")
            return

        # main_solver
        cmd_solver = [
            sys.executable, str(MAIN_SOLVER_SCRIPT),
            "--specs", str(spec_json),
            "--routes", str(routes_json),
            "--output", str(result_json)
        ]
        proc3 = subprocess.run(cmd_solver, capture_output=True, text=True, encoding="utf-8")
        log.write(proc3.stdout + proc3.stderr + "\n")
        if not result_json.exists():
            log.write("FAIL: main_solver.py gagal.\n")
            print(f"  [FAIL] {repo_path.name}: main_solver.py gagal.")
            return

        log.write("SUCCESS: Semua tahap berhasil.\n")
        print(f"  [SUCCESS] {repo_path.name} ({output_dir.name})")

def main():
    parser = argparse.ArgumentParser(description="Eksperimen Terkontrol SAT dan UNSAT HelioVerify (maks 15 repo tanpa OpenAPI).")
    parser.add_argument("--input_dir", default="../data/cloned_repos", help="Folder repositori input")
    parser.add_argument("--output_dir", default="controlled_experiment_sat_unsat", help="Folder hasil eksperimen")
    args = parser.parse_args()

    input_path = (SCRIPT_DIR / args.input_dir).resolve()
    output_path = (SCRIPT_DIR / args.output_dir).resolve()

    if not input_path.is_dir():
        print(f"Error: Folder input '{input_path}' tidak ditemukan.")
        return

    os.makedirs(output_path, exist_ok=True)
    print(f"Memulai eksperimen SAT dan UNSAT di: {output_path}")

    repos = [d for d in input_path.iterdir() if d.is_dir() and d.name not in EXCLUDE_DIRS]

    # Pilih repos tanpa OpenAPI
    repos_no_openapi = []
    for repo in repos:
        f = find_files(repo)
        if not f["openapi_files"]:
            repos_no_openapi.append(repo)

    # Batasi 15 repos
    if len(repos_no_openapi) > 15:
        repos_no_openapi = random.sample(repos_no_openapi, 15)

    print(f"Menjalankan eksperimen pada {len(repos_no_openapi)} repositori tanpa OpenAPI.")

    for repo in repos_no_openapi:
        print(f"\n--- {repo.name} ---")
        f = find_files(repo)
        docker_file = f["docker_compose"]
        route_files = f["route_files"]

        # SAT version
        repo_sat = output_path / f"{repo.name}_sat"
        os.makedirs(repo_sat, exist_ok=True)
        sat_openapi = create_dummy_openapi(repo_sat, "sat")
        run_single_test(repo, repo_sat, [sat_openapi], docker_file, route_files)

        # UNSAT version
        repo_unsat = output_path / f"{repo.name}_unsat"
        os.makedirs(repo_unsat, exist_ok=True)
        unsat_openapi = create_dummy_openapi(repo_unsat, "unsat")
        run_single_test(repo, repo_unsat, [unsat_openapi], docker_file, route_files)

    print("\nEksperimen SAT & UNSAT selesai. Hasil disimpan di:", output_path)

if __name__ == "__main__":
    main()

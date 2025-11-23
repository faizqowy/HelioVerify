import os
import subprocess
import argparse
from pathlib import Path
import json
import sys

# Skipped Dirs
EXCLUDE_DIRS = {'.git', 'venv', 'env', 'node_modules', '__pycache__', '.vscode'}

SCRIPT_DIR = Path(__file__).resolve().parent
TOOLS_DIR = SCRIPT_DIR / ".." / "tools"
PARSER_DIR = TOOLS_DIR / "parser"
SOLVER_DIR = TOOLS_DIR / "solver"

ROUTES_PARSER_SCRIPT = PARSER_DIR / "routes_parser.py"
MAIN_PARSER_SCRIPT = PARSER_DIR / "main_parser.py"
MAIN_SOLVER_SCRIPT = SOLVER_DIR / "main_solver.py"

def find_files(repo_path: Path) -> dict:
    # Mencari file yang diperlukan secara rekursif di dalam folder repo
    docker_file = None
    openapi_files = []
    route_files = []

    # 1. Cari file docker-compose
    for ext in ['*.yml', '*.yaml']:
        found_docker = list(repo_path.rglob(ext))
        if found_docker:
            # Cari yang paling spesifik 'docker-compose.yml'
            specific_file = [f for f in found_docker if f.name.startswith('docker-compose')]
            if specific_file:
                docker_file = specific_file[0]
                break
            # Jika tidak, ambil saja yang pertama ditemukan
            docker_file = found_docker[0]
            break
            
    if not docker_file:
        # Coba lagi dengan nama file eksplisit jika rglob gagal
        if (repo_path / "docker-compose.yml").exists():
            docker_file = repo_path / "docker-compose.yml"
        elif (repo_path / "docker-compose.yaml").exists():
            docker_file = repo_path / "docker-compose.yaml"

    # 2. Cari file OpenAPI/Swagger
    openapi_names = ['*openapi.json*', '*openapi.yml*', '*openapi.yaml*',
                     '*swagger.json*', '*swagger.yml*', '*swagger.yaml*']
    for name in openapi_names:
        for f in repo_path.rglob(name):
            if not any(part in EXCLUDE_DIRS for part in f.parts):
                openapi_files.append(f)
    
    # 3. Cari file rute (kode sumber)
    route_exts = ['*.py', '*.js', '*.go']
    for ext in route_exts:
        for f in repo_path.rglob(ext):
            if not any(part in EXCLUDE_DIRS for part in f.parts):
                route_files.append(f)

    return {
        "docker_compose": docker_file,
        "openapi_files": list(set(openapi_files)), # Hapus duplikat
        "route_files": list(set(route_files))
    }

def run_single_test(repo_path: Path, output_dir: Path):
    # Menjalankan alur pengujian penuh (3 script) untuk satu repositori
    log_file_path = output_dir / "experiment.log"
    
    with open(log_file_path, 'w', encoding='utf-8') as log_file:
        log_file.write(f"--- [START] Processing: {repo_path.name} ---\n")
        
        # 1. Temukan file
        log_file.write("[FINDING FILES]\n")
        files = find_files(repo_path)
        
        docker_file = files["docker_compose"]
        openapi_files = files["openapi_files"]
        route_files = files["route_files"]
        
        # Validasi File
        if not docker_file or not docker_file.exists():
            log_file.write("FAIL: 'docker-compose.yml' not found.\n")
            print(f"  [FAIL] {repo_path.name}: 'docker-compose.yml' not found.")
            return

        if not openapi_files:
            log_file.write("FAIL: No 'openapi' or 'swagger' files found.\n")
            print(f"  [FAIL] {repo_path.name}: No OpenAPI/Swagger files found.")
            return

        if not route_files:
            log_file.write("FAIL: No .py, .js, or .go route files found.\n")
            print(f"  [FAIL] {repo_path.name}: No source code files found.")
            return
            
        log_file.write(f"  - Docker: {docker_file.relative_to(repo_path)}\n")
        log_file.write(f"  - OpenAPI: {[str(f.relative_to(repo_path)) for f in openapi_files]}\n")
        log_file.write(f"  - Routes: {len(route_files)} source files found.\n")
        
        # Menentukan path file output
        routes_json_path = output_dir / "routes.json"
        spec_json_path = output_dir / "system_spec.json"
        result_json_path = output_dir / "verification_result.json"
        routes_list_txt_path = output_dir / "route_files.txt" # File baru untuk daftar file

        try:
            # 2. Buat route_files.txt dan jalankan routes_parser.py
            log_file.write(f"\n[STEP 1] Writing file list to {routes_list_txt_path.name}...\n")
            try:
                with open(routes_list_txt_path, 'w', encoding='utf-8') as f_list:
                    for r_file in route_files:
                        f_list.write(f"{r_file}\n")
                log_file.write(f"SUCCESS: Wrote {len(route_files)} paths.\n")
            except Exception as e:
                log_file.write(f"FAIL: Gagal menulis file list: {e}\n")
                print(f"  [FAIL] {repo_path.name}: Gagal menulis file list.")
                return

            log_file.write(f"\n[STEP 1b] Running routes_parser.py...\n")
            
            # Ubah perintah untuk menggunakan file list
            cmd_routes = [
                sys.executable, str(ROUTES_PARSER_SCRIPT),
                '--output', str(routes_json_path),
                '--files-from-list', str(routes_list_txt_path) # Argumen baru
            ]
            
            proc1 = subprocess.run(cmd_routes, capture_output=True, text=True, encoding='utf-8')
            log_file.write(proc1.stdout + "\n")
            log_file.write(proc1.stderr + "\n")
            
            if proc1.returncode != 0:
                log_file.write(f"FAIL: routes_parser.py gagal (return code {proc1.returncode}).\n")
                print(f"  [FAIL] {repo_path.name}: routes_parser.py gagal.")
                return

            log_file.write(f"SUCCESS: {routes_json_path.name} dibuat.\n")
            
            # 3. Jalankan main_parser.py
            log_file.write(f"\n[STEP 2] Running main_parser.py...\n")
            cmd_parser = [
                sys.executable, str(MAIN_PARSER_SCRIPT),
                '--compose', str(docker_file),
                '--output', str(spec_json_path),
                '--openapi'
            ] + [str(f) for f in openapi_files]

            proc2 = subprocess.run(cmd_parser, capture_output=True, text=True, encoding='utf-8')
            log_file.write(proc2.stdout + "\n")
            log_file.write(proc2.stderr + "\n")

            if proc2.returncode != 0:
                log_file.write(f"FAIL: main_parser.py gagal (return code {proc2.returncode}).\n")
                print(f"  [FAIL] {repo_path.name}: main_parser.py gagal.")
                return

            log_file.write(f"SUCCESS: {spec_json_path.name} dibuat.\n")

            # 4. Menjalankan main_solver.py
            log_file.write(f"\n[STEP 3] Running main_solver.py...\n")
            cmd_solver = [
                sys.executable, str(MAIN_SOLVER_SCRIPT),
                '--specs', str(spec_json_path),
                '--routes', str(routes_json_path),
                '--output', str(result_json_path)
            ]

            proc3 = subprocess.run(cmd_solver, capture_output=True, text=True, encoding='utf-8')
            log_file.write(proc3.stdout + "\n")
            log_file.write(proc3.stderr + "\n")
            
            if not result_json_path.exists():
                log_file.write(f"FAIL: main_solver.py gagal dijalankan (return code {proc3.returncode}).\n")
                print(f"  [FAIL] {repo_path.name}: main_solver.py gagal.")
                return

            log_file.write(f"SUCCESS: {result_json_path.name} dibuat.\n")
            print(f"  [SUCCESS] {repo_path.name} -> {result_json_path.name}")

        except Exception as e:
            log_file.write(f"\n--- SCRIPT EXCEPTION ---\n{e}\n")
            print(f"  [FAIL] {repo_path.name}: Terjadi error Python: {e}")
        
        finally:
            log_file.write(f"\n--- [END] Processing: {repo_path.name} ---")

def main():
    parser = argparse.ArgumentParser(description="Jalankan eksperimen HelioVerify pada banyak repositori.")
    parser.add_argument(
        "--input_dir",
        default="../data/cloned_repos",
        help="Folder input yang berisi sub-folder repositori (default: '../data/cloned_repos')"
    )
    parser.add_argument(
        "--output_dir",
        default="experiment_result",
        help="Folder output untuk menyimpan semua hasil (default: 'experiment_result')"
    )
    args = parser.parse_args()

    # Path diselesaikan relatif terhadap SCRIPT_DIR
    input_path = (SCRIPT_DIR / args.input_dir).resolve()
    output_path = (SCRIPT_DIR / args.output_dir).resolve()

    if not input_path.is_dir():
        print(f"Error: Folder input '{input_path}' tidak ditemukan.")
        return
        
    # Pastikan script alat ada
    for script_path in [ROUTES_PARSER_SCRIPT, MAIN_PARSER_SCRIPT, MAIN_SOLVER_SCRIPT]:
        if not script_path.exists():
            print(f"Error: Script alat '{script_path}' tidak ditemukan. Pastikan struktur folder Anda benar.")
            return

    os.makedirs(output_path, exist_ok=True)
    print(f"Memulai Eksperimen... Hasil akan disimpan di: {output_path}")
    
    # Dapatkan daftar repositori untuk diproses
    try:
        repos_to_process = [d for d in input_path.iterdir() if d.is_dir() and d.name not in EXCLUDE_DIRS]
    except PermissionError:
        print(f"Error: Tidak dapat membaca folder input '{input_path}'. Cek perizinan.")
        return
        
    if not repos_to_process:
        print(f"Tidak ada repositori yang ditemukan di dalam '{input_path}'.")
        return

    print(f"Menemukan {len(repos_to_process)} repositori untuk diuji.")

    summary = {"success": [], "failed": []}

    for repo_dir in repos_to_process:
        repo_name = repo_dir.name
        repo_output_dir = output_path / repo_name
        os.makedirs(repo_output_dir, exist_ok=True)
        
        print(f"--- Memproses: {repo_name} ---")
        
        try:
            run_single_test(repo_dir, repo_output_dir)
            # Verifikasi sederhana apakah file hasil akhir ada
            if (repo_output_dir / "verification_result.json").exists():
                summary["success"].append(repo_name)
            else:
                summary["failed"].append(repo_name)
        except Exception as e:
            print(f"  [CRITICAL FAIL] {repo_name}: {e}")
            summary["failed"].append(repo_name)

    print("\n--- Ringkasan Eksperimen Selesai ---")
    print(f"Berhasil: {len(summary['success'])}")
    print(f"Gagal:    {len(summary['failed'])}")
    if summary["failed"]:
        print("\nRepositori yang Gagal (cek .log di dalam folder hasilnya):")
        for f in summary["failed"]:
            print(f"  - {f}")
    
    print(f"\nSemua hasil ada di: {output_path}")

if __name__ == "__main__":
    main()
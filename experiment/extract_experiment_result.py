#!/usr/bin/env python3
import json
from pathlib import Path
import datetime

def analyze_results(root_dir_path: Path) -> list:
    """
    Menganalisis semua folder di dalam direktori root, membaca 
    verification_result.json, dan mengekstrak datanya.
    HANYA menyertakan folder yang memiliki file hasil.
    """
    results_list = []
    
    if not root_dir_path.is_dir():
        print(f"Error: Direktori '{root_dir_path}' tidak ditemukan.")
        return []

    # Mengiterasi setiap item di dalam folder root_dir_path
    for repo_dir in sorted(root_dir_path.iterdir()):
        # Hanya proses jika itu adalah sebuah direktori
        if repo_dir.is_dir():
            repo_name = repo_dir.name
            result_file = repo_dir / "verification_result.json"
            
            # --- PERUBAHAN UTAMA ---
            # Periksa keberadaan file SEBELUM memproses.
            # Jika file tidak ada, abaikan folder ini dan lanjutkan ke folder berikutnya.
            if not result_file.exists():
                continue 

            # Inisialisasi data default jika terjadi error baca
            status_str = "Read Error"
            num_errors = "N/A"
            num_warnings = "N/A"
            num_suggestions = "N/A"
            
            try:
                # Buka dan baca file JSON
                with open(result_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                is_sat = data.get("is_satisfiable")
                
                # Format string status
                if is_sat is True:
                    status_str = "true (SATISFIABLE)"
                elif is_sat is False:
                    status_str = "false (UNSATISFIABLE)"
                else:
                    status_str = "Unknown"
                
                # Hitung jumlah untuk setiap kategori
                num_errors = len(data.get("errors", []))
                num_warnings = len(data.get("warnings", []))
                num_suggestions = len(data.get("suggestions", []))
            
            except json.JSONDecodeError:
                status_str = "JSON Error (Corrupt)"
            except Exception as e:
                status_str = f"Read Error: {e}"

            # Tambahkan hasil ke daftar HANYA jika file diproses
            results_list.append({
                "name": repo_name,
                "status": status_str,
                "errors": num_errors,
                "warnings": num_warnings,
                "suggestions": num_suggestions
            })
            
    return results_list

def generate_markdown_table_lines(results: list) -> list:
    """Menghasilkan tabel Markdown sebagai daftar string."""
    lines = []
    
    # Header Tabel
    lines.append("| Studi Kasus (Repository) | Status Formal (is_satisfiable) | Jumlah Errors | Jumlah Warning | Jumlah Suggestions |")
    lines.append("| :--- | :--- | :--- | :--- | :--- |")
    
    # Baris Data
    for result in results:
        lines.append(f"| `{result['name']}` | {result['status']} | {result['errors']} | {result['warnings']} | {result['suggestions']} |")
    
    return lines

def main():
    # Tentukan path ke folder hasil eksperimen Anda
    root_directory = Path("controlled_experiment_sat_unsat")
    
    # Tentukan nama file output
    output_filename = "summary_report_controlled.md"
    
    print(f"Menganalisis hasil dari: {root_directory.resolve()}\n")
    
    # 1. Analisis folder
    all_results = analyze_results(root_directory)
    
    if all_results:
        # 2. Hasilkan konten tabel
        table_lines = generate_markdown_table_lines(all_results)
        
        # 3. Cetak tabel ke konsol
        print("--- Ringkasan Hasil Analisis ---")
        for line in table_lines:
            print(line)
        
        # 4. Simpan tabel ke file .md
        try:
            with open(output_filename, 'w', encoding='utf-8') as f:
                f.write("# Ringkasan Hasil Eksperimen HelioVerify\n\n")
                f.write(f"Dibuat pada: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                for line in table_lines:
                    f.write(line + "\n")
            
            print(f"\n[SUKSES] Laporan berhasil disimpan ke file: {output_filename}")
            print("Anda sekarang dapat menyalin dari file tersebut atau mengonversinya ke PDF/Word.")
            
        except Exception as e:
            print(f"\n[ERROR] Gagal menyimpan laporan ke file: {e}")
            
    else:
        print("Tidak ada hasil yang ditemukan untuk dianalisis.")

if __name__ == "__main__":
    main()
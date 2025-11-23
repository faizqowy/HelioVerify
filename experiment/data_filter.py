import json
import os

INPUT_FILE = "scan_report.json"
OUTPUT_FILE = "filtered_repos.txt"

def main():
    if not os.path.exists(INPUT_FILE):
        print(f"❌ File '{INPUT_FILE}' not found. Run scan_repos.py first.")
        return

    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    qualified = []
    for repo in data:
        if (
            repo.get("openapi") and
            repo.get("docker_compose") and
            repo.get("dockerfiles") and
            repo.get("routes")
        ):
            repo_name = os.path.basename(repo["repo"])
            qualified.append(repo_name)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        for name in qualified:
            f.write(name + "\n")

    print(f"✅ Found {len(qualified)} repos with all attributes.")
    print(f"📄 Saved list to '{OUTPUT_FILE}'.")

if __name__ == "__main__":
    main()

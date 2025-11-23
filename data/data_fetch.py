import requests
import time
import os
from dotenv import load_dotenv

load_dotenv()

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
QUERY = 'filename:docker-compose.yml filename:openapi.yaml "FastAPI" OR "Express" in:readme'

# The number of repositories
TARGET_COUNT = 100

# Output file name
OUTPUT_FILE = "github_repositories.txt"


def search_github_repos():
    if GITHUB_TOKEN == None:
        print("❌ ERROR: Github Token Invalid")
        return

    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json",
    }

    repo_urls = set()
    page = 1

    print(f"Starting search for {TARGET_COUNT} repositories...")

    while len(repo_urls) < TARGET_COUNT:
        params = {
            "q": QUERY,
            "per_page": 100, # Max allowed per page
            "page": page,
        }

        try:
            response = requests.get("https://api.github.com/search/repositories", headers=headers, params=params)
            response.raise_for_status() 

            data = response.json()
            items = data.get("items", [])

            if not items:
                print("No more results found. Stopping search.")
                break

            for item in items:
                url = item.get("html_url")
                if url:
                    repo_urls.add(url)
                    print(f"  [{len(repo_urls)}/{TARGET_COUNT}] Found: {url}")

                if len(repo_urls) >= TARGET_COUNT:
                    break

            page += 1
            time.sleep(2)

        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                print(f"Warning: Got a 404 error for a request. This shouldn't happen for the search API.")
            elif e.response.status_code == 403:
                print("ERROR: Received a 403 Forbidden error. This is likely due to hitting the rate limit.")
                print("Check Token or wait a while before trying again.")
            else:
                print(f"An HTTP error occurred: {e}")
            break
        except requests.exceptions.RequestException as e:
            print(f"A network error occurred: {e}")
            break

    if repo_urls:
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            for url in sorted(list(repo_urls)):
                f.write(f"{url}\n")
        print(f"\n✅ Success! Saved {len(repo_urls)} repository links to {OUTPUT_FILE}")
    else:
        print("\nNo repositories were found or saved.")


if __name__ == "__main__":
    search_github_repos()
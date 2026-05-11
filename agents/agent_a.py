from github import Github
import os
import json
from dotenv import load_dotenv
from backend.llm_client import call_llama

load_dotenv()
g = Github(os.getenv("GITHUB_TOKEN"))

def get_pr_diff(repo_name: str, pr_number: int) -> str:
    """Fetch the full diff of a PR."""
    repo = g.get_repo(repo_name)
    pr = repo.get_pull(pr_number)
    diff_text = ""
    for file in pr.get_files():
        if file.patch:
            diff_text += f"\nFile: {file.filename}\n{file.patch}\n"
    return diff_text

def get_changed_files(repo_name: str, pr_number: int) -> list:
    """Return list of filenames changed in the PR."""
    repo = g.get_repo(repo_name)
    pr = repo.get_pull(pr_number)
    return [f.filename for f in pr.get_files()]

def analyze_diff(diff_text: str, developer: str, dev_profile: str = "") -> list:
    """Send diff to LLM and return a list of issue dicts."""
    prompt = f"""You are a senior code reviewer. Developer: {developer}
{f"Developer history: {dev_profile}" if dev_profile else ""}

Code changes:
{diff_text[:3000]}

Find all issues. Return ONLY a JSON array, nothing else:
[{{"file":"path/file.py","line":1,"category":"security","severity":"high","comment":"Detailed explanation","llm_certainty":0.85}}]

Categories: security, logic_error, code_smell, bad_practice, architecture_concern
Severity: critical, high, medium, low"""

    response = call_llama(prompt)
    try:
        cleaned = response.strip()

        # Remove code fences if present
        if "```" in cleaned:
            parts = cleaned.split("```")
            # Take the content inside the fences (usually the second element)
            if len(parts) >= 2:
                cleaned = parts[1]
            # Remove optional language tag like "json"
            if cleaned.startswith("json"):
                cleaned = cleaned[4:]

        # Find the JSON array boundaries
        start = cleaned.find("[")
        end = cleaned.rfind("]")
        if start >= 0 and end > start:
            # Extract only the JSON part (from first '[' to last ']' inclusive)
            json_str = cleaned[start:end + 1]
            try:
                return json.loads(json_str)
            except json.JSONDecodeError as e:
                print(f"JSON decode error: {e}")
                print(f"Attempted to parse: {json_str[:200]}...")
                return []
        else:
            print("No JSON array found in LLM response.")
            print(f"Response was: {cleaned[:300]}")
            return []
    except Exception as e:
        print(f"Parse error: {e}")
        return []

def run(repo_name: str, pr_number: int, developer: str, dev_profile: str = "") -> dict:
    diff = get_pr_diff(repo_name, pr_number)
    files = get_changed_files(repo_name, pr_number)
    issues = analyze_diff(diff, developer, dev_profile)
    return {
        "diff_issues": issues,
        "diff_text": diff,
        "changed_files": files
    }

if __name__ == "__main__":
    # Change to a real repo and PR number you can access
    result = run("Alphadriven28/Stockflow", 2, "aarush")
    print("Issues found:")
    print(json.dumps(result["diff_issues"], indent=2))

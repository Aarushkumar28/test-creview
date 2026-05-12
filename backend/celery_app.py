from celery import Celery
import os
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor

load_dotenv()

celery_app = Celery(
    "code_reviewer",
    broker=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
    backend=os.getenv("REDIS_URL", "redis://localhost:6379/0")
)

@celery_app.task
def process_pr(payload: dict):
    # Extract repo & PR info from webhook payload
    repo_name = payload["repository"]["full_name"]
    pr_number = payload["pull_request"]["number"]
    pr_author = payload["pull_request"]["user"]["login"]
    pr_title = payload["pull_request"].get("title", "")
    pr_body = payload["pull_request"].get("body", "")

    # Import agents (inside task to keep dependencies light)
    from agents.agent_a import run as run_a
    from agents.agent_b import run as run_b
    from agents.agent_c import run as run_c
    from backend.llm_layer import generate_final_review
    from backend.github_poster import post_review_comment
    from agents.agent_c import record_comments

    # Parallel execution: start C and B together, A after C (needs profile)
    with ThreadPoolExecutor() as executor:
        future_c = executor.submit(run_c, pr_author, repo_name, pr_number)
        future_b = executor.submit(run_b, f"pr_{pr_number}", pr_title, pr_body, "", repo_name)

        profile = future_c.result()   # wait for Agent C

        future_a = executor.submit(run_a, repo_name, pr_number, pr_author, profile["profile_summary"])

        result_a = future_a.result()
        result_b = future_b.result()
        print("Agent B retrieved context:", result_b["context_text"][:200])


    # Merge results
    merged = {
        "diff_issues": result_a["diff_issues"],
        "diff_text": result_a["diff_text"],
        "changed_files": result_a["changed_files"],
        "rag_context": result_b.get("context_text", ""),
        "contradiction": result_b.get("contradiction", ""),
        "dev_profile": profile["profile_summary"],
        "recurrence_weight": profile["recurrence_weight"]
    }

    # Final review from LLM
    final_comments = generate_final_review(merged)

    # Post the review to GitHub PR
    post_review_comment(repo_name, pr_number, final_comments)

    # Save developer feedback for future profiling
    record_comments(pr_author, repo_name, pr_number, final_comments)

    print(f"✅ PR #{pr_number} review complete. {len(final_comments)} findings posted.")
    return {"status": "complete", "pr": pr_number}

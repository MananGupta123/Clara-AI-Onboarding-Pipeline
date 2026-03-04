"""Simple task tracker for account onboarding progress."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

ROOT_DIR = Path(__file__).resolve().parents[1]
TASKS_FILE = ROOT_DIR / "tasks.json"

TaskStatus = Literal["pending", "in_progress", "completed", "blocked"]


def load_tasks() -> dict[str, Any]:
    """Load tasks from tasks.json."""
    if not TASKS_FILE.exists():
        return {"tasks": [], "updated_at": None}
    with open(TASKS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_tasks(tasks_data: dict[str, Any]) -> None:
    """Save tasks to tasks.json."""
    tasks_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    with open(TASKS_FILE, "w", encoding="utf-8") as f:
        json.dump(tasks_data, f, indent=2, ensure_ascii=False)


def create_task(
    account_id: str,
    title: str,
    description: str | None = None,
    status: TaskStatus = "pending",
    assigned_to: str | None = None,
) -> dict[str, Any]:
    """Create a new task."""
    tasks_data = load_tasks()

    task = {
        "id": f"task-{len(tasks_data['tasks']) + 1}",
        "account_id": account_id,
        "title": title,
        "description": description,
        "status": status,
        "assigned_to": assigned_to,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "completed_at": None,
    }

    tasks_data["tasks"].append(task)
    save_tasks(tasks_data)
    return task


def update_task_status(
    task_id: str,
    status: TaskStatus,
    notes: str | None = None,
) -> dict[str, Any] | None:
    """Update a task's status."""
    tasks_data = load_tasks()

    for task in tasks_data["tasks"]:
        if task["id"] == task_id:
            task["status"] = status
            task["updated_at"] = datetime.now(timezone.utc).isoformat()
            if status == "completed":
                task["completed_at"] = datetime.now(timezone.utc).isoformat()
            if notes:
                task.setdefault("notes", []).append({
                    "added_at": datetime.now(timezone.utc).isoformat(),
                    "content": notes,
                })
            save_tasks(tasks_data)
            return task

    return None


def get_tasks_for_account(account_id: str) -> list[dict[str, Any]]:
    """Get all tasks for a specific account."""
    tasks_data = load_tasks()
    return [task for task in tasks_data["tasks"] if task["account_id"] == account_id]


def track_demo_processing(account_id: str, company_name: str) -> str:
    """Create a task for demo call processing."""
    task = create_task(
        account_id=account_id,
        title=f"Process demo call for {company_name}",
        description=f"Pipeline A: Extract account memo (v1) and generate agent spec from demo call transcript.",
        status="in_progress",
    )
    return task["id"]


def track_onboarding_processing(account_id: str, company_name: str) -> str:
    """Create a task for onboarding processing."""
    task = create_task(
        account_id=account_id,
        title=f"Process onboarding for {company_name}",
        description=f"Pipeline B: Merge onboarding updates into v2 and generate changelog.",
        status="in_progress",
    )
    return task["id"]


def mark_demo_complete(task_id: str, outputs: dict[str, Any]) -> None:
    """Mark demo processing task as complete."""
    update_task_status(
        task_id,
        "completed",
        notes=f"v1 outputs generated: {outputs.get('memo_path')}, {outputs.get('agent_spec_path')}",
    )


def mark_onboarding_complete(task_id: str, outputs: dict[str, Any]) -> None:
    """Mark onboarding processing task as complete."""
    update_task_status(
        task_id,
        "completed",
        notes=f"v2 outputs generated: {outputs.get('memo_path')}, changelog with {outputs.get('changes', 0)} changes",
    )


def get_summary_stats() -> dict[str, Any]:
    """Get summary statistics of all tasks."""
    tasks_data = load_tasks()
    tasks = tasks_data["tasks"]

    return {
        "total_tasks": len(tasks),
        "pending": len([t for t in tasks if t["status"] == "pending"]),
        "in_progress": len([t for t in tasks if t["status"] == "in_progress"]),
        "completed": len([t for t in tasks if t["status"] == "completed"]),
        "blocked": len([t for t in tasks if t["status"] == "blocked"]),
        "accounts_processed": len(set(t["account_id"] for t in tasks if t["status"] == "completed")),
    }


if __name__ == "__main__":
    # Demo usage
    import sys

    if len(sys.argv) < 2:
        print("Usage:")
        print("  python task_tracker.py list                      - Show all tasks")
        print("  python task_tracker.py stats                     - Show summary stats")
        print("  python task_tracker.py create <account_id> <title> - Create a task")
        sys.exit(1)

    command = sys.argv[1]

    if command == "list":
        tasks_data = load_tasks()
        print(json.dumps(tasks_data, indent=2))

    elif command == "stats":
        stats = get_summary_stats()
        print(json.dumps(stats, indent=2))

    elif command == "create" and len(sys.argv) >= 4:
        account_id = sys.argv[2]
        title = sys.argv[3]
        task = create_task(account_id, title)
        print(f"Created task: {task['id']}")

    else:
        print("Invalid command")
        sys.exit(1)

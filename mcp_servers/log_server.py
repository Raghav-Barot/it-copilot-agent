from collections import Counter
from pathlib import Path
from fastmcp import FastMCP

BASE_DIR = Path(__file__).resolve().parent.parent
LOG_FILE = BASE_DIR / "data" / "logs" / "app.log"

mcp = FastMCP("IT-Log-Monitor")


def _load_lines() -> list[str]:
    if not LOG_FILE.exists():
        return []
    return [line.strip() for line in LOG_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]


@mcp.tool()
def read_recent_logs(limit: int = 30) -> str:
    """Return the most recent log lines from the application log file."""
    lines = _load_lines()
    if not lines:
        return "No log entries found."
    return "\n".join(lines[-limit:])


@mcp.tool()
def filter_errors_by_service(service: str = "", level: str = "ERROR") -> str:
    """Filter log entries by minimum severity ('WARN', 'ERROR', 'CRITICAL') and optional service name."""
    severity_rank = {"INFO": 1, "WARN": 2, "ERROR": 3, "CRITICAL": 4}
    min_rank = severity_rank.get(level.upper(), 3)

    matched = []
    for line in _load_lines():
        parts = [p.strip() for p in line.split("|", 3)]
        if len(parts) < 4:
            continue
        _, log_level, log_service, _ = parts
        if severity_rank.get(log_level, 0) < min_rank:
            continue
        if service and service.lower() not in log_service.lower():
            continue
        matched.append(line)

    if not matched:
        return f"No logs matched (service='{service or 'ALL'}', min_level='{level.upper()}')."
    return "\n".join(matched)


@mcp.tool()
def get_log_summary() -> dict:
    """Return total log count, severity counts, and error counts grouped by service."""
    lines = _load_lines()
    level_counts = Counter()
    errors_by_service = Counter()

    for line in lines:
        parts = [p.strip() for p in line.split("|", 3)]
        if len(parts) < 4:
            continue
        _, log_level, log_service, _ = parts
        level_counts[log_level] += 1
        if log_level in ("ERROR", "CRITICAL"):
            errors_by_service[log_service] += 1

    return {
        "total_lines": len(lines),
        "by_level": dict(level_counts),
        "errors_by_service": dict(errors_by_service),
    }


if __name__ == "__main__":
    mcp.run()

"""Runbooks are plain text. Lines that start with "- [ ]" become steps to check off in an incident."""

import re

STEP_PATTERN = re.compile(r"^\s*[-*] \[[ xX]?\]\s+(\S.*?)\s*$", re.MULTILINE)


def steps_of(runbook: str | None) -> list[str]:
    return list(dict.fromkeys(STEP_PATTERN.findall(runbook or "")))

"""Stable, JSON-serializable gate evidence."""
from dataclasses import dataclass, field, asdict

CODES = {"PASS": 0, "FAIL": 1, "ENV_ERROR": 2, "NOT_RUN": 3}


@dataclass
class Result:
    gate: str
    status: str
    messages: list = field(default_factory=list)
    evidence: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.status not in CODES:
            raise ValueError("unknown result status")
        if self.status == "PASS" and not self.evidence:
            self.status = "NOT_RUN"
            self.messages.append("PASS requires evidence")

    @property
    def code(self):
        return CODES[self.status]

    def to_dict(self):
        return dict(asdict(self), exit_code=self.code)


def aggregate(results, required):
    """Require one evidenced result for each required gate; never infer success."""
    results = list(results)
    names = [r.gate for r in results]
    missing = sorted(set(required) - set(names))
    if not required or missing or len(names) != len(set(names)):
        return Result("aggregate", "NOT_RUN", ["missing or duplicate gates", *missing])
    if any(r.status == "ENV_ERROR" for r in results):
        status = "ENV_ERROR"
    elif any(r.status == "FAIL" for r in results):
        status = "FAIL"
    elif any(r.status != "PASS" or not r.evidence for r in results):
        status = "NOT_RUN"
    else:
        status = "PASS"
    return Result("aggregate", status, evidence={"results": [r.to_dict() for r in results]})

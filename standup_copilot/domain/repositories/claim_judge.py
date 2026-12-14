"""The judge abstraction: a model that labels claims against their evidence."""
from abc import ABC, abstractmethod

from standup_copilot.domain.entities.judge import JudgeItem, JudgeVerdict


class ClaimJudge(ABC):
    @abstractmethod
    def judge(self, item: JudgeItem) -> JudgeVerdict:
        """One verdict per item; raises on a model failure (the caller decides)."""

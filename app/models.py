from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Project:
    id: Optional[int] = None
    title: str = ""
    description: str = ""
    budget_min: int = 0
    budget_max: int = 0
    budget_type: str = "fixed"
    client_rating: float = 0.0
    client_reviews: int = 0
    proposals_count: int = 0
    category: str = ""
    skills: str = ""
    deadline: Optional[str] = None
    posted_at: Optional[str] = None
    url: str = ""
    status: str = "new"
    score: int = 0
    priority: str = ""
    applied_at: Optional[str] = None
    notes: str = ""
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    # 新フィールド
    ai_score: int = 0          # AI活用可能性スコア (0-100)
    win_probability: int = 0   # 推定受注確率 (%)
    estimated_hours: str = ""  # 推定作業時間
    difficulty: str = ""       # 推定難易度

    @property
    def budget_display(self) -> str:
        if self.budget_type == "hourly":
            return f"{self.budget_min:,}〜{self.budget_max:,}円/時"
        if self.budget_max > 0:
            return f"{self.budget_min:,}〜{self.budget_max:,}円"
        return f"{self.budget_min:,}円〜"

    @property
    def skills_list(self) -> list[str]:
        return [s.strip() for s in self.skills.split(",") if s.strip()]


@dataclass
class Draft:
    id: Optional[int] = None
    project_id: int = 0
    content: str = ""
    version: int = 1
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

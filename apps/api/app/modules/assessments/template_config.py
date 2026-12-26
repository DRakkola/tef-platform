"""Server-owned objective blueprints. No author-supplied item lists."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .enums import CEFRLevel, QuestionResponseType
from .tef_sections import TefSection

Count = Annotated[int, Field(strict=True, ge=1, le=80)]
SkillCode = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^\S+$")]


class Cell(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    section: Literal["CE", "CO"]
    count: Count
    level: CEFRLevel | None = None
    difficulty: int | None = Field(None, strict=True, ge=1, le=5)
    category: TefSection | None = None
    response: QuestionResponseType = QuestionResponseType.SINGLE_CHOICE

    @model_validator(mode="after")
    def category_matches(self) -> Self:
        if self.category and self.category[:2] != self.section:
            raise ValueError("La catégorie doit correspondre à la section.")
        if self.response in (
            QuestionResponseType.LONG_TEXT,
            QuestionResponseType.SPOKEN_RESPONSE,
            QuestionResponseType.INTERACTION,
        ):
            raise ValueError("Une réponse objective est requise.")
        return self


class TemplateConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Literal["TEST_TEMPLATE", "SIMULATION_SECTION_CONFIG"] = "TEST_TEMPLATE"
    cells: list[Cell] = Field(min_length=1, max_length=80)
    skills: dict[SkillCode, Count] = Field(default_factory=dict, max_length=80)

    @property
    def count(self):
        return sum(c.count for c in self.cells)

    @property
    def sections(self):
        return sorted({c.section for c in self.cells})

    @model_validator(mode="after")
    def validate_distribution(self) -> Self:
        if self.count > 80 or any(n > self.count for n in self.skills.values()):
            raise ValueError("Vérifiez le total (80 maximum) et la couverture des compétences.")
        if self.kind == "SIMULATION_SECTION_CONFIG" and (
            self.count != 40
            or len(self.sections) != 1
            or any(c.response != QuestionResponseType.SINGLE_CHOICE for c in self.cells)
        ):
            raise ValueError(
                "Une simulation exige une section complète de 40 questions à choix unique."
            )
        return self

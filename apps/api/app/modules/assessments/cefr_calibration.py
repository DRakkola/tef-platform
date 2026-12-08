"""Reviewed internal assessment calibration, pinned to a published form."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.assessments.enums import CEFRLevel, ScoringStatus


class ModalityCalibration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_ids: list[str] = Field(min_length=1, max_length=200)
    thresholds: dict[CEFRLevel, float] = Field(min_length=2)

    @model_validator(mode="after")
    def validate_thresholds(self):
        values = [self.thresholds[band] for band in CEFRLevel if band in self.thresholds]
        if values[0] != 0 or any(not 0 <= value <= 100 for value in values):
            raise ValueError("Calibration thresholds must start at zero and use percentages")
        if values != sorted(set(values)):
            raise ValueError("Calibration thresholds must increase by band")
        if len(self.question_ids) != len(set(self.question_ids)):
            raise ValueError("A question may appear only once in a calibration")
        return self


class AssessmentCalibration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(min_length=1, max_length=64)
    modalities: dict[Literal["reading", "listening"], ModalityCalibration] = Field(min_length=1)


def calibrated_modalities(version, evaluated_answers):
    if version is None or not version.cefr_calibration:
        return {}
    calibration = AssessmentCalibration.model_validate(version.cefr_calibration)
    points = {
        str(question["id"]): float(question["points"])
        for section in version.sections_snapshot
        for question in section["questions"]
    }
    answers = {
        str(answer.question_id): answer.points_awarded
        for answer in evaluated_answers
        if answer.scoring_status
        in (ScoringStatus.CORRECT.value, ScoringStatus.INCORRECT.value, ScoringStatus.PARTIAL.value)
        and answer.points_awarded is not None
    }
    results = {}
    for modality, config in calibration.modalities.items():
        if (
            not set(config.question_ids) <= answers.keys()
            or not set(config.question_ids) <= points.keys()
        ):
            continue
        maximum = sum(points[key] for key in config.question_ids)
        if maximum <= 0:
            continue
        accuracy = max(
            0.0, min(100.0, 100 * sum(answers[key] for key in config.question_ids) / maximum)
        )
        band = next(
            band
            for band in reversed(list(CEFRLevel))
            if config.thresholds.get(band, 101) <= accuracy
        )
        results[modality] = {
            "band": band.value,
            "accuracy": round(accuracy, 1),
            "calculation_version": calibration.version,
        }
    return results

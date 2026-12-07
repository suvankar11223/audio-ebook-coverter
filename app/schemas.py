from pydantic import BaseModel, Field, ConfigDict


class InputModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False)


class ProjectSettings(InputModel):
    title: str = Field(min_length=1, max_length=240)
    category: str = Field(default="lecture", max_length=60)
    style: str = Field(default="clear", max_length=60)
    template: str = Field(default="classic", max_length=60)


class SegmentInput(InputModel):
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(gt=0)
    text: str = Field(min_length=1, max_length=12000)


class SegmentEdit(InputModel):
    text: str = Field(min_length=1, max_length=12000)


class SegmentBatch(BaseModel):
    segments: list[SegmentInput] = Field(min_length=1, max_length=2000)


class ChapterInput(InputModel):
    title: str = Field(min_length=1, max_length=240)


class BlockInput(InputModel):
    text: str = Field(min_length=1, max_length=30000)
    source_segment_ids: list[str] = Field(min_length=1)


class KnowledgeInput(InputModel):
    kind: str = Field(min_length=1, max_length=40)
    content: str = Field(min_length=1, max_length=12000)
    source_segment_ids: list[str] = Field(min_length=1)


class SourceSelection(BaseModel):
    source_segment_ids: list[str] = Field(min_length=1, max_length=60)


class DraftSelection(BaseModel):
    knowledge_unit_ids: list[str] = Field(min_length=1, max_length=15)

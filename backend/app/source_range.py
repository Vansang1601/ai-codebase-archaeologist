from fastapi import HTTPException
from pydantic import BaseModel, Field


class SourceRange(BaseModel):
    path: str = Field(min_length=1, max_length=1000)
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    selected_text: str | None = Field(default=None, min_length=1, max_length=32000)
    start_column: int | None = Field(default=None, ge=0)
    end_column: int | None = Field(default=None, ge=0)

    def excerpt(self, content: str) -> list[str]:
        """Columns count Unicode code points, zero-based, end exclusive."""
        rows = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        if not 1 <= self.line_start <= self.line_end <= len(rows) or self.line_end-self.line_start >= 200:
            raise HTTPException(422, "Invalid selection range")
        rows = rows[self.line_start-1:self.line_end]
        a, b = self.start_column, self.end_column
        if a is None and b is None and self.selected_text is None:
            return rows
        if a is None or b is None or a > len(rows[0]) or b > len(rows[-1]):
            raise HTTPException(422, "Invalid selection columns")
        rows[-1] = rows[-1][:b]
        rows[0] = rows[0][a:]
        if not self.selected_text or not self.selected_text.strip() or "\n".join(rows) != self.selected_text:
            raise HTTPException(422, "Selection does not match source version")
        return rows

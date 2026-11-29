"""Case study card (spec §4.6). Field descriptions are also what the extraction model reads.

Service categories were removed (2026-11-28); a card names the practice departments it belongs to instead, chosen
from the department list (mapped to ids by code; Practice can change them). Matching doesn't use departments.
"""

from pydantic import BaseModel, Field

D = Field


class CaseStudyCard(BaseModel):
    title: str = D(description="Short title of the engagement, ≤ 15 words", json_schema_extra={"maxLength": 160})
    client_display_name: str | None = D(default=None, description="The client as named, or as described when anonymised "
                                                                  "(e.g. 'Large Indian private bank')")
    client_confidential: bool = D(default=False, description="true when the document says the client must not be named "
                                                             "or names it only generically")
    industry: str | None = D(default=None, description="Client industry, e.g. Public sector, Banking, Healthcare, "
                                                        "derived from the client")
    region: str | None = D(default=None, description="Region, e.g. Middle East, South Asia, North America")
    country: str | None = None
    practice_departments: list[str] = D(default_factory=list, description="1–3 names from the department list below "
                                                                          "that delivered this work",
                                        json_schema_extra={"maxItems": 3})
    technologies: list[str] = D(default_factory=list, description="Platforms, products and technologies used",
                                json_schema_extra={"maxItems": 15})
    scope_summary: str = D(description="What was delivered, ≤ 120 words", json_schema_extra={"maxLength": 900})
    scale: dict[str, str] = D(default_factory=dict, description="Scale indicators as written, e.g. {'users': '25,000', "
                                                                "'servers': '1,200', 'applications': '40'}")
    team_size: int | None = None
    duration_months: int | None = None
    year: int | None = D(default=None, description="Year the engagement went live or was completed")
    outcomes: list[str] = D(default_factory=list, description="Results and benefits as stated, each ≤ 25 words",
                            json_schema_extra={"maxItems": 8})
    multiple_case_studies_detected: bool = D(default=False, description="true when the file describes two or more "
                                                                        "separate engagements")

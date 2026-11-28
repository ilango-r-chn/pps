"""Overview (spec §4.2). Field descriptions are also what the extraction model reads.

The Overview section also backs the Evaluation and Timelines screens (screens ≠ extraction sections).
Service delivery locations and remote/offshore delivery are Q&A common questions (spec §8.3), not fields here."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.extraction.common import Cited, ItemBase, slug

D = Field  # short alias


class Client(BaseModel):
    name: Cited[str] = D(default_factory=Cited, description="Client organisation name")
    authority: Cited[str] = D(default_factory=Cited, description="Issuing department or authority")
    industry: Cited[str] = D(default_factory=Cited, description="Client industry, e.g. Public sector, Banking")
    country: Cited[str] = D(default_factory=Cited, description="Client country")


KeyDateType = Literal["issue_date", "clarification_deadline", "pre_bid_meeting", "submission_deadline",
                      "technical_presentation", "commercial_opening", "bid_validity", "expected_award",
                      "contract_start", "other"]


class KeyDate(ItemBase):
    KEY_PREFIX = "key_date"

    type: KeyDateType = D(description="Kind of event; use other for any other dated event")
    label: str = D(description="The event as written in the RFP")
    date: str | None = D(default=None, description="ISO 8601 date or datetime (2026-12-15 or 2026-12-15T15:00+05:30); "
                                                   "null when not an absolute date")
    raw_text: str = D(description="Original wording of the date, e.g. '45 days from LoI', '15.12.2026 at 15:00 hrs'")

    @classmethod
    def key_of(cls, data: dict[str, Any]) -> str:
        t = data.get("type") or "other"
        return f"key_date:{t}" if t != "other" else f"key_date:other:{slug(data.get('label'))}"


class PocDemo(BaseModel):
    required: Cited[bool] = D(default_factory=Cited, description="Must bidders give a proof of concept (POC), product "
                                                               "demonstration or technical presentation as part of "
                                                               "the evaluation?")
    details: Cited[str] = D(default_factory=Cited, description="What must be shown, when and where, and whether it is "
                                                              "scored (marks), briefly")


class BidSecurity(BaseModel):
    emd_amount: Cited[str] = D(default_factory=Cited, description="EMD / bid security amount with currency as written")
    emd_form: Cited[str] = D(default_factory=Cited, description="Accepted instruments, e.g. bank guarantee, DD, FDR")
    emd_exemption: Cited[str] = D(default_factory=Cited, description="Exemption, e.g. for MSMEs or start-ups")
    performance_guarantee: Cited[str] = D(default_factory=Cited, description="Performance bank guarantee / security: "
                                                                             "percentage or amount")
    performance_guarantee_validity: Cited[str] = D(default_factory=Cited, description="Validity period of the "
                                                                                      "performance guarantee")


class EvaluationCriterion(ItemBase):
    KEY_PREFIX, KEY_FIELDS = "eval", ("name",)

    name: str = D(description="Technical evaluation criterion")
    max_marks: float | None = D(default=None, description="Maximum marks for this criterion")
    description: str | None = D(default=None, description="How it is scored, briefly")


class Evaluation(BaseModel):
    method: Cited[str] = D(default_factory=Cited, description="Selection method as written, e.g. QCBS, L1, QBS")
    technical_weight: Cited[float] = D(default_factory=Cited, description="Technical weightage in percent (0–100)")
    commercial_weight: Cited[float] = D(default_factory=Cited, description="Commercial/financial weightage in percent")
    total_marks: Cited[float] = D(default_factory=Cited, description="Maximum technical score the evaluation is out "
                                                                    "of, e.g. 100 or 1000")
    min_technical_score: Cited[float] = D(default_factory=Cited, description="Minimum qualifying (cut-off) technical "
                                                                            "score, in the same marks as total_marks")
    criteria: list[EvaluationCriterion] = []


class Phase(BaseModel):
    name: str
    duration_value: float | None = None
    duration_unit: Literal["days", "weeks", "months", "years"] | None = None
    description: str | None = None


class Timeline(BaseModel):
    duration_value: Cited[float] = D(default_factory=Cited, description="Total duration number")
    duration_unit: Cited[Literal["days", "weeks", "months", "years"]] = D(default_factory=Cited)
    start_trigger: Cited[str] = D(default_factory=Cited, description="What starts the clock, e.g. 'signing of "
                                                                    "contract', 'go-live'")
    phases: list[Phase] = []
    extension_options: Cited[str] = D(default_factory=Cited, description="Extension options (O&M only)")


class Milestone(ItemBase):
    KEY_PREFIX, KEY_FIELDS = "milestone", ("phase", "name")

    name: str
    phase: Literal["implementation", "om", "other"]
    due: str | None = D(default=None, description="Absolute or relative due time, e.g. 'T0 + 12 weeks'")
    deliverables: list[str] = []


class MandatoryRole(ItemBase):          # also covers "key personnel" and "minimum team"
    KEY_PREFIX, KEY_FIELDS = "role", ("title",)

    title: str = D(description="Role title as written")
    count: int | None = None
    mandatory: bool = True
    deployment: Literal["onsite", "offsite", "hybrid"] | None = None
    min_experience_years: float | None = None
    qualifications: list[str] = []
    certifications: list[str] = []
    phase: Literal["implementation", "om", "both"] | None = None


class Overview(BaseModel):
    client: Client = D(default_factory=Client)
    key_dates: list[KeyDate] = []
    submission_mode: Cited[str] = D(default_factory=Cited, description="How bids are submitted, e.g. 'online on the "
                                                                      "e-procurement portal; original EMD by hand'")
    bid_security: BidSecurity = D(default_factory=BidSecurity)
    evaluation: Evaluation = D(default_factory=Evaluation)
    poc_demo: PocDemo = D(default_factory=PocDemo)
    implementation_timeline: Timeline = D(default_factory=Timeline)
    om_timeline: Timeline = D(default_factory=Timeline)
    milestones: list[Milestone] = []
    mandatory_roles: list[MandatoryRole] = []
    service_categories: list[str] = D(default_factory=list, description="Names from the given service category list")

"""Extraction groups (spec §7.1): small, focused calls that each fill some top-level fields of one section.

Each group says which fields it fills, how to find the context (hint queries, heading keywords, first pages,
tables only, document-kind boosts — kind is a boost, never a filter) and what to tell the model.
"""

from dataclasses import dataclass, field

from pydantic import BaseModel

from app.schemas.extraction.overview import Overview
from app.schemas.extraction.sections import Eligibility, Penalties, Pricing, Requirements, ServiceLevels

SECTION_MODELS: dict[str, type[BaseModel]] = {
    "overview": Overview, "requirements": Requirements, "eligibility": Eligibility,
    "pricing": Pricing, "penalties": Penalties, "slas": ServiceLevels,
}
SECTION_ORDER = ("overview", "requirements", "eligibility", "pricing", "penalties", "slas")
SECTION_STEP = {s: f"extract_{s}" for s in SECTION_ORDER}


@dataclass(frozen=True)
class Group:
    id: str
    section: str
    fields: tuple[str, ...]
    task: str                                   # what to extract, in plain words (goes into the prompt)
    queries: tuple[str, ...]                    # hybrid-search hint queries; the first is the rerank query
    headings: tuple[str, ...] = ()              # heading keywords (case-insensitive substring)
    first_pages: bool = False                   # include the first pages of each main document
    tables_only: bool = False
    boost_kinds: tuple[str, ...] = ()
    notes: tuple[str, ...] = field(default_factory=tuple)   # extra rules for this group


G = Group
GROUPS: tuple[Group, ...] = (
    # ------------------------------------------------------------------ Overview
    G("O1", "overview", ("client", "key_dates", "submission_mode"),
      "the client and issuing authority, every dated event of the bidding process, and the mode of bid submission",
      ("key dates schedule of bidding process", "last date and time for submission of bids", "pre-bid meeting date",
       "bid validity period", "mode of submission online portal", "name of the client department issuing the tender"),
      ("notice inviting tender", "fact sheet", "data sheet", "bid data sheet", "schedule", "important dates",
       "calendar", "submission of bids", "invitation"), first_pages=True,
      notes=("List every dated event you find, including dates an addendum changes; code decides which applies.",
             "Use type=other only for dated events that fit none of the listed types.")),
    G("O3", "overview", ("implementation_timeline", "om_timeline"),
      "the implementation timeline and the operations & maintenance (O&M) timeline: total duration, what starts "
      "the clock, phases, and O&M extension options",
      ("project timeline and duration of contract", "operations and maintenance period after go-live",
       "implementation schedule phases", "contract period extension"),
      ("timeline", "project schedule", "duration", "contract period")),
    G("O9", "overview", ("milestones",),
      "the project milestones: name, phase, due time (absolute or relative such as 'T1 + 6 months') and the main "
      "deliverables of each",
      ("milestones and deliverables", "project timelines T0 T1", "implementation schedule"),
      ("timeline", "deliverables", "milestone", "project schedule"),
      notes=("List at most the 3 main deliverables per milestone; one citation per milestone is enough.",)),
    G("O4", "overview", ("mandatory_roles",),
      "the mandatory roles, key personnel and minimum team the bidder must deploy",
      ("key personnel", "minimum team composition", "resource deployment onsite", "qualifications experience "
       "certification of team members"),
      ("team", "manpower", "key personnel", "resource", "staff")),
    G("O5", "overview", ("service_categories",),
      "which service categories the scope belongs to", ("scope of work", "scope of services", "objectives of the "
                                                        "project"),
      ("scope of work", "scope of services", "objective"), first_pages=True,
      notes=("service_categories: choose the 1–4 names from the service category list below that best describe "
             "the main scope (sub-categories only when clearly central); never more than 4.",)),
    G("O6", "overview", ("bid_security",),
      "the Earnest Money Deposit (EMD / bid security) and the performance bank guarantee (performance security)",
      ("earnest money deposit EMD amount bid security", "EMD exemption MSME", "performance bank guarantee "
       "performance security percentage validity"),
      ("earnest money", "emd", "bid security", "performance security", "performance bank guarantee")),
    G("O7", "overview", ("evaluation", "poc_demo"),
      "the bid evaluation methodology: selection method, technical and commercial weightage, total technical marks, "
      "minimum qualifying (cut-off) technical score, the technical evaluation criteria with their marks, and "
      "whether a proof of concept (POC), demo or technical presentation is required",
      ("evaluation criteria and methodology", "QCBS quality and cost based selection weightage", "technical score "
       "marking scheme", "minimum qualifying technical score", "proof of concept POC demonstration technical "
       "presentation"),
      ("evaluation", "marking", "technical evaluation", "selection", "presentation", "proof of concept", "demo"),
      notes=("poc_demo.required: true only when the RFP asks bidders for a POC, demo or presentation; false when it "
             "says none is required; otherwise leave it out.",)),
    # ------------------------------------------------------------------ Scope
    G("R1", "requirements", ("summary", "items", "out_of_scope", "industry", "region"),
      "a scope summary, the in-scope items (one self-contained requirement each, 5–25 items) and the "
      "out-of-scope items / exclusions",
      ("scope of work of the bidder", "scope of services", "responsibilities of the system integrator",
       "out of scope exclusions not in the scope of the bidder"),
      ("scope of work", "scope of services", "technical requirements", "functional requirements", "exclusions"),
      notes=("Mark must_have = true only when the RFP says the item is mandatory.",
             "service_category: choose only names from the service category list below.")),
    # ------------------------------------------------------------------ Eligibility
    G("E1", "eligibility", ("criteria", "consortium_allowed", "consortium_conditions"),
      "the eligibility and pre-qualification criteria for bidders, and whether a consortium is allowed",
      ("eligibility criteria pre-qualification", "average annual turnover of the bidder", "experience of similar "
       "projects", "certification CMMI ISO", "consortium joint venture allowed"),
      ("eligibility", "pre-qualification", "pq criteria", "qualification criteria", "consortium")),
    # ------------------------------------------------------------------ Pricing
    G("P1", "pricing", ("rate_cards_requested", "rate_card_items"),
      "whether rate cards are requested, and each role or item the bidder must quote a rate for",
      ("rate card", "man-month rate unit rates", "manpower cost"), ("rate", "manpower cost", "bill of quantity",
                                                                      "boq", "price schedule"),
      boost_kinds=("pricing", "annexure")),
    G("P2", "pricing", ("payment_milestones",),
      "the payment milestones: each payment with its trigger, percentage, phase and timing",
      ("payment terms schedule", "percentage of contract value payable on", "payment milestones"),
      ("payment", "terms of payment"),
      notes=("Only payments the client makes to the bidder. Performance security, bank guarantees, EMD and "
             "penalties are not payment milestones.",
             "When payment is periodic (e.g. monthly or per transaction) rather than by milestone, return one item "
             "describing it, with percentage null.")),
    G("P4", "pricing", ("commercial_terms",),
      "the commercial terms: currency, price validity, taxes, price escalation and payment terms",
      ("bid currency", "price validity", "taxes GST duties", "price escalation variation", "payment terms"),
      ("commercial", "price", "taxes", "payment")),
    # ------------------------------------------------------------------ Penalties
    G("L1", "penalties", ("items", "overall_cap", "termination_threshold"),
      "every penalty: liquidated damages for delay, SLA credits/deductions and other penalties, with the overall "
      "cap and any termination threshold",
      ("liquidated damages for delay", "penalty for delay in go-live", "SLA penalty deduction", "maximum penalty "
       "cap percentage", "termination if penalty exceeds"),
      ("liquidated damages", "penalty", "penalties", "sla parameters", "service level"),
      notes=("Include each penalty or deduction listed in SLA tables as a sla_credit item (one per SLA parameter, "
             "with its amount as written).",
             "phase: delays before or at go-live are implementation; SLA deductions during operations are om.")),
    # ------------------------------------------------------------------ SLAs
    G("S1", "slas", ("service_levels", "support_coverage", "reporting"),
      "the service levels (metric, priority, target, window, linked penalty), the support hours per service, and "
      "how SLA performance is reported",
      ("service level agreement parameters", "availability uptime target", "response time resolution time severity",
       "support hours 24x7", "SLA reporting"),
      ("sla", "service level", "performance standard", "support"),
      notes=("List every SLA parameter row in the SLA tables (implementation and O&M), each with its own target.",
             "support_coverage: the hours of support or operation per service (e.g. TMC operations 24x7).")),
)
# P3 (pricing templates) is table selection, not field extraction: see extraction/templates.py.

GROUP_LABELS = {
    "O1": "client, key dates and submission", "O3": "timelines", "O9": "milestones",
    "O4": "mandatory roles", "O5": "service categories", "O6": "EMD and performance guarantee",
    "O7": "evaluation and POC/demo", "R1": "scope items and exclusions",
    "E1": "eligibility criteria", "P1": "rate cards", "P2": "payment milestones", "P3": "pricing templates",
    "P4": "commercial terms", "L1": "penalties", "S1": "service levels and support hours",
}

GROUPS_BY_SECTION: dict[str, list[Group]] = {s: [g for g in GROUPS if g.section == s] for s in SECTION_ORDER}

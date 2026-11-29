"""Permission matrix (spec §2.2), held as data.

Every check in the API goes through `require(...)` (auth/deps.py), and the UI reads the same
data from `GET /me` to hide actions the user can't perform.
"""

from enum import StrEnum


class Role(StrEnum):
    BID_TEAM = "bid_team"
    DELIVERY = "delivery"
    PRACTICE = "practice"


class Permission(StrEnum):
    VIEW = "view"                                        # proposals, all tabs, documents, search
    PROPOSAL_MANAGE = "proposal.manage"                  # create/archive; upload/remove/re-classify; reprocess; assign departments
    OVERVIEW_EDIT_COMMERCIAL = "overview.edit_commercial"  # client, key dates, submission, POC/demo, bid security, evaluation, score estimates
    OVERVIEW_EDIT_DELIVERY = "overview.edit_delivery"    # timelines, milestones, roles
    PRICING_EDIT = "pricing.edit"                        # edit/confirm Pricing; export pricing
    QA_CONTRIBUTE = "qa.contribute"                      # add manual questions, AI suggestions, accept/reject
    QA_ANSWER = "qa.answer"                              # edit/regenerate/review answers (scoped by owner role)
    QA_EXPORT = "qa.export"
    REQUIREMENTS_EDIT = "requirements.edit"              # Scope screen: summary, scope items, out of scope
    ELIGIBILITY_EDIT = "eligibility.edit"
    PENALTIES_EDIT = "penalties.edit"                    # LDs, SLA credits, caps
    SLAS_EDIT = "slas.edit"                              # service levels, support coverage
    MATCHES_MANAGE = "matches.manage"                    # map/dismiss; re-run matching
    KC_ADD = "kc.add"                                    # add; edit/delete own
    KC_MANAGE_ANY = "kc.manage_any"
    SETUP_COMMON_QUESTIONS = "setup.common_questions"
    SETUP_DEPARTMENTS = "setup.departments"            # practice and delivery departments
    SETUP_USERS = "setup.users"                        # users: name, email, department, role
    LIBRARY_MANAGE = "library.manage"                    # upload, edit cards, archive, resolve versions
    LIBRARY_VIEW = "library.view"
    AI_MODELS_VIEW = "ai_models.view"
    DEV_TOOLS = "dev.tools"                              # dev-only helpers (dummy job)


_ALL = frozenset(Role)
B, D, P = Role.BID_TEAM, Role.DELIVERY, Role.PRACTICE

MATRIX: dict[Permission, frozenset[Role]] = {
    Permission.VIEW: _ALL,
    Permission.PROPOSAL_MANAGE: frozenset({B}),
    Permission.OVERVIEW_EDIT_COMMERCIAL: frozenset({B}),
    Permission.OVERVIEW_EDIT_DELIVERY: frozenset({B, D}),
    Permission.PRICING_EDIT: frozenset({B}),
    Permission.QA_CONTRIBUTE: _ALL,
    Permission.QA_ANSWER: _ALL,  # further scoped by QA_ANSWER_SCOPE
    Permission.QA_EXPORT: _ALL,
    Permission.REQUIREMENTS_EDIT: frozenset({B, D}),
    Permission.ELIGIBILITY_EDIT: frozenset({B}),
    Permission.PENALTIES_EDIT: frozenset({B}),
    Permission.SLAS_EDIT: frozenset({B, D}),
    Permission.MATCHES_MANAGE: _ALL,
    Permission.KC_ADD: _ALL,
    Permission.KC_MANAGE_ANY: frozenset({B}),
    Permission.SETUP_COMMON_QUESTIONS: frozenset({B}),
    Permission.SETUP_DEPARTMENTS: frozenset({B}),
    Permission.SETUP_USERS: frozenset({B}),
    Permission.LIBRARY_MANAGE: frozenset({P}),
    Permission.LIBRARY_VIEW: _ALL,
    Permission.AI_MODELS_VIEW: _ALL,
    Permission.DEV_TOOLS: _ALL,
}

# Q&A answer edits: Bid Team any question; Delivery/Practice only questions owned by their role.
QA_ANSWER_SCOPE: dict[Role, frozenset[Role]] = {
    B: _ALL,
    D: frozenset({D}),
    P: frozenset({P}),
}

# Overview groups → permission needed to edit them (spec §2.2 rows 3–4).
OVERVIEW_GROUP_PERMISSION: dict[str, Permission] = {
    "client": Permission.OVERVIEW_EDIT_COMMERCIAL,
    "key_dates": Permission.OVERVIEW_EDIT_COMMERCIAL,
    "submission_mode": Permission.OVERVIEW_EDIT_COMMERCIAL,
    "bid_security": Permission.OVERVIEW_EDIT_COMMERCIAL,
    "evaluation": Permission.OVERVIEW_EDIT_COMMERCIAL,
    "poc_demo": Permission.OVERVIEW_EDIT_COMMERCIAL,
    "implementation_timeline": Permission.OVERVIEW_EDIT_DELIVERY,
    "om_timeline": Permission.OVERVIEW_EDIT_DELIVERY,
    "milestones": Permission.OVERVIEW_EDIT_DELIVERY,
    "mandatory_roles": Permission.OVERVIEW_EDIT_DELIVERY,
}


def permissions_for(roles: list[Role] | list[str]) -> set[Permission]:
    rs = {Role(r) for r in roles}
    return {perm for perm, allowed in MATRIX.items() if rs & allowed}


def has_permission(roles: list[Role] | list[str], perm: Permission) -> bool:
    return bool({Role(r) for r in roles} & MATRIX[perm])


def qa_answer_owner_roles(roles: list[Role] | list[str]) -> set[Role]:
    """Owner roles of questions whose answers this user may edit/regenerate/review."""
    out: set[Role] = set()
    for r in roles:
        out |= QA_ANSWER_SCOPE.get(Role(r), frozenset())
    return out

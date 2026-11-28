import type { Options } from "./components";

/** Display labels for enum values (values come from the extraction schemas). */
export const KEY_DATE: Options = {
  issue_date: "Issue date", clarification_deadline: "Clarification / pre-bid queries", pre_bid_meeting: "Pre-bid meeting",
  submission_deadline: "Submission deadline", technical_presentation: "Technical presentation",
  commercial_opening: "Commercial bid opening", bid_validity: "Bid validity", expected_award: "Expected award",
  contract_start: "Contract start", other: "Other",
};
export const PHASE: Options = { implementation: "Implementation", om: "O&M", other: "Other", both: "Both" };
export const DEPLOYMENT: Options = { onsite: "Onsite", offsite: "Offsite", hybrid: "Hybrid" };
export const UNIT: Options = { days: "days", weeks: "weeks", months: "months", years: "years" };
export const DELIVERY: Options = { onsite: "Onsite", offshore: "Offshore", nearshore: "Nearshore", any: "Any" };
export const RATE_UNIT: Options = { hour: "Hour", day: "Day", month: "Month", year: "Year", fte: "FTE", other: "Other" };
export const ELIG: Options = {
  legal: "Legal / registration", financial: "Financial", experience: "Experience", certification: "Certification",
  personnel: "Personnel", other: "Other",
};
export const APPLIES: Options = { sole_bidder: "Sole bidder", lead_member: "Lead member", any_member: "Any member", all_members: "All members" };
export const PENALTY: Options = { liquidated_damages: "Liquidated damages", sla_credit: "SLA credit", other: "Other" };
export const MODE: Options = { onsite: "Onsite", remote: "Remote", both: "Both" };

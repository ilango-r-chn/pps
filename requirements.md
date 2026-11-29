# Requirements — RFP Workbench

## 1. Purpose

RFP Workbench helps the Bid, Delivery and Practice teams of an IT services company turn an incoming Request for Proposal (RFP) into a structured, searchable workspace:

- the key facts of the RFP (client, dates and submission, POC/demo, bid security, evaluation method and an estimated technical score, timelines, mandatory roles),
- the scope of work, the eligibility criteria, the penalties and the service levels, each on its own screen,
- the pricing asks (rate cards, payment milestones, pricing templates, commercial terms),
- answers to a standard set of questions, plus RFP-specific questions,
- the most relevant past case studies, mapped to the RFP's scope,

with **every AI-produced fact traceable to the document and page it came from**.

## 2. Domain context

RFPs handled are for IT services across a broad range:

- Infrastructure Management Services (IMS)
- Application Development (AD)
- Application Maintenance and Support (AMS)
- Cloud Infrastructure Management Services
- Greenfield implementations: application development, cloud setup, deployment, and operations and maintenance (O&M)

An RFP usually arrives as several documents: the main RFP, annexures, pricing/commercial bid formats, a draft contract, and later addenda or corrigenda that change earlier content.

## 3. Glossary

| Term | Meaning |
|---|---|
| Proposal | The workspace for one RFP opportunity. Holds its documents, extracted data, Q&A, key considerations and case-study mapping. |
| RFP document | A file uploaded to a proposal (main RFP, annexure, pricing format, contract, addendum). |
| Addendum / Corrigendum | A later document that amends the RFP. Its values take precedence over the original where they conflict. |
| Citation | A reference to the document, page and quoted text that supports an extracted value or an answer. |
| Common question | A standard question answered for every proposal, maintained in Setup. |
| Key Consideration | A search query and its answer, saved to a proposal as an important point for the bid. |
| Scope requirement | One item of the RFP's scope of work, extracted for case-study matching. |
| Case study | A past project write-up (PDF, PPT/PPTX, DOC/DOCX) in the knowledge base. |
| Case study card | The structured summary of a case study (client, industry, services, technologies, outcomes, etc.). |
| AI purpose | A named AI task (e.g. extraction, answering, embedding) that is mapped to a model in configuration. |
| Model profile | A set of purpose-to-model mappings: `laptop`, `cloud-gpu` or `cloud-api`. |

## 4. Users and roles

| Role | Typical people | Responsibilities in the app |
|---|---|---|
| **Bid Team** | Bid managers, presales, commercial | Create proposals and upload RFP documents; own the Overview, Eligibility, Pricing and Penalties screens; run and review Q&A; maintain common questions in Setup; final say on case-study mapping. |
| **Delivery** | Delivery heads, solution and transition leads | Review and correct scope, service levels, timelines, milestones and mandatory roles; answer delivery questions; add delivery risks as Key Considerations; review case-study relevance. |
| **Practice** | Practice heads, domain and technology experts | Own the case study knowledge base (upload, curate cards, archive); maintain service categories; answer solution/technical questions; recommend case studies. |

- A user can hold more than one role.
- The detailed permission matrix is in `spec.md` §2.
- **Authentication (SSO) is the next phase.** In this phase users are defined in a config file and selected through a user switcher in the UI. Role permissions are still enforced by the API.

## 5. Functional requirements

### 5.1 Proposals and RFP documents

- **FR-1** Bid Team can create a proposal with a name and optional client name and submission date (these are later filled or checked by extraction).
- **FR-2** Bid Team can upload one or more documents per proposal in PDF, DOCX or DOC format. Each document has a kind: Main RFP, Annexure, Pricing format, Contract, Addendum/Corrigendum, Other. The system suggests the kind; users can change it.
- **FR-3** No OCR. If a document has little or no extractable text, it is marked "Text not extractable (possibly scanned)" and the rest of the proposal continues processing.
- **FR-4** Processing runs in the background. Each processing step shows its status (queued, running, done, failed), and users can keep working meanwhile.
- **FR-5** Adding, removing or re-classifying a document re-runs only the affected steps. User edits are preserved.
- **FR-6** The proposals list can be filtered by status, client, assigned department and submission date, and sorted by submission deadline.
- **FR-7** Users can open any document in a built-in viewer, jump to a page and see cited text highlighted.

### 5.2 Overview tab

- **FR-8** The system extracts and shows:
  - **Client:** name, issuing department/authority, industry, country.
  - **Submission:** the **mode of submission** (online portal with its name/URL, physical address, email, or a combination), and whether a **proof of concept (POC), demo or technical presentation** is required, with details. The submission deadline is a key date.
  - **Bid security:** **Earnest Money Deposit (EMD)** amount and accepted form (bank guarantee, demand draft, online payment…), plus any exemption; **performance bank guarantee** percentage or amount and validity period.
  - **Technical score card:** total score, cut-off score and the team's estimated score (detail on the Evaluation screen, FR-8a).
  - **Key dates:** issue date, clarification/pre-bid query deadline, pre-bid meeting, submission deadline, technical presentation, commercial bid opening, bid validity, expected award, contract start, and any other dated events. Each date appears once, colour-coded by importance with the submission deadline most prominent, as a list or a chart.
  - **Mandatory roles** (key personnel and minimum team): role title, count, mandatory or optional, deployment (onsite/offsite), minimum experience, qualifications, certifications, phase.
  - **Departments and team:** the Bid Team assigns one or more departments (practice and/or delivery) and, for each, people from that department. Informational for now. The AI no longer classifies proposals into service categories. The scope summary is on the Scope screen (§5.4).
- **FR-8a** **Evaluation** screen: method (e.g. QCBS, L1, QBS), technical and commercial weightage, total technical marks, minimum qualifying (cut-off) technical score, and the technical evaluation criteria with their maximum marks. Users with evaluation edit rights enter estimated marks per criterion; the estimated score (and its weighted contribution) is calculated and compared with the cut-off once every criterion is estimated.
- **FR-8b** **Timelines** screen: implementation timeline (total duration, start trigger, phases with durations), O&M timeline (duration, start trigger, extension options) and milestones (name, phase, due date or relative due time, deliverables), with a graphical view: contract periods as bars and milestones on a month axis per anchor (T0, T1…), relative anchors resolved where the RFP defines them.
- **FR-8c** Service delivery locations and remote/offshore delivery are answered as Q&A common questions (§5.5), not extracted on a screen.
- **FR-9** Every value shows its citations (document, page). Clicking a citation opens the viewer at that page with the quoted text highlighted.
- **FR-10** Values are either found in the RFP (with citations) or "Not found in RFP"; extracted values carry no status label. Permitted users can edit, add or delete entries; their values are marked Edited or Added. Who edited a value is recorded but not shown (an audit view may come later).
- **FR-11** Re-extraction never overwrites Edited or Added values. If the new AI value differs, the UI shows an indicator so the user can compare.
- **FR-12** Values the RFP doesn't contain are shown as "Not found in RFP", never left blank or guessed.
- **FR-13** Where an addendum/corrigendum changes a value, the amended value is shown, with the original visible and marked as superseded.
- **FR-14** Key Considerations (§5.10) have their own proposal section.

### 5.3 Pricing tab

- **FR-15** **Rate cards requested:** role or skill, experience band, location or delivery model (onsite/offshore/nearshore), unit (hour/day/month), period or contract year, quantities if given, notes.
- **FR-16** **Payment milestones:** name, trigger/deliverable, percentage, phase (implementation/O&M), due time. Show the total per phase and flag when it isn't 100%.
- **FR-17** **Pricing templates/formats** in the RFP: reproduce each table's structure (columns, rows, notes and filling instructions) with a link to the source page. The original document stays downloadable.
- **FR-18** **Other commercial terms** when present: currency, price validity, taxes, price escalation, payment terms. (EMD and performance bank guarantee are on the Overview; penalties and SLA credits on the Penalties screen.)
- **FR-19** Same citation, edit, status and addendum behaviour as the Overview tab.
- **FR-20** Export the Pricing tab to Excel (one sheet per section; one sheet per pricing template).

### 5.4 Scope screen

- **FR-57** Shows a **scope summary** (≤ 120 words), the **in-scope items** (the scope requirements: one self-contained item each, with technologies and a must-have flag) and the **out-of-scope items / exclusions** stated in the RFP.
- **FR-58** Bid Team and Delivery can edit, add and remove items and mark items as must-have. The in-scope items are the same list used for case-study matching (§5.12); edits made here are what matching uses.

### 5.5 Eligibility screen

- **FR-59** Shows the **eligibility and pre-qualification criteria** for bidders, one row per criterion: category (legal/registration, financial, experience/similar projects, certification, personnel, other), the criterion as written, its threshold (e.g. average annual turnover, number and value of similar projects, certification level), and the supporting documents the bidder must submit.
- **FR-60** Also shows whether a consortium or joint venture is allowed and any conditions on it.

### 5.6 Penalties screen

- **FR-61** Shows each **penalty**: type (liquidated damages for delay, SLA credit/deduction, other penalty), what triggers it, the amount or rate as written (e.g. "0.5% of contract value per week of delay"), its cap, and the phase it applies to (implementation, O&M, both).
- **FR-62** Also shows the **overall cap** on liquidated damages and penalties, and any right to terminate when penalties exceed a threshold.

### 5.7 SLAs screen

- **FR-63** Shows each **service level**: service or area, metric (e.g. availability, response time, resolution time), priority/severity where given, target, measurement window, and the linked penalty or credit as written.
- **FR-64** Shows **support coverage** per service: hours (e.g. 24x7, 9x5 Monday–Saturday), on-site or remote, and holiday coverage; and how SLA performance must be reported (frequency, tool).

- **FR-65** The Scope, Eligibility, Penalties and SLAs screens follow the same citation, status, edit, "Not found in RFP" and addendum behaviour as the Overview (FR-9 to FR-13).

### 5.8 Q&A tab

- **FR-21** When a proposal is processed, every active common question is answered from the RFP with citations. Status: Answered, Partially answered, or Not found in RFP. Common questions cover what the structured screens don't: facts that have their own screen (client, submission, POC/demo, EMD, performance guarantee, evaluation, timelines, key personnel, payment terms, scope, eligibility, penalties, service levels) are extracted there and are not repeated as common questions.
- **FR-22** Users can add questions manually. Before adding, the system checks for similar existing questions (common and proposal-specific) and shows any matches, so the user can avoid a duplicate.
- **FR-23** "Suggest questions with AI" proposes additional questions specific to this RFP. Suggestions that duplicate a common question or an existing question are removed automatically. Users accept or reject each suggestion; accepted ones are answered.
- **FR-24** Users can regenerate an answer, edit it and mark it Reviewed. Edited answers are never overwritten by regeneration without the user's choice.
- **FR-25** Each question has an owner role (default from its category; manual questions default to the adding user's role). The tab can be filtered by owner role, status and source (common / manual / AI-suggested).
- **FR-26** Export the Q&A tab to Word.

### 5.9 Setup

- **FR-27** **Common questions** (Bid Team): create, edit, reorder, deactivate. Fields: question text, category, owner role, answer guidance (e.g. "answer in one line", "list all locations"). The starter set (spec §8.3) includes "Is data migration in scope? If so, summarise the migration scope."
- **FR-28** Adding a common question runs the same similarity check as FR-22.
- **FR-29** Changes apply to new proposals. For an existing proposal, "Sync common questions" adds questions that are missing; it never removes answered questions.
- **FR-30** **Departments** (Bid Team): maintained by hand in Setup, each of type **Practice** (seeded: Pre-Sales, Infrastructure Management Services, Digital Apps, AI, Data Engineering, Cloud, Integration) or **Delivery** (seeded: India, APAC, EMEA, US). Add, rename, deactivate; delete only when unused.
- **FR-30a** **Users** (Bid Team): name, email, one department and one role (Bid Team, Delivery or Practice), active/inactive; they replace the dev users file, which only seeds the first users.
- **FR-31** **AI models** (all roles, read-only): show the active model profile and the model used for each AI purpose.
- **FR-32** Users and their roles are read from a config file in this phase; user management UI comes with SSO.

### 5.10 Search and Key Considerations

- **FR-33** Search within one proposal (all its documents) or across all proposals.
- **FR-34** Search is hybrid (keyword and semantic). Results show the passage, document, page and proposal.
- **FR-35** "Ask" mode returns an answer generated only from the retrieved passages, with citations, or says the answer wasn't found.
- **FR-36** A query and its answer (with citations) can be saved as a **Key Consideration** of a proposal: the current proposal, or a chosen proposal when searching across all. Title, category and a note can be edited.
- **FR-37** Key Consideration categories: Commercial, Delivery, Technical, Compliance, Timeline, Staffing, Risk, Other.
- **FR-38** Any role can add Key Considerations. Author and time are recorded. Authors can edit or delete their own; Bid Team can edit or delete any.

### 5.11 Case study knowledge base

- **FR-39** Practice can upload a zip of case studies containing PDF, PPTX, PPT, DOCX and DOC files.
- **FR-40** A background pipeline processes each file. An upload batch screen shows per-file status (queued, processing, ready, duplicate, failed with reason) and allows retrying failed files.
- **FR-41** For each case study the system builds a **case study card**: title, client display name, confidential flag (client must not be named externally), industry, region/country, practice departments (pre-filled from the department list; used to filter the library, not for matching), technologies/platforms, scope summary, scale indicators (users, servers, applications, team size), duration, year, and outcomes/benefits. Practice can edit the card.
- **FR-42** Files with identical content are skipped as duplicates. A file with the same name but different content is flagged as a possible new version; Practice chooses to replace the old one or keep both.
- **FR-43** One case study per file is assumed. If a file appears to contain several case studies, it is flagged for Practice review.
- **FR-44** The case study library lists all case studies with filters (practice department, industry, technology, region, year) and a detail view with the card, the original file and its text.
- **FR-45** Practice can archive a case study, which removes it from matching.

### 5.12 Case Studies tab (per proposal)

- **FR-46** Shows the RFP's scope requirements (the in-scope items from the Scope screen, §5.4) with each one's case-study coverage. Bid Team and Delivery can toggle must-have here; editing item text is done on the Scope screen.
- **FR-47** Shows ranked relevant case studies with a relevance score, which requirements each one covers, evidence snippets (with citations into the case study), a short rationale, and key card facts. Filterable.
- **FR-48** Users can **map** a case study to the proposal, optionally to specific requirements, or **dismiss** it. Mapped and dismissed states persist across re-runs.
- **FR-49** Matching can be re-run after the knowledge base or the requirements change. New matches since the last run are marked.
- **FR-50** Confidential case studies are clearly flagged.

### 5.13 AI models

- **FR-51** Each AI task uses a named purpose that is mapped to a provider and model in configuration. Changing the model for any purpose is a configuration change only.
- **FR-52** The default `laptop` profile runs entirely on a developer laptop with local models. The same design supports a `cloud-gpu` profile (larger open models served on cloud GPU servers) and a `cloud-api` profile (hosted AI APIs), and mixes of them per purpose.
- **FR-53** Changing the embedding model is handled by a background re-indexing job, while search keeps working on the current index.
- **FR-54** With the `laptop` and `cloud-gpu` profiles, no document content is sent to third-party services.

### 5.14 User experience

- **FR-55** The UI follows the provided style guide (PDF) and sample reference screens. The style guide defines colours, typography, spacing and component styles. The reference screens define the look and feel to match: page layout, navigation, headers, tables, forms, tabs, cards and information density. Every screen in this app is built using them as the basis.
- **FR-56** Long-running work shows progress. Errors are shown in plain language. Empty states explain what to do next.

## 6. Non-functional requirements

- **NFR-1** Runs on a single laptop: Docker plus Ollama installed natively. 24 GB RAM recommended (default `qwen3:8b`); 16 GB minimum with a smaller context; 32 GB+ can use `qwen3:14b` (see `ai-models.md` §4). Docker needs about 8 GB of that for PostgreSQL, OpenSearch, Valkey and the workers.
- **NFR-2** RFP documents up to 300 pages and 50 MB per file. Case study zips up to 1 GB and 500 files.
- **NFR-3** Targets on a 24–32 GB Apple Silicon laptop (`laptop` profile, `qwen3:8b`): a 100-page RFP has Overview, Scope, Eligibility, Pricing, Penalties, SLAs and common Q&A ready within about 30 minutes; search results within 2 seconds; an "Ask" answer within 30 seconds. With the `cloud-api` profile, the same RFP within about 5 minutes. These are targets and depend on hardware.
- **NFR-4** Every AI-produced fact and answer has at least one citation. Citations whose quoted text can't be found on the cited page are flagged as unverified.
- **NFR-5** AI never overwrites Edited or Added user data.
- **NFR-6** Every processing step is idempotent and can be retried on its own.
- **NFR-7** Document content is treated as data. Instructions found inside documents are never followed by the AI (prompt-injection guard).
- **NFR-8** Original files are kept so everything can be re-processed when models or rules change.
- **NFR-9** Documents are assumed to be in English; other languages are best effort.
- **NFR-10** Configuration through environment variables and YAML files. No secrets in code.
- **NFR-11** PostgreSQL holds all transactional data and is the source of truth. OpenSearch holds the search index (searchable content and embeddings), which can be rebuilt entirely from PostgreSQL and the stored files. If OpenSearch is unavailable, editing and uploads keep working and search recovers automatically.

## 7. Out of scope for this phase

- OCR of scanned documents
- Authentication / SSO and user management UI (next phase)
- LLM observability and tracing (next phase)
- Automated test suite and evaluation set (next phase)
- Writing full proposal responses
- Pricing calculation or costing
- Ingesting RFPs from email or procurement portals

## 8. Next phase (for reference)

- SSO (OIDC, e.g. Microsoft Entra ID) and user management UI
- LLM observability (e.g. Langfuse)
- Automated tests and an evaluation set built from past RFPs
- Search relevance tuning with OpenSearch's Search Relevance Workbench
- Compliance matrix (the bidder's self-assessment against each eligibility criterion, with evidence); response drafting

## 9. Acceptance checks (manual)

- **AC-1** Upload a sample IMS RFP (PDF) with a pricing annexure (DOCX). Overview (including submission mode, EMD, performance guarantee and evaluation method), Scope, Eligibility, Pricing, Penalties, SLAs and common Q&A are populated, with clickable citations that open the correct page.
- **AC-2** Every key date shown can be verified at its cited page. Missing items show "Not found in RFP".
- **AC-3** Upload an addendum that changes the submission deadline. The Overview shows the new date, with the old one marked superseded.
- **AC-4** Edit a mandatory role, re-run extraction, and confirm the edit is kept and a "new AI value" indicator appears if the AI value changed.
- **AC-5** Payment milestones show per-phase totals and flag a total other than 100%.
- **AC-5a** Edit an in-scope item on the Scope screen and an SLA target on the SLAs screen, re-run extraction: both edits are kept. The Case Studies tab shows the edited scope item.
- **AC-6** Add a common question in Setup that rephrases an existing one; the duplicate warning appears. "Suggest questions with AI" returns no suggestion that duplicates a common question.
- **AC-7** Search for a term within a proposal and across proposals; use Ask; save the result as a Key Consideration; it appears in the proposal's Key Considerations with citations.
- **AC-8** Upload a zip with PDF, PPT, PPTX, DOC and DOCX case studies, including a duplicate and an unsupported file. The batch screen shows ready, duplicate and failed states correctly, and cards are populated.
- **AC-9** The Case Studies tab lists relevant case studies with requirement coverage and rationale; map one, dismiss one, re-run, and both states persist.
- **AC-10** Switch one purpose (e.g. answering) to a different model by changing config only; the app works without code changes.
- **AC-11** Log in as each role via the user switcher; actions outside the role's permissions are blocked in the UI and rejected by the API.
- **AC-12** Screens follow the style guide's colours, typography and spacing, and their layout, navigation and component patterns match the reference screens.

## 10. Assumptions

- The style guide PDF is placed at `style-guide/style-guide.pdf`.
- Sample reference screens (images or PDF) are placed in `style-guide/reference-screens/`. They show the expected look and feel; they are not necessarily screens of this app.
- Sample RFPs and case studies are available for development in `samples/` (git-ignored).
- The development laptop is Apple Silicon (24 GB+) or a Windows/Linux machine with an NVIDIA GPU, with Ollama installed natively.

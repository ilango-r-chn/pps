import { BookOpen, ChevronRight, FileText, Presentation } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { Badge, Card, EmptyState, FilterBar, Loading, Notice, Segmented, Select, StatusBadge, Table } from "../../components";
import { useDepartments } from "../setup/api";
import { useCaseStudies } from "./api";

type StatusView = "active" | "review" | "archived";

/** Case study library list (spec §12.5, FR-44): filters by practice department, industry, technology, region, year. */
export function LibraryList() {
  const [q, setQ] = useState("");
  const [department, setDepartment] = useState("");
  const [industry, setIndustry] = useState("");
  const [technology, setTechnology] = useState("");
  const [country, setCountry] = useState("");
  const [year, setYear] = useState("");
  const [view, setView] = useState<StatusView>("active");
  const navigate = useNavigate();
  const depts = useDepartments();
  const list = useCaseStudies({ q, department, industry, technology, country, year: year ? Number(year) : undefined, status: view });
  const all = useCaseStudies({ status: undefined });              // for counts (active + review)
  const facets = list.data?.facets;
  const counts = { active: all.data?.items.filter((c) => c.status === "active").length, review: all.data?.items.filter((c) => c.status === "review").length };
  return (
    <Card icon={<BookOpen />} title="Case studies" description="Practice's knowledge base, used to find relevant experience for each bid" flush>
      <div className="list-toolbar">
        <FilterBar search={q} onSearch={setQ} searchLabel="Search title, client, scope, technology">
          <Segmented<StatusView> label="Status" value={view} onChange={setView} options={[
            { value: "active", label: "Active", count: counts.active }, { value: "review", label: "Needs review", count: counts.review },
            { value: "archived", label: "Archived" },
          ]} />
        </FilterBar>
        <div className="toolbar lib-filters">
          <Select aria-label="Practice department" value={department} onChange={(e) => setDepartment(e.target.value)}>
            <option value="">All practices</option>
            {(depts.data ?? []).filter((d) => d.type === "practice").map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </Select>
          <Select aria-label="Industry" value={industry} onChange={(e) => setIndustry(e.target.value)}>
            <option value="">All industries</option>{facets?.industries.map((x) => <option key={x}>{x}</option>)}
          </Select>
          <Select aria-label="Technology" value={technology} onChange={(e) => setTechnology(e.target.value)}>
            <option value="">All technologies</option>{facets?.technologies.map((x) => <option key={x}>{x}</option>)}
          </Select>
          <Select aria-label="Country or region" value={country} onChange={(e) => setCountry(e.target.value)}>
            <option value="">All regions</option>{facets?.countries.map((x) => <option key={x}>{x}</option>)}
          </Select>
          <Select aria-label="Year" value={year} onChange={(e) => setYear(e.target.value)}>
            <option value="">All years</option>{facets?.years.map((x) => <option key={x}>{x}</option>)}
          </Select>
        </div>
      </div>
      {list.error && <Notice tone="danger">{list.error.message}</Notice>}
      {list.isLoading ? <Loading>Loading case studies…</Loading> : !list.data?.items.length ? (
        <EmptyState icon={<BookOpen />} title={view === "active" && !q && !department && !industry ? "No case studies yet" : "No case studies match"}>
          {view === "active" && !q ? "Practice uploads a zip of case studies (Upload ZIP, top right); cards are built automatically." : "Clear the search or filters."}
        </EmptyState>
      ) : (
        <Table head={["Case study", "Client", "Industry · region", "Practices", "Year", "Status", ""]}>
          {list.data.items.map((c) => (
            <tr key={c.id} className="row-link" onClick={(e) => { if (!(e.target as HTMLElement).closest("a")) navigate(`/library/cases/${c.id}`); }}>
              <td>
                <div className="proposal-cell">
                  <span className="proposal-avatar" aria-hidden>{/\.(pptx?|ppt)$/i.test(c.filename) ? <Presentation /> : <FileText />}</span>
                  <span><Link to={`/library/cases/${c.id}`} className="proposal-name">{c.title}</Link>
                    <small className="muted">{c.technologies.slice(0, 4).join(" · ")}</small></span>
                </div>
              </td>
              <td>{c.client_confidential ? <Badge tone="warning">Confidential</Badge> : null} {c.client_display_name ?? <span className="muted">—</span>}</td>
              <td>{[c.industry, c.country ?? c.region].filter(Boolean).join(" · ") || <span className="muted">—</span>}</td>
              <td>{c.departments.length ? <span className="badge-group">{c.departments.map((d) => <span key={d.id} className="badge badge-outline">{d.name}</span>)}</span> : <span className="muted">—</span>}</td>
              <td className="num">{c.year ?? "—"}</td>
              <td><StatusBadge status={c.status === "review" ? "review" : c.status} /></td>
              <td className="row-chevron"><ChevronRight aria-hidden /></td>
            </tr>
          ))}
        </Table>
      )}
    </Card>
  );
}

import { Search } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "./Button";

/** Toolbar of filters (P-Toolbar): optional search box, selects, then actions. */
export function FilterBar({ search, onSearch, searchLabel = "Search", children, actions, onClear }: {
  search?: string; onSearch?: (v: string) => void; searchLabel?: string;
  children?: ReactNode; actions?: ReactNode; onClear?: () => void;
}) {
  return (
    <div className="toolbar" role="search">
      {onSearch && (
        <label className="search-box"><Search aria-hidden />
          <input type="search" placeholder={searchLabel} aria-label={searchLabel} value={search ?? ""}
            onChange={(e) => onSearch(e.target.value)} />
        </label>
      )}
      {children}
      {onClear && <Button variant="ghost" onClick={onClear}>Clear filters</Button>}
      {actions && <><span className="spacer" />{actions}</>}
    </div>
  );
}

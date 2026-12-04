import type { ReactNode } from "react";

import {
  GitCompareArrows,
  Plus,
  Minus,
  ArrowUpDown,
  AlertTriangle,
  CheckCircle2,
} from "lucide-react";

import type { HistoryItem } from "./ScanHistory";
import { Panel } from "./ui";


interface ScanComparisonProps {
  items: HistoryItem[];
}


type VersionClassification =
  | "MAJOR UPGRADE"
  | "MINOR UPGRADE"
  | "PATCH UPGRADE"
  | "DOWNGRADE"
  | "PRERELEASE CHANGE"
  | "METADATA-ONLY CHANGE"
  | "UNCLASSIFIED VERSION CHANGE";

interface DependencyChange {
  name: string;
  oldVersion?: string;
  newVersion?: string;
  classification?: VersionClassification;
  potentiallyBreaking?: boolean;
}


interface ParsedVersion {
  major: number;
  minor: number;
  patch: number;
  prerelease?: string;
  metadata?: string;
}

function parseVersion(version?: string): ParsedVersion | null {
  if (!version) return null;

  const match = version.trim().match(
    /^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?$/
  );

  if (!match) return null;

  return {
    major: Number(match[1]),
    minor: Number(match[2]),
    patch: Number(match[3]),
    prerelease: match[4],
    metadata: match[5],
  };
}

function classifyVersionChange(
  oldVersion?: string,
  newVersion?: string
): {
  classification: VersionClassification;
  potentiallyBreaking: boolean;
} {
  const oldV = parseVersion(oldVersion);
  const newV = parseVersion(newVersion);

  const unclassified = {
    classification: "UNCLASSIFIED VERSION CHANGE" as const,
    potentiallyBreaking: false,
  };

  if (!oldV || !newV) return unclassified;

  if (
    oldV.major === newV.major &&
    oldV.minor === newV.minor &&
    oldV.patch === newV.patch
  ) {
    if (oldV.prerelease !== newV.prerelease) {
      return {
        classification: "PRERELEASE CHANGE",
        potentiallyBreaking: false,
      };
    }

    if (oldV.metadata !== newV.metadata) {
      return {
        classification: "METADATA-ONLY CHANGE",
        potentiallyBreaking: false,
      };
    }

    return unclassified;
  }

  const isDowngrade =
    newV.major < oldV.major ||
    (newV.major === oldV.major && newV.minor < oldV.minor) ||
    (newV.major === oldV.major &&
      newV.minor === oldV.minor &&
      newV.patch < oldV.patch);

  if (isDowngrade) {
    return {
      classification: "DOWNGRADE",
      potentiallyBreaking: false,
    };
  }

  if (newV.major > oldV.major) {
    return {
      classification: "MAJOR UPGRADE",
      potentiallyBreaking: true,
    };
  }

  if (newV.minor > oldV.minor) {
    return {
      classification: "MINOR UPGRADE",
      potentiallyBreaking: false,
    };
  }

  return {
    classification: "PATCH UPGRADE",
    potentiallyBreaking: false,
  };
}


interface FindingChange {
  file: string;
  method: string;
  risk: string;
}


// Generate unique dependency key

function getDependencyKey(
  dep: NonNullable<HistoryItem["dependencies"]>[number]
) {
  return (
    dep.group_id && dep.artifact_id
      ? `${dep.group_id}:${dep.artifact_id}`
      : dep.artifact_id || dep.name || "unknown"
  ).toLowerCase();
}


// Generate unique finding key

function getFindingKey(
  finding: NonNullable<HistoryItem["breaking_changes"]>[number]
) {
  return [
    finding.file ?? "",
    finding.method ?? "",
    finding.change_type ?? "",
    finding.replacement ?? "",
  ].join("|").toLowerCase();
}


// Compare two scans

function compareScans(
  previous: HistoryItem,
  latest: HistoryItem
) {
  const oldDeps = previous.dependencies ?? [];

  const newDeps = latest.dependencies ?? [];


  // Create dependency maps

  const oldMap = new Map(
    oldDeps.map((dep) => [
      getDependencyKey(dep),
      dep,
    ])
  );

  const newMap = new Map(
    newDeps.map((dep) => [
      getDependencyKey(dep),
      dep,
    ])
  );


  const added: DependencyChange[] = [];

  const removed: DependencyChange[] = [];

  const updated: DependencyChange[] = [];
  const unchanged: DependencyChange[] = [];


  // Find added and updated dependencies

  for (const [key, dep] of newMap) {
    const oldDep = oldMap.get(key);

    if (!oldDep) {
      added.push({
        name: dep.name || dep.artifact_id || key,
        ...(dep.version !== undefined ? { newVersion: dep.version } : {}),
      });

    } else if (oldDep.version !== dep.version) {
      const versionAnalysis = classifyVersionChange(
        oldDep.version,
        dep.version
      );

      updated.push({
        name: dep.name || dep.artifact_id || key,
        ...(oldDep.version !== undefined
          ? { oldVersion: oldDep.version }
          : {}),
        ...(dep.version !== undefined
          ? { newVersion: dep.version }
          : {}),
        classification: versionAnalysis.classification,
        potentiallyBreaking: versionAnalysis.potentiallyBreaking,
      });
    } else {
        unchanged.push({
          name: dep.name || dep.artifact_id || key,
          ...(dep.version !== undefined ? { oldVersion: dep.version } : {}),
          ...(dep.version !== undefined ? { newVersion: dep.version } : {}),
    });
    }
  }


  // Find removed dependencies

  for (const [key, dep] of oldMap) {
    if (!newMap.has(key)) {
      removed.push({
        name: dep.name || dep.artifact_id || key,
        ...(dep.version !== undefined ? { oldVersion: dep.version } : {}),
      });
    }
  }


  // Create breaking-change maps

  const oldFindings = new Map(
    (previous.breaking_changes ?? []).map((finding) => [
      getFindingKey(finding),
      finding,
    ])
  );

  const newFindings = new Map(
    (latest.breaking_changes ?? []).map((finding) => [
      getFindingKey(finding),
      finding,
    ])
  );


  const newIssues: FindingChange[] = [];

  const resolvedIssues: FindingChange[] = [];

  const riskChanges: {
    file: string;
    method: string;
    oldRisk: string;
    newRisk: string;
  }[] = [];


  // Find new issues and risk changes

  for (const [key, finding] of newFindings) {
    const oldFinding = oldFindings.get(key);

    if (!oldFinding) {
      newIssues.push({
        file: finding.file ?? "Unknown file",
        method: finding.method ?? "Unknown method",
        risk: String(finding.risk ?? "LOW"),
      });

    } else if (oldFinding.risk !== finding.risk) {
      riskChanges.push({
        file: finding.file ?? "Unknown file",
        method: finding.method ?? "Unknown method",
        oldRisk: String(oldFinding.risk ?? "LOW"),
        newRisk: String(finding.risk ?? "LOW"),
      });
    }
  }


  // Find resolved issues

  for (const [key, finding] of oldFindings) {
    if (!newFindings.has(key)) {
      resolvedIssues.push({
        file: finding.file ?? "Unknown file",
        method: finding.method ?? "Unknown method",
        risk: String(finding.risk ?? "LOW"),
      });
    }
  }


  return {
    added,
    removed,
    updated,
    unchanged,
    newIssues,
    resolvedIssues,
    riskChanges,
  };
}


// Reusable change list component

function ChangeList({
  title,
  items,
  emptyText,
  icon,
}: {
  title: string;
  items: string[];
  emptyText: string;
  icon: ReactNode;
}) {
  return (
    <div className="rounded-xl border border-border p-4">

      <div className="mb-3 flex items-center gap-2 font-semibold">

        {icon}

        {title}

        <span className="ml-auto rounded-md bg-accent px-2 py-1 text-xs">
          {items.length}
        </span>

      </div>


      {items.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          {emptyText}
        </p>
      ) : (
        <ul className="space-y-2 text-sm">

          {items.map((item, index) => (
            <li
              key={`${item}-${index}`}
              className="break-all rounded-lg bg-accent/40 p-2"
            >
              {item}
            </li>
          ))}

        </ul>
      )}

    </div>
  );
}


// Main Scan Comparison Component

export function ScanComparison({
  items,
}: ScanComparisonProps) {

  // Only use complete scan snapshots

  const snapshots = items
    .filter(
      (item) =>
        Array.isArray(item.dependencies) &&
        Array.isArray(item.breaking_changes)
    )
    .sort(
      (a, b) =>
        new Date(b.date).getTime() -
        new Date(a.date).getTime()
    );


  // Get the latest complete scan

  // Group complete snapshots by repository
  const repositoryGroups = new Map<string, HistoryItem[]>();

  for (const item of snapshots) {
    const repoKey = item.repo_url.trim().replace(/\/+$/, "").toLowerCase();

    const existing = repositoryGroups.get(repoKey) ?? [];
    existing.push(item);

    repositoryGroups.set(repoKey, existing);
  }

  // Select the most recently scanned repository
  // that has at least two complete snapshots
  const comparisonGroup = [...repositoryGroups.values()]
    .filter((group) => group.length >= 2)
    .sort(
      (a, b) =>
        new Date(b[0].date).getTime() -
        new Date(a[0].date).getTime()
      )[0];

  const latest = comparisonGroup?.[0];
  const previous = comparisonGroup?.[1];

  if (!latest || !previous) {
    return (
      <Panel
        title="Scan comparison"
        icon={<GitCompareArrows className="h-4 w-4 text-primary" />}
      >
        <div className="py-6 text-center">
          <GitCompareArrows className="mx-auto mb-3 h-9 w-9 text-muted-foreground" />

          <h3 className="font-semibold">
            Two complete scans required
          </h3>

          <p className="mt-2 text-sm text-muted-foreground">
            Scan the same repository at least twice to compare
            dependency and breaking-change status.
          </p>
        </div>
      </Panel>
    );
  }


  // Calculate differences

  const changes = compareScans(previous, latest);


  // Comparison metrics

  const metricCards = [
    {
      title: "Dependencies",
      oldValue: previous.total_dependencies,
      newValue: latest.total_dependencies,
    },

    {
      title: "Breaking changes",
      oldValue: previous.total_findings,
      newValue: latest.total_findings,
    },

    {
      title: "HIGH risk",
      oldValue: previous.risk_summary?.HIGH ?? 0,
      newValue: latest.risk_summary?.HIGH ?? 0,
    },

    {
      title: "MEDIUM risk",
      oldValue: previous.risk_summary?.MEDIUM ?? 0,
      newValue: latest.risk_summary?.MEDIUM ?? 0,
    },
  ];


  return (
    <Panel
      title="Scan comparison"
      icon={
        <GitCompareArrows className="h-4 w-4 text-primary" />
      }
    >

      {/* Repository Information */}

      <div className="mb-5">

        <p className="break-all font-mono text-xs text-primary">
          {latest.repo_url}
        </p>

        <p className="mt-2 text-xs text-muted-foreground">
          Previous: {new Date(previous.date).toLocaleString()}

          {" | "}

          Latest: {new Date(latest.date).toLocaleString()}
        </p>

      </div>


      {/* Metric Cards */}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">

        {metricCards.map((metric) => {

          const difference =
            metric.newValue - metric.oldValue;

          return (
            <div
              key={metric.title}
              className="rounded-xl border border-border bg-card p-4"
            >

              <p className="text-xs text-muted-foreground">
                {metric.title}
              </p>

              <div className="mt-3 flex items-center gap-2">

                <span className="text-2xl font-bold">
                  {metric.newValue}
                </span>

                {difference !== 0 && (
                  <span
                    className={
                      difference > 0
                        ? "text-high text-xs"
                        : "text-low text-xs"
                    }
                  >
                    {difference > 0 ? "+" : ""}
                    {difference}
                  </span>
                )}

              </div>

              <p className="mt-1 text-xs text-muted-foreground">
                Previous: {metric.oldValue}
              </p>

            </div>
          );
        })}

      </div>


      {/* Detailed Changes */}

      <div className="mt-6 grid gap-4 md:grid-cols-2">

        {/* Added Dependencies */}

        <ChangeList
          title="Added dependencies"
          items={changes.added.map(
            (item) =>
              `${item.name} (${item.newVersion ?? "Unknown version"})`
          )}
          emptyText="No new dependencies."
          icon={
            <Plus className="h-4 w-4 text-low" />
          }
        />


        {/* Removed Dependencies */}

        <ChangeList
          title="Removed dependencies"
          items={changes.removed.map(
            (item) =>
              `${item.name} (${item.oldVersion ?? "Unknown version"})`
          )}
          emptyText="No dependencies removed."
          icon={
            <Minus className="h-4 w-4 text-high" />
          }
        />


        {/* Updated Dependencies */}

        <ChangeList
          title="Updated dependencies"
          items={changes.updated.map(
            (item) =>
              `${item.name}: ${item.oldVersion ?? "?"} → ${
                item.newVersion ?? "?"
              } [${item.classification ?? "UNCLASSIFIED"}]`
        )}
          emptyText="No dependency version changes."
          icon={
            <ArrowUpDown className="h-4 w-4 text-medium" />
          }
        />


        <ChangeList
          title="Potentially breaking upgrades"
          items={changes.updated
            .filter((item) => item.potentiallyBreaking)
            .map(
              (item) =>
                `${item.name}: ${item.oldVersion} → ${item.newVersion}`
            )}
          emptyText="No major version upgrades detected."
          icon={
            <AlertTriangle className="h-4 w-4 text-high" />
          }
        />

        {/* Unchanged Dependencies */}

        <ChangeList
          title="Unchanged dependencies"
            items={changes.unchanged.map(
              (item) =>
              `${item.name} (${item.newVersion ?? "Unknown version"})`
            )}
          emptyText="No unchanged dependencies."
          icon={
            <CheckCircle2 className="h-4 w-4 text-low" />
          }
        />


        {/* New Breaking Changes */}

        <ChangeList
          title="New breaking changes"
          items={changes.newIssues.map(
            (item) =>
              `${item.method} — ${item.file} (${item.risk})`
          )}
          emptyText="No newly detected breaking changes."
          icon={
            <AlertTriangle className="h-4 w-4 text-high" />
          }
        />


        {/* Resolved Breaking Changes */}

        <ChangeList
          title="Resolved breaking changes"
          items={changes.resolvedIssues.map(
            (item) =>
              `${item.method} — ${item.file} (${item.risk})`
          )}
          emptyText="No previously detected findings resolved."
          icon={
            <CheckCircle2 className="h-4 w-4 text-low" />
          }
        />


        {/* Risk Level Changes */}

        <ChangeList
          title="Risk-level changes"
          items={changes.riskChanges.map(
            (item) =>
              `${item.method}: ${item.oldRisk} → ${item.newRisk}`
          )}
          emptyText="No risk-level changes."
          icon={
            <AlertTriangle className="h-4 w-4 text-medium" />
          }
        />

      </div>


      {/* Footer */}

      <p className="mt-4 text-xs text-muted-foreground">
        Comparison is based on stored scan snapshots. Findings are
        compared using file, method, change type and replacement.
      </p>

    </Panel>
  );
}
import type { ScanResult } from "@/services/api";
import { Download, FileText } from "lucide-react";

export function ScanReportActions({
  result,
}: {
  result: ScanResult;
}) {
  const downloadJSON = () => {
    const blob = new Blob(
      [JSON.stringify(result, null, 2)],
      { type: "application/json" }
    );

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = "codedrift-scan-report.json";
    link.click();

    URL.revokeObjectURL(url);
  };

  const downloadPDF = () => {
    const findings = result.breaking_changes ?? [];
    const dependencies = result.dependencies ?? [];
    const risks = result.risk_summary ?? {};

    const escapeHTML = (value: unknown) =>
      String(value ?? "—").replace(
        /[&<>"']/g,
        (char) =>
          ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;",
          })[char]!
      );

    const report = window.open("", "_blank");

    if (!report) {
      alert("Please allow pop-ups to generate the report.");
      return;
    }

    report.document.write(`
      <!DOCTYPE html>
      <html>
      <head>
        <title>CodeDrift AI Scan Report</title>
        <style>
          body {
            font-family: Arial, sans-serif;
            padding: 35px;
            color: #172033;
          }

          h1 { color: #0891b2; }
          h2 { margin-top: 30px; }

          .summary {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 12px;
            margin: 25px 0;
          }

          .card {
            padding: 15px;
            background: #f1f5f9;
            border-radius: 8px;
          }

          .number {
            font-size: 25px;
            font-weight: bold;
          }

          table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 15px;
            font-size: 12px;
          }

          th, td {
            border: 1px solid #cbd5e1;
            padding: 10px;
            text-align: left;
            word-break: break-word;
          }

          th {
            background: #e2e8f0;
          }

          .warning {
            margin-top: 20px;
            padding: 12px;
            background: #fff7ed;
            border: 1px solid #fed7aa;
          }

          @media print {
            body { padding: 10px; }
          }
        </style>
      </head>

      <body>
        <h1>CodeDrift AI</h1>
        <h2>Repository Scan Report</h2>

        <p><b>Repository:</b>
          ${escapeHTML(result.repository)}
        </p>

        <p><b>Project Type:</b>
          ${escapeHTML(result.project_type)}
        </p>

        <p><b>Generated:</b>
          ${new Date().toLocaleString()}
        </p>

        <div class="summary">
          <div class="card">
            <div>Total Files</div>
            <div class="number">${escapeHTML(result.total_files)}</div>
          </div>

          <div class="card">
            <div>Dependencies</div>
            <div class="number">${dependencies.length}</div>
          </div>

          <div class="card">
            <div>Breaking Changes</div>
            <div class="number">${findings.length}</div>
          </div>

          <div class="card">
            <div>High Risk</div>
            <div class="number">${risks.HIGH ?? 0}</div>
          </div>
        </div>

        <h2>Risk Summary</h2>
        <p>HIGH: ${risks.HIGH ?? 0}</p>
        <p>MEDIUM: ${risks.MEDIUM ?? 0}</p>
        <p>LOW: ${risks.LOW ?? 0}</p>

        <h2>Dependencies</h2>

        <table>
          <tr>
            <th>Library</th>
            <th>Group ID</th>
            <th>Version</th>
          </tr>

          ${dependencies.map((dep) => `
            <tr>
              <td>${escapeHTML(dep.artifact_id ?? dep.name)}</td>
              <td>${escapeHTML(dep.group_id)}</td>
              <td>${escapeHTML(dep.version)}</td>
            </tr>
          `).join("")}
        </table>

        <h2>Breaking Changes</h2>

        <table>
          <tr>
            <th>File</th>
            <th>Line</th>
            <th>Method</th>
            <th>Risk</th>
            <th>Replacement</th>
            <th>Verification</th>
          </tr>

          ${findings.map((finding) => `
            <tr>
              <td>${escapeHTML(finding.file)}</td>
              <td>${escapeHTML(finding.line)}</td>
              <td>${escapeHTML(finding.method)}</td>
              <td>${escapeHTML(finding.risk)}</td>
              <td>${escapeHTML(finding.replacement)}</td>
              <td>${finding.verified === true ? "Verified" : "Unverified"}</td>
            </tr>
          `).join("")}
        </table>

        <div class="warning">
          <b>Disclaimer:</b>
          Findings based on mock rules are simulated and
          have not been independently verified.
        </div>

        <p style="margin-top:40px;color:#64748b">
          Generated by CodeDrift AI — API Breaking-Change Guard
        </p>

        <script>
          window.onload = () => window.print();
        </script>
      </body>
      </html>
    `);

    report.document.close();
  };

  return (
    <div className="flex flex-wrap gap-3">
      <button
        onClick={downloadJSON}
        className="flex items-center gap-2 rounded-lg border border-border px-4 py-2 text-sm hover:bg-accent"
      >
        <Download size={16} />
        Download JSON
      </button>

      <button
        onClick={downloadPDF}
        className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm text-primary-foreground hover:opacity-90"
      >
        <FileText size={16} />
        Download PDF
      </button>
    </div>
  );
}
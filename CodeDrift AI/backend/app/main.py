import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.services.dependency_analyzer import analyze_dependencies
from app.services.github_service import clone_repository

from app.services.breaking_change_detector import (
    detect_breaking_changes,
    detect_verified_api_changes,
    load_breaking_changes,
)

from app.services.risk_analyzer import analyze_risks

from app.services.repository_scanner import (
    scan_repository,
    detect_project_type,
)


# --------------------------------------------------
# FastAPI Application
# --------------------------------------------------

app = FastAPI(
    title="CodeDrift AI",
    description=(
        "Autonomous API Breaking-Change "
        "and Dependency Degradation Guard"
    ),
    version="0.1.0",
)


# --------------------------------------------------
# CORS Configuration
# --------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8080",
        "http://127.0.0.1:8080",
        os.getenv("FRONTEND_URL", ""),
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------
# Request Model
# --------------------------------------------------

class ScanRequest(BaseModel):
    repo_url: str
    library: str | None = None
    old_version: str | None = None
    new_version: str | None = None


# --------------------------------------------------
# Add Dependency Context To Findings
# --------------------------------------------------

def enrich_findings(
    detected_findings,
    dependency,
    library,
    old_version,
    new_version,
):

    enriched_findings = []

    for finding in detected_findings:

        enriched = dict(finding)

        enriched.update({
            "library": library,
            "group_id": dependency.get("group_id"),
            "artifact_id": dependency.get("artifact_id"),
            "old_version": old_version,
            "new_version": new_version,
        })

        enriched_findings.append(enriched)

    return enriched_findings


# --------------------------------------------------
# Real Maven API Verification
# --------------------------------------------------

def run_api_verification(
    repo_path,
    dependency,
    old_version,
    new_version,
):

    group_id = dependency.get("group_id")
    artifact_id = dependency.get("artifact_id")

    # Skip dependencies without Maven coordinates
    if not group_id or not artifact_id:

        return [], None, "skipped"

    # Skip mock library
    if artifact_id == "example-library":

        return [], None, "skipped"

    try:

        api_findings = detect_verified_api_changes(
            repo_path,
            group_id,
            artifact_id,
            old_version,
            new_version,
        )

        return api_findings, None, "success"

    except Exception as error:

        verification_error = {
            "library": artifact_id,
            "old_version": old_version,
            "new_version": new_version,
            "error": str(error),
        }

        return [], verification_error, "failed"


# --------------------------------------------------
# Home Route
# --------------------------------------------------

@app.get("/")
def home():

    return {
        "message": "CodeDrift AI Backend is Running",
        "version": "0.1.0",
    }


# --------------------------------------------------
# Repository Scan Route
# --------------------------------------------------

@app.post("/scan")
def scan(data: ScanRequest):

    try:

        # 1. Clone GitHub repository

        repo_path = clone_repository(data.repo_url)

        # 2. Scan repository files

        files = scan_repository(repo_path)

        # 3. Detect project type

        project_type = detect_project_type(files)

        # 4. Extract dependencies

        dependencies = analyze_dependencies(
            repo_path,
            project_type
        )

        # 5. Load breaking-change rules

        rules = load_breaking_changes()

        findings = []

        api_verification_errors = []

        # Verification counters

        api_verifications_attempted = 0
        api_verifications_successful = 0
        api_verifications_failed = 0
        api_verifications_skipped = 0

        # Prevent repeated verification of same dependency

        verified_dependencies = set()

        # --------------------------------------------------
        # 6. Manual Breaking-Change Scan
        # --------------------------------------------------

        if (
            data.library
            and data.old_version
            and data.new_version
        ):

            matching_dependency = next(
                (
                    dependency
                    for dependency in dependencies
                    if (
                        dependency.get("artifact_id") == data.library
                        and dependency.get("version") == data.old_version
                    )
                ),
                None
            )

            if matching_dependency:

                # ------------------------------------------
                # Mock Rule Detection
                # ------------------------------------------

                detected = detect_breaking_changes(
                    repo_path,
                    data.library,
                    data.old_version,
                    data.new_version,
                )

                findings.extend(
                    enrich_findings(
                        detected,
                        matching_dependency,
                        data.library,
                        data.old_version,
                        data.new_version,
                    )
                )

                # ------------------------------------------
                # Real Maven API Verification
                # ------------------------------------------

                api_findings, verification_error, status = (
                    run_api_verification(
                        repo_path,
                        matching_dependency,
                        data.old_version,
                        data.new_version,
                    )
                )

                findings.extend(api_findings)

                if status == "success":

                    api_verifications_attempted += 1
                    api_verifications_successful += 1

                elif status == "failed":

                    api_verifications_attempted += 1
                    api_verifications_failed += 1

                elif status == "skipped":

                    api_verifications_skipped += 1

                if verification_error:

                    api_verification_errors.append(
                        verification_error
                    )

        # --------------------------------------------------
        # 7. Automatic Breaking-Change Scan
        # --------------------------------------------------

        else:

            for dependency in dependencies:

                artifact_id = dependency.get("artifact_id")
                group_id = dependency.get("group_id")
                current_version = dependency.get("version")

                # Skip dependencies without required details

                if not artifact_id or not current_version:
                    continue

                for rule in rules:

                    rule_artifact = rule.get("artifact_id")
                    rule_group = rule.get("group_id")
                    rule_old_version = rule.get("old_version")

                    # Match dependency against known rule

                    if (
                        rule_artifact == artifact_id
                        and rule_old_version == current_version
                        and (
                            not rule_group
                            or rule_group == group_id
                        )
                    ):

                        library = rule["library"]
                        old_version = rule["old_version"]
                        new_version = rule["new_version"]

                        # ----------------------------------
                        # Mock Rule Detection
                        # ----------------------------------

                        detected = detect_breaking_changes(
                            repo_path,
                            library,
                            old_version,
                            new_version,
                        )

                        findings.extend(
                            enrich_findings(
                                detected,
                                dependency,
                                library,
                                old_version,
                                new_version,
                            )
                        )

                        # ----------------------------------
                        # Real Maven API Verification
                        # ----------------------------------

                        verification_key = (
                            group_id,
                            artifact_id,
                            old_version,
                            new_version,
                        )

                        if verification_key not in verified_dependencies:

                            verified_dependencies.add(
                                verification_key
                            )

                            (
                                api_findings,
                                verification_error,
                                status
                            ) = run_api_verification(
                                repo_path,
                                dependency,
                                old_version,
                                new_version,
                            )

                            findings.extend(api_findings)

                            if status == "success":

                                api_verifications_attempted += 1
                                api_verifications_successful += 1

                            elif status == "failed":

                                api_verifications_attempted += 1
                                api_verifications_failed += 1

                            elif status == "skipped":

                                api_verifications_skipped += 1

                            if verification_error:

                                api_verification_errors.append(
                                    verification_error
                                )

        # --------------------------------------------------
        # 8. Analyze Risk Levels
        # --------------------------------------------------

        findings = analyze_risks(findings)

        # --------------------------------------------------
        # 9. Calculate Risk Summary
        # --------------------------------------------------

        risk_summary = {
            "HIGH": 0,
            "MEDIUM": 0,
            "LOW": 0,
        }

        for finding in findings:

            risk = finding.get("risk", "LOW")

            if risk in risk_summary:
                risk_summary[risk] += 1

        # --------------------------------------------------
        # 10. Calculate Verification Summary
        # --------------------------------------------------

        mock_findings = sum(
            1
            for finding in findings
            if finding.get("verified") is False
        )

        verified_findings = sum(
            1
            for finding in findings
            if finding.get("api_verified") is True
        )

        usage_verified_findings = sum(
            1
            for finding in findings
            if finding.get("usage_verified") is True
        )

        # Determine accurate verification message

        if api_verifications_failed > 0:

            verification_message = (
                "API verification completed with some errors."
            )

        elif api_verifications_successful > 0:

            verification_message = (
                "Real API verification completed successfully."
            )

        elif api_verifications_skipped > 0:

            verification_message = (
                "API verification was skipped for unsupported dependencies."
            )

        else:

            verification_message = (
                "No real API verification was performed. "
                "No matching supported dependency/version was found."
            )

        verification_summary = {

            "mock_findings": mock_findings,

            "verified_findings": verified_findings,

            "usage_verified_findings": usage_verified_findings,

            "api_verifications_attempted": (
                api_verifications_attempted
            ),

            "api_verifications_successful": (
                api_verifications_successful
            ),

            "api_verifications_failed": (
                api_verifications_failed
            ),

            "api_verifications_skipped": (
                api_verifications_skipped
            ),

            "api_verification_errors": len(
                api_verification_errors
            ),

            "message": verification_message,

        }

        # --------------------------------------------------
        # 11. Return Scan Results
        # --------------------------------------------------

        return {

            "message": "Repository analyzed successfully",

            "repository": data.repo_url,

            "project_type": project_type,

            "total_files": len(files),

            "total_dependencies": len(dependencies),

            "dependencies": dependencies,

            "total_breaking_changes": len(findings),

            "risk_summary": risk_summary,

            "verification_summary": verification_summary,

            "api_verification_errors": api_verification_errors,

            "breaking_changes": findings,

        }

    except Exception as error:

        raise HTTPException(
            status_code=400,
            detail=str(error),
        )
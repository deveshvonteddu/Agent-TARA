import os
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional, List
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import ReportRecord
from app.services.report_generator import ReportGenerationError, report_generator
from app.api.auth import get_current_user
from app.services.audit_service import AuditService

router = APIRouter(prefix="/reports", tags=["Reporting"])

class ReportGenerateRequest(BaseModel):
    report_type: str = "Executive" # Executive, Technical, Water Infrastructure, Electricity Infrastructure
    format: str = "PDF" # PDF, CSV
    title: Optional[str] = None

@router.get("")
def list_reports(db: Session = Depends(get_db)):
    """List previously generated formal security reports."""
    reports = db.query(ReportRecord).order_by(ReportRecord.generated_at.desc()).all()
    return reports

@router.post("/generate")
def generate_report(
    req: ReportGenerateRequest,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Generate new PDF or CSV security report from stored database records."""
    if req.format.upper() not in {"PDF", "CSV"}:
        raise HTTPException(422, detail="Report format must be PDF or CSV.")
    if req.report_type not in {"Executive", "Technical", "Water Infrastructure", "Electricity Infrastructure"}:
        raise HTTPException(422, detail="Unsupported report type.")
    if req.format.upper() == "CSV":
        csv_content = report_generator.generate_csv_findings_report(db, generated_by=current_user.username)
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=TARA_Findings_{req.report_type}.csv"}
        )
    
    # PDF generation
    try:
        file_path = report_generator.generate_pdf_report(db, report_type=req.report_type, generated_by=current_user.username)
    except ReportGenerationError as exc:
        raise HTTPException(500, detail=str(exc)) from exc

    AuditService.record_event(
        db,
        event_type="REPORT_GENERATED",
        actor=current_user.username,
        details={"report_type": req.report_type, "format": req.format, "file_path": file_path}
    )

    return {
        "success": True,
        "message": "Report generated successfully",
        "file_path": file_path,
        "filename": os.path.basename(file_path)
    }

@router.get("/{report_id}/download")
def download_report(report_id: str, db: Session = Depends(get_db)):
    """Download a generated PDF report file."""
    report = db.query(ReportRecord).filter(ReportRecord.id == report_id).first()
    if not report or not os.path.exists(report.file_path):
        raise HTTPException(status_code=404, detail="Report file not found on server")

    return FileResponse(
        path=report.file_path,
        media_type="application/pdf",
        filename=f"TARA_{report.report_type}_{report.id}.pdf"
    )

@router.get("/export/findings-csv")
def export_findings_csv(db: Session = Depends(get_db)):
    """Direct one-click export of all findings as CSV."""
    csv_data = report_generator.generate_csv_findings_report(db)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=TARA_Findings_Export.csv"}
    )

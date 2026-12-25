"""Free computer and server help HTTP surface."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from sqlalchemy import desc, select

from app.api.deps import CommittedDbSession, DbSession, get_current_user_id, require_auth
from app.db.models import ComputerHelpCommand, ComputerHelpReport, ComputerHelpUsage
from app.schemas.computer_help import (
    ComputerHelpCatalogPublic,
    ComputerHelpCheckPublic,
    ComputerHelpCheckRequest,
    ComputerHelpCleanupConfirmPublic,
    ComputerHelpCleanupConfirmRequest,
    ComputerHelpCleanupPreviewPublic,
    ComputerHelpCleanupPreviewRequest,
    ComputerHelpManifestPublic,
    ComputerHelpMePublic,
    ComputerHelpNodeRegister,
    ComputerHelpNodeRegistered,
    ComputerHelpOrderCreate,
    ComputerHelpOrderPublic,
    ComputerHelpReportCreate,
    ComputerHelpReportPublic,
    ComputerHelpUsagePublic,
)
from app.services import computer_help as svc
from app.services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/computer-help", tags=["Computer Help"])


async def require_computer_help_token(
    session: DbSession,
    x_computer_help_token: str | None = Header(default=None, alias="X-Computer-Help-Token"),
    x_computer_help_code: str | None = Header(default=None, alias="X-Computer-Help-Code"),
    token: str | None = Query(default=None),
    code: str | None = Query(default=None),
) -> ComputerHelpCommand:
    return await svc.resolve_command(
        session,
        code=(x_computer_help_code or code or "").strip(),
        token=(x_computer_help_token or token or "").strip(),
    )


@router.get("/catalog", response_model=ComputerHelpCatalogPublic)
async def computer_help_catalog():
    return ComputerHelpCatalogPublic(**svc.catalog())


@router.post("/orders", response_model=ComputerHelpOrderPublic, status_code=201)
async def create_computer_help_order(
    body: ComputerHelpOrderCreate,
    request: Request,
    session: DbSession,
    user_id: str = Depends(require_auth),
):
    raw = await svc.issue_access(
        session,
        user_id=user_id,
        target=body.target,
        api_base=svc.public_api_base(request),
    )
    return ComputerHelpOrderPublic(**raw)


@router.get("/me", response_model=ComputerHelpMePublic)
async def computer_help_me(
    request: Request,
    session: DbSession,
    user_id: str = Depends(require_auth),
):
    api_base = svc.public_api_base(request)
    issued = await svc.issue_access(session, user_id=user_id, target="computer", api_base=api_base)
    order = await svc.latest_access_order(session, user_id)
    latest_order = ComputerHelpOrderPublic(**issued) if order is not None else None
    report = (
        await session.execute(
            select(ComputerHelpReport)
            .where(ComputerHelpReport.user_id == user_id)
            .order_by(desc(ComputerHelpReport.created_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    usage_rows = (
        await session.execute(
            select(ComputerHelpUsage, ComputerHelpCommand.command_code)
            .outerjoin(ComputerHelpCommand, ComputerHelpCommand.id == ComputerHelpUsage.command_id)
            .where(ComputerHelpUsage.user_id == user_id)
            .order_by(desc(ComputerHelpUsage.created_at))
            .limit(50)
        )
    ).all()
    return ComputerHelpMePublic(
        has_access=order is not None,
        paid=False,
        latest_order=latest_order,
        earn=svc.earning_status(),
        latest_report=ComputerHelpReportPublic(**svc.report_public(report)) if report is not None else None,
        usage=[
            ComputerHelpUsagePublic(
                id=str(row.id),
                command_code=command_code,
                action=row.action,
                os_name=row.os_name,
                source=row.source,
                created_at=row.created_at,
            )
            for row, command_code in usage_rows
        ],
    )


@router.post("/check", response_model=ComputerHelpCheckPublic)
async def computer_help_check(
    body: ComputerHelpCheckRequest,
    session: DbSession,
    user_id: str = Depends(require_auth),
):
    order = await svc.require_access(session, user_id)
    command = await svc.command_for_order(session, str(order.id))
    result = svc.evaluate_check(body.target, body.facts)
    await svc.record_usage(
        session,
        user_id=user_id,
        action="site_check",
        source="site",
        command=command,
        details={"target": body.target, "summary": result["summary"]},
    )
    return ComputerHelpCheckPublic(**result)


@router.post("/cleanup/preview", response_model=ComputerHelpCleanupPreviewPublic)
async def computer_help_cleanup_preview(
    body: ComputerHelpCleanupPreviewRequest,
    session: DbSession,
    user_id: str = Depends(require_auth),
):
    order = await svc.require_access(session, user_id)
    command = await svc.command_for_order(session, str(order.id))
    preview = svc.preview_cleanup(body.candidates)
    await svc.record_usage(
        session,
        user_id=user_id,
        action="cleanup_preview",
        source="site",
        command=command,
        details={"preview_id": preview["preview_id"], "items": len(preview["items"])},
    )
    return ComputerHelpCleanupPreviewPublic(**preview)


@router.post("/cleanup/confirm", response_model=ComputerHelpCleanupConfirmPublic)
async def computer_help_cleanup_confirm(
    body: ComputerHelpCleanupConfirmRequest,
    session: DbSession,
    user_id: str = Depends(require_auth),
):
    order = await svc.require_access(session, user_id)
    command = await svc.command_for_order(session, str(order.id))
    preview = {"preview_id": body.preview_id, "items": []}
    result = svc.confirm_cleanup(preview, confirm=body.confirm, phrase=body.confirm_phrase)
    await svc.record_usage(
        session,
        user_id=user_id,
        action="cleanup_confirm",
        source="site",
        command=command,
        details={"preview_id": body.preview_id},
    )
    return ComputerHelpCleanupConfirmPublic(**result)


@router.get("/install/{os_name}")
async def computer_help_install(
    os_name: str,
    request: Request,
    session: DbSession,
    command: ComputerHelpCommand = Depends(require_computer_help_token),
):
    if os_name not in {"windows", "linux", "macos"}:
        raise HTTPException(status_code=404, detail="Unknown operating system")
    api_base = svc.public_api_base(request)
    sources = svc.download_sources(api_base)
    script = svc.install_script(os_name, api_base, command.command_code, command.run_token, sources)
    await svc.record_usage(
        session,
        user_id=str(command.user_id),
        action="install_download",
        source="command",
        command=command,
        os_name=os_name,
        details={"sources": sources},
    )
    media = "text/plain" if os_name == "windows" else "text/x-shellscript"
    return Response(content=script, media_type=media)


async def _command_for_installer(
    session: DbSession,
    user_id: str | None,
    code: str | None,
    token: str | None,
) -> ComputerHelpCommand:
    if (code or "").strip() and (token or "").strip():
        return await svc.resolve_command(session, code=code.strip(), token=token.strip())
    if not user_id:
        raise HTTPException(status_code=401, detail="Sign in or use a personal installer token")
    order = await svc.require_access(session, user_id)
    command = await svc.command_for_order(session, str(order.id))
    if command is None:
        raise HTTPException(status_code=404, detail="Installer command is missing")
    return command


@router.get("/installer/{os_name}")
async def computer_help_installer(
    os_name: str,
    request: Request,
    session: DbSession,
    user_id: str | None = Depends(get_current_user_id),
    token: str | None = Query(default=None),
    code: str | None = Query(default=None),
):
    if os_name not in {"windows", "linux", "macos"}:
        raise HTTPException(status_code=404, detail="Unknown operating system")
    command = await _command_for_installer(session, user_id, code, token)
    api_base = svc.public_api_base(request)
    sources = svc.download_sources(api_base)
    payload = svc.installer_file(os_name, api_base, command.command_code, command.run_token, sources)
    filename = svc.installer_filename(os_name, command.command_code)
    await svc.record_usage(
        session,
        user_id=str(command.user_id),
        action="installer_download",
        source="site" if user_id else "command",
        command=command,
        os_name=os_name,
        details={"filename": filename, "sources": sources},
    )
    media = "text/plain" if os_name == "windows" else "text/x-shellscript"
    return Response(
        content=payload,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/files/{name}")
async def computer_help_file(
    name: str,
    session: DbSession,
    command: ComputerHelpCommand = Depends(require_computer_help_token),
):
    payload, media = svc.file_bytes(name)
    await svc.record_usage(
        session,
        user_id=str(command.user_id),
        action="file_download",
        source="command",
        command=command,
        details={"file": name},
    )
    return Response(content=payload, media_type=media)


@router.post("/nodes", response_model=ComputerHelpNodeRegistered, status_code=201)
async def computer_help_register_node(
    body: ComputerHelpNodeRegister,
    session: CommittedDbSession,
    response: Response,
    command: ComputerHelpCommand = Depends(require_computer_help_token),
):
    response.headers["Cache-Control"] = "private, no-store"
    await enforce_rate_limit(
        key=f"computer-help-node:{command.user_id}", limit=10, window_seconds=60
    )
    registered = await svc.register_node_for_command(session, command, body.name)
    return ComputerHelpNodeRegistered(**registered)


@router.get("/manifest", response_model=ComputerHelpManifestPublic)
async def computer_help_manifest(
    request: Request,
    session: DbSession,
    command: ComputerHelpCommand = Depends(require_computer_help_token),
):
    raw = await svc.manifest_for(session, command, svc.public_api_base(request))
    await svc.record_usage(
        session,
        user_id=str(command.user_id),
        action="manifest",
        source="command",
        command=command,
    )
    return ComputerHelpManifestPublic(**raw)


@router.post("/reports", response_model=ComputerHelpReportPublic)
async def computer_help_submit_report(
    body: ComputerHelpReportCreate,
    session: DbSession,
    command: ComputerHelpCommand = Depends(require_computer_help_token),
):
    row = await svc.save_report(
        session,
        user_id=str(command.user_id),
        target=body.target,
        os_name=body.os_name,
        facts=body.facts,
        check=body.check,
        cleanup=body.cleanup,
        command=command,
        source="command",
    )
    return ComputerHelpReportPublic(**svc.report_public(row))


@router.post("/reports/site", response_model=ComputerHelpReportPublic)
async def computer_help_site_report(
    body: ComputerHelpReportCreate,
    session: DbSession,
    user_id: str = Depends(require_auth),
):
    order = await svc.require_access(session, user_id)
    command = await svc.command_for_order(session, str(order.id))
    row = await svc.save_report(
        session,
        user_id=user_id,
        target=body.target,
        os_name=body.os_name,
        facts=body.facts,
        check=body.check,
        cleanup=body.cleanup,
        command=command,
        source="site",
    )
    return ComputerHelpReportPublic(**svc.report_public(row))

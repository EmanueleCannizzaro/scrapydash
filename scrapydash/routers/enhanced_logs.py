# coding: utf-8
"""
Enhanced Log Management API Router with Logfire Integration

Provides REST API endpoints for enterprise-grade log management:
- Multi-server log aggregation and real-time streaming
- Advanced log filtering and search capabilities
- Log archiving and compression with retention policies
- Real-time WebSocket streaming with logfire observability
- Structured log parsing and data extraction
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from fastapi import APIRouter, Request, HTTPException, Depends, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
import json
import io
import logfire

from ..auth import get_current_user_optional
from ..services.log_aggregator import (
    EnhancedLogAggregator, LogEntry, LogFilter, LogStatistics,
    LogLevel, LogSource, LogFormat, LogArchiveFormat
)

# Configure logfire for this router (optional)
try:
    logfire.configure()
    logger = logfire.get_logger(__name__)
    LOGFIRE_ENABLED = True
except Exception:
    # Fallback to standard logging if logfire is not configured
    import logging
    logger = logging.getLogger(__name__)
    LOGFIRE_ENABLED = False

router = APIRouter(tags=["Enhanced Logs"])
templates = Jinja2Templates(directory="scrapydash/templates")

# Global log aggregator instance
log_aggregator = EnhancedLogAggregator(
    scrapyd_servers=["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
    log_directory="logs",
    archive_directory="logs/archive",
    max_memory_entries=50000,
    archive_retention_days=90
)

# Start aggregation background task
_aggregation_task = None

# ==================== PYDANTIC MODELS ====================

class LogFilterRequest(BaseModel):
    """Request model for log filtering"""
    servers: Optional[List[str]] = Field(None, description="Filter by servers")
    projects: Optional[List[str]] = Field(None, description="Filter by projects")
    spiders: Optional[List[str]] = Field(None, description="Filter by spiders")
    levels: Optional[List[LogLevel]] = Field(None, description="Filter by log levels")
    sources: Optional[List[LogSource]] = Field(None, description="Filter by log sources")
    start_time: Optional[datetime] = Field(None, description="Start time for filtering")
    end_time: Optional[datetime] = Field(None, description="End time for filtering")
    search_query: Optional[str] = Field(None, description="Text search query")
    job_ids: Optional[List[str]] = Field(None, description="Filter by job IDs")
    limit: int = Field(100, ge=1, le=10000, description="Maximum number of results")
    offset: int = Field(0, ge=0, description="Offset for pagination")


class LogArchiveRequest(BaseModel):
    """Request model for creating log archives"""
    name: str = Field(..., min_length=1, max_length=100, description="Archive name")
    filter_criteria: LogFilterRequest = Field(..., description="Filter criteria for archive")
    format: LogArchiveFormat = Field(LogArchiveFormat.GZIP, description="Archive compression format")


class LogExportRequest(BaseModel):
    """Request model for log export"""
    filter_criteria: LogFilterRequest = Field(..., description="Filter criteria for export")
    format: LogFormat = Field(LogFormat.JSON, description="Export format")


class LogStreamRequest(BaseModel):
    """Request model for real-time log streaming"""
    filter_criteria: Optional[LogFilterRequest] = Field(None, description="Filter criteria for stream")


# ==================== LOG SEARCH & FILTERING API ====================

@router.post("/api/v2/logs/search/")
async def search_logs(
    filter_request: LogFilterRequest,
    user=Depends(get_current_user_optional)
):
    """Search logs with advanced filtering"""
    try:
        if LOGFIRE_ENABLED:
            logfire.info("Log search requested",
                        user=user.get("username") if user else "anonymous",
                        search_query=filter_request.search_query,
                        limit=filter_request.limit)

        # Convert request to filter criteria
        filter_criteria = LogFilter(
            servers=filter_request.servers,
            projects=filter_request.projects,
            spiders=filter_request.spiders,
            levels=filter_request.levels,
            sources=filter_request.sources,
            start_time=filter_request.start_time,
            end_time=filter_request.end_time,
            search_query=filter_request.search_query,
            job_ids=filter_request.job_ids,
            limit=filter_request.limit,
            offset=filter_request.offset
        )

        logs = await log_aggregator.search_logs(filter_criteria)

        # Convert log entries to response format
        log_entries = []
        for log in logs:
            log_entries.append({
                "id": log.id,
                "timestamp": log.timestamp.isoformat(),
                "level": log.level.value,
                "source": log.source.value,
                "server": log.server,
                "project": log.project,
                "spider": log.spider,
                "job_id": log.job_id,
                "message": log.message,
                "parsed_data": log.parsed_data,
                "line_number": log.line_number
            })

        return {
            "logs": log_entries,
            "total_found": len(log_entries),
            "filter_criteria": filter_request.dict(exclude_none=True),
            "has_more": len(log_entries) == filter_request.limit
        }

    except Exception as e:
        logger.error("Error searching logs", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to search logs")


@router.get("/api/v2/logs/statistics/")
async def get_log_statistics(
    servers: Optional[str] = None,
    projects: Optional[str] = None,
    spiders: Optional[str] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    user=Depends(get_current_user_optional)
):
    """Get aggregated log statistics"""
    try:
        filter_criteria = None

        if any([servers, projects, spiders, start_time, end_time]):
            filter_criteria = LogFilter(
                servers=servers.split(",") if servers else None,
                projects=projects.split(",") if projects else None,
                spiders=spiders.split(",") if spiders else None,
                start_time=start_time,
                end_time=end_time,
                limit=10000  # High limit for statistics
            )

        stats = await log_aggregator.get_log_statistics(filter_criteria)

        return {
            "total_entries": stats.total_entries,
            "entries_by_level": dict(stats.entries_by_level),
            "entries_by_source": dict(stats.entries_by_source),
            "entries_by_server": dict(stats.entries_by_server),
            "time_range": {
                "start": stats.time_range["start"].isoformat(),
                "end": stats.time_range["end"].isoformat()
            },
            "top_errors": [
                {
                    "message": error["message"],
                    "server": error["server"],
                    "spider": error["spider"],
                    "count": error["count"],
                    "last_seen": error["timestamp"].isoformat()
                }
                for error in stats.top_errors
            ],
            "processing_rate": stats.processing_rate
        }

    except Exception as e:
        logger.error("Error getting log statistics", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to get log statistics")


@router.get("/api/v2/logs/recent/")
async def get_recent_logs(
    limit: int = 100,
    level: Optional[LogLevel] = None,
    server: Optional[str] = None,
    user=Depends(get_current_user_optional)
):
    """Get most recent log entries"""
    try:
        filter_criteria = LogFilter(
            servers=[server] if server else None,
            levels=[level] if level else None,
            limit=limit
        )

        logs = await log_aggregator.search_logs(filter_criteria)

        return {
            "logs": [
                {
                    "id": log.id,
                    "timestamp": log.timestamp.isoformat(),
                    "level": log.level.value,
                    "server": log.server,
                    "project": log.project,
                    "spider": log.spider,
                    "message": log.message[:200] + "..." if len(log.message) > 200 else log.message
                }
                for log in logs
            ],
            "total_count": len(logs)
        }

    except Exception as e:
        logger.error("Error getting recent logs", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to get recent logs")


# ==================== LOG EXPORT API ====================

@router.post("/api/v2/logs/export/")
async def export_logs(
    export_request: LogExportRequest,
    user=Depends(get_current_user_optional)
):
    """Export logs in specified format"""
    try:
        if LOGFIRE_ENABLED:
            logfire.info("Log export requested",
                        user=user.get("username") if user else "anonymous",
                        format=export_request.format.value)

        filter_criteria = LogFilter(**export_request.filter_criteria.dict(exclude_none=True))
        export_data = await log_aggregator.export_logs(filter_criteria, export_request.format)

        if export_request.format == LogFormat.JSON:
            filename = f"logs_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            content = json.dumps(export_data, indent=2, default=str)
            media_type = "application/json"

        elif export_request.format == LogFormat.TEXT:
            filename = f"logs_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            content = export_data.get("content", "")
            media_type = "text/plain"

        else:
            raise HTTPException(status_code=400, detail="Unsupported export format")

        return StreamingResponse(
            io.StringIO(content),
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error exporting logs", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to export logs")


# ==================== LOG ARCHIVING API ====================

@router.post("/api/v2/logs/archives/")
async def create_log_archive(
    archive_request: LogArchiveRequest,
    user=Depends(get_current_user_optional)
):
    """Create compressed log archive"""
    try:
        if LOGFIRE_ENABLED:
            logfire.info("Log archive creation requested",
                        user=user.get("username") if user else "anonymous",
                        archive_name=archive_request.name,
                        format=archive_request.format.value)

        filter_criteria = LogFilter(**archive_request.filter_criteria.dict(exclude_none=True))
        archive = await log_aggregator.create_archive(
            archive_request.name,
            filter_criteria,
            archive_request.format
        )

        return {
            "archive_id": archive.id,
            "name": archive.name,
            "file_path": archive.file_path,
            "format": archive.format.value,
            "entry_count": archive.entry_count,
            "original_size": archive.original_size,
            "compressed_size": archive.compressed_size,
            "compression_ratio": f"{(1 - archive.compressed_size/archive.original_size)*100:.1f}%",
            "time_range": {
                "start": archive.time_range["start"].isoformat(),
                "end": archive.time_range["end"].isoformat()
            },
            "checksum": archive.checksum,
            "created_at": archive.created_at.isoformat()
        }

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Error creating log archive", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to create log archive")


@router.get("/api/v2/logs/aggregation/status/")
async def get_aggregation_status(
    user=Depends(get_current_user_optional)
):
    """Get log aggregation system status"""
    try:
        return {
            "status": "running" if _aggregation_task and not _aggregation_task.done() else "stopped",
            "active_streams": len(log_aggregator.active_streams),
            "websocket_connections": len(log_aggregator.websocket_connections),
            "memory_entries": len(log_aggregator.memory_logs),
            "max_memory_entries": log_aggregator.max_memory_entries,
            "configured_servers": log_aggregator.scrapyd_servers,
            "processing_metrics": {
                "entries_processed": log_aggregator.processing_metrics["entries_processed"],
                "processing_rate": log_aggregator.stats.processing_rate,
                "uptime_seconds": (
                    datetime.utcnow() - log_aggregator.processing_metrics["processing_start"]
                ).total_seconds()
            }
        }

    except Exception as e:
        logger.error("Error getting aggregation status", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to get aggregation status")


@router.post("/api/v2/logs/aggregation/start/")
async def start_log_aggregation(
    user=Depends(get_current_user_optional)
):
    """Start log aggregation system"""
    global _aggregation_task

    try:
        if _aggregation_task and not _aggregation_task.done():
            return {"message": "Log aggregation is already running"}

        _aggregation_task = asyncio.create_task(log_aggregator.start_aggregation())

        if LOGFIRE_ENABLED:
            logfire.info("Log aggregation started",
                        user=user.get("username") if user else "anonymous")

        return {"message": "Log aggregation started successfully"}

    except Exception as e:
        logger.error("Error starting log aggregation", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to start log aggregation")


@router.post("/api/v2/logs/aggregation/stop/")
async def stop_log_aggregation(
    user=Depends(get_current_user_optional)
):
    """Stop log aggregation system"""
    global _aggregation_task

    try:
        if not _aggregation_task or _aggregation_task.done():
            return {"message": "Log aggregation is not running"}

        await log_aggregator.stop_aggregation()

        if _aggregation_task:
            _aggregation_task.cancel()
            try:
                await _aggregation_task
            except asyncio.CancelledError:
                pass

        if LOGFIRE_ENABLED:
            logfire.info("Log aggregation stopped",
                        user=user.get("username") if user else "anonymous")

        return {"message": "Log aggregation stopped successfully"}

    except Exception as e:
        logger.error("Error stopping log aggregation", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to stop log aggregation")


# ==================== REAL-TIME WEBSOCKET STREAMING ====================

@router.websocket("/ws/logs/")
async def websocket_log_stream(websocket: WebSocket):
    """WebSocket endpoint for real-time log streaming"""
    await websocket.accept()
    log_aggregator.add_websocket_connection(websocket)

    if LOGFIRE_ENABLED:
        logfire.info("WebSocket log stream connection established")

    try:
        while True:
            try:
                # Wait for client message (filter criteria)
                message = await websocket.receive_text()
                data = json.loads(message)

                if data.get("type") == "subscribe":
                    filter_data = data.get("filter", {})

                    # Convert to filter criteria
                    filter_criteria = LogFilter(**filter_data) if filter_data else None

                    # Start streaming logs
                    async for log_entry in log_aggregator.stream_logs(filter_criteria):
                        await websocket.send_json({
                            "type": "log_entry",
                            "data": {
                                "id": log_entry.id,
                                "timestamp": log_entry.timestamp.isoformat(),
                                "level": log_entry.level.value,
                                "source": log_entry.source.value,
                                "server": log_entry.server,
                                "project": log_entry.project,
                                "spider": log_entry.spider,
                                "job_id": log_entry.job_id,
                                "message": log_entry.message,
                                "parsed_data": log_entry.parsed_data
                            }
                        })

            except WebSocketDisconnect:
                break
            except json.JSONDecodeError:
                await websocket.send_json({
                    "type": "error",
                    "message": "Invalid JSON in message"
                })
            except Exception as e:
                await websocket.send_json({
                    "type": "error",
                    "message": f"Error processing request: {str(e)}"
                })
                logger.error("Error in WebSocket log stream", error=str(e))

    except WebSocketDisconnect:
        pass
    finally:
        log_aggregator.remove_websocket_connection(websocket)
        if LOGFIRE_ENABLED:
            logfire.info("WebSocket log stream connection closed")


# ==================== WEB INTERFACE ROUTES ====================

@router.get("/1/logs/advanced/", response_class=HTMLResponse)
async def enhanced_logs_page(
    request: Request,
    user=Depends(get_current_user_optional)
):
    """Enhanced log management interface"""
    try:
        # Get recent log statistics
        stats = await log_aggregator.get_log_statistics()

        # Get recent logs for display
        recent_logs = await log_aggregator.search_logs(LogFilter(limit=50))

        # Get aggregation status
        aggregation_status = {
            "running": _aggregation_task and not _aggregation_task.done(),
            "active_streams": len(log_aggregator.active_streams),
            "websocket_connections": len(log_aggregator.websocket_connections),
            "memory_entries": len(log_aggregator.memory_logs)
        }

        context = {
            "request": request,
            "title": "Enhanced Log Management",
            "statistics": {
                "total_entries": stats.total_entries,
                "entries_by_level": dict(stats.entries_by_level),
                "entries_by_source": dict(stats.entries_by_source),
                "entries_by_server": dict(stats.entries_by_server),
                "processing_rate": stats.processing_rate,
                "top_errors": [
                    {
                        "message": error["message"][:100] + "..." if len(error["message"]) > 100 else error["message"],
                        "server": error["server"],
                        "spider": error["spider"],
                        "count": error["count"]
                    }
                    for error in stats.top_errors[:10]
                ]
            },
            "recent_logs": [
                {
                    "id": log.id,
                    "timestamp": log.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
                    "level": log.level.value,
                    "source": log.source.value,
                    "server": log.server,
                    "project": log.project or "N/A",
                    "spider": log.spider or "N/A",
                    "message": log.message[:200] + "..." if len(log.message) > 200 else log.message
                }
                for log in recent_logs[:20]
            ],
            "aggregation_status": aggregation_status,
            "log_levels": [level.value for level in LogLevel],
            "log_sources": [source.value for source in LogSource],
            "export_formats": [format.value for format in LogFormat],
            "archive_formats": [format.value for format in LogArchiveFormat],
            "configured_servers": log_aggregator.scrapyd_servers,
            # Flask compatibility context
            "g": type('FlaskG', (), {
                'SCRAPYDASH_VERSION': '1.6.0',
                'SCRAPYD_SERVERS_PUBLIC_URLS': log_aggregator.scrapyd_servers,
                'DAEMONSTATUS_REFRESH_INTERVAL': 300,
                'api_base_url': '/api',
                'websocket_url': '/ws'
            })(),
            "url_for": lambda endpoint, **kwargs: f"/{endpoint}/",
            "get_flashed_messages": lambda: []
        }

        return templates.TemplateResponse("enhanced_logs.html", context)

    except Exception as e:
        logger.error("Error rendering enhanced logs page", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to load enhanced logs page")


# Auto-start aggregation when module loads
async def _auto_start_aggregation():
    """Auto-start log aggregation"""
    global _aggregation_task
    try:
        _aggregation_task = asyncio.create_task(log_aggregator.start_aggregation())
        if LOGFIRE_ENABLED:
            logfire.info("Auto-started log aggregation system")
    except Exception as e:
        logger.error("Failed to auto-start log aggregation", error=str(e))

# Schedule auto-start for when the event loop is available
def _schedule_auto_start():
    try:
        loop = asyncio.get_event_loop()
        loop.create_task(_auto_start_aggregation())
    except RuntimeError:
        # Event loop not running yet, will be started by FastAPI
        pass

# Auto-start when module is imported
_schedule_auto_start()
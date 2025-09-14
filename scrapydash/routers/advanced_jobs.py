# coding: utf-8
"""
Advanced Job Management API Router

Provides REST API endpoints for enterprise-grade job management:
- Job templates CRUD operations
- Bulk job operations
- Job dependency management
- Advanced scheduling and queuing
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from fastapi import APIRouter, Request, HTTPException, Depends, Form, File, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from ..auth import get_current_user_optional
from ..services.advanced_job_manager import (
    AdvancedJobManager, JobTemplate, JobDependency, BulkOperationResult,
    JobPriority, JobDependencyType, BulkOperationType
)

logger = logging.getLogger(__name__)

router = APIRouter()
templates = Jinja2Templates(directory="scrapydash/templates")

# Global job manager instance
job_manager = AdvancedJobManager(
    scrapyd_servers=["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"]
)

# ==================== PYDANTIC MODELS ====================

class JobTemplateRequest(BaseModel):
    """Request model for creating/updating job templates"""
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field("", max_length=500)
    project: str = Field(..., min_length=1)
    spider: str = Field(..., min_length=1)
    default_settings: Dict[str, Any] = Field(default_factory=dict)
    default_args: Dict[str, str] = Field(default_factory=dict)
    schedule_expression: Optional[str] = None
    priority: JobPriority = JobPriority.NORMAL
    tags: List[str] = Field(default_factory=list)


class JobTemplateResponse(BaseModel):
    """Response model for job templates"""
    id: str
    name: str
    description: str
    project: str
    spider: str
    default_settings: Dict[str, Any]
    default_args: Dict[str, str]
    schedule_expression: Optional[str]
    priority: JobPriority
    tags: List[str]
    created_by: str
    created_at: datetime


class BulkOperationRequest(BaseModel):
    """Request model for bulk operations"""
    operation_type: BulkOperationType
    job_ids: List[str] = Field(..., min_items=1)
    options: Dict[str, Any] = Field(default_factory=dict)


class JobDependencyRequest(BaseModel):
    """Request model for creating job dependencies"""
    parent_job_id: str
    child_job_id: str
    dependency_type: JobDependencyType
    condition: Optional[str] = None
    delay_seconds: int = Field(0, ge=0)


class ScheduleJobRequest(BaseModel):
    """Request model for scheduling jobs"""
    template_id: str
    schedule_time: datetime
    args_override: Dict[str, str] = Field(default_factory=dict)
    settings_override: Dict[str, Any] = Field(default_factory=dict)


class CronJobRequest(BaseModel):
    """Request model for creating cron jobs"""
    template_id: str
    cron_expression: str
    timezone: str = "UTC"
    max_instances: int = Field(1, ge=1, le=10)


# ==================== JOB TEMPLATES API ====================

@router.post("/api/v2/jobs/templates/", response_model=JobTemplateResponse)
async def create_job_template(
    template_data: JobTemplateRequest,
    user=Depends(get_current_user_optional)
):
    """Create a new job template"""
    try:
        template = await job_manager.create_job_template(template_data.dict())
        return JobTemplateResponse(**template.__dict__)

    except Exception as e:
        logger.error(f"Error creating job template: {e}")
        raise HTTPException(status_code=500, detail="Failed to create job template")


@router.get("/api/v2/jobs/templates/", response_model=List[JobTemplateResponse])
async def list_job_templates(
    tags: Optional[str] = None,
    project: Optional[str] = None,
    user=Depends(get_current_user_optional)
):
    """List job templates with optional filtering"""
    try:
        tag_list = tags.split(",") if tags else None
        templates = await job_manager.list_job_templates(tags=tag_list, project=project)

        return [JobTemplateResponse(**template.__dict__) for template in templates]

    except Exception as e:
        logger.error(f"Error listing job templates: {e}")
        raise HTTPException(status_code=500, detail="Failed to list job templates")


@router.get("/api/v2/jobs/templates/{template_id}", response_model=JobTemplateResponse)
async def get_job_template(
    template_id: str,
    user=Depends(get_current_user_optional)
):
    """Get job template by ID"""
    try:
        template = await job_manager.get_job_template(template_id)
        if not template:
            raise HTTPException(status_code=404, detail="Job template not found")

        return JobTemplateResponse(**template.__dict__)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting job template {template_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to get job template")


@router.put("/api/v2/jobs/templates/{template_id}", response_model=JobTemplateResponse)
async def update_job_template(
    template_id: str,
    updates: JobTemplateRequest,
    user=Depends(get_current_user_optional)
):
    """Update existing job template"""
    try:
        template = await job_manager.update_job_template(template_id, updates.dict(exclude_unset=True))
        if not template:
            raise HTTPException(status_code=404, detail="Job template not found")

        return JobTemplateResponse(**template.__dict__)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating job template {template_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to update job template")


@router.delete("/api/v2/jobs/templates/{template_id}")
async def delete_job_template(
    template_id: str,
    user=Depends(get_current_user_optional)
):
    """Delete job template"""
    try:
        success = await job_manager.delete_job_template(template_id)
        if not success:
            raise HTTPException(status_code=404, detail="Job template not found")

        return {"message": "Job template deleted successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting job template {template_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete job template")


# ==================== BULK OPERATIONS API ====================

@router.post("/api/v2/jobs/bulk/")
async def start_bulk_operation(
    operation_data: BulkOperationRequest,
    user=Depends(get_current_user_optional)
):
    """Start bulk operation on multiple jobs"""
    try:
        operation_id = await job_manager.start_bulk_operation(
            operation_data.operation_type,
            operation_data.job_ids,
            operation_data.options
        )

        return {
            "operation_id": operation_id,
            "message": f"Started bulk {operation_data.operation_type.value} operation",
            "total_jobs": len(operation_data.job_ids)
        }

    except Exception as e:
        logger.error(f"Error starting bulk operation: {e}")
        raise HTTPException(status_code=500, detail="Failed to start bulk operation")


@router.get("/api/v2/jobs/bulk/{operation_id}")
async def get_bulk_operation_status(
    operation_id: str,
    user=Depends(get_current_user_optional)
):
    """Get status of bulk operation"""
    try:
        result = await job_manager.get_bulk_operation_status(operation_id)
        if not result:
            raise HTTPException(status_code=404, detail="Bulk operation not found")

        return {
            "operation_id": result.operation_id,
            "operation_type": result.operation_type.value,
            "status": "completed" if result.completed_at else "running",
            "total_jobs": result.total_jobs,
            "successful_jobs": result.successful_jobs,
            "failed_jobs": result.failed_jobs,
            "started_at": result.started_at,
            "completed_at": result.completed_at,
            "job_results": result.job_results,
            "errors": result.errors
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting bulk operation status {operation_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to get operation status")


# ==================== JOB DEPENDENCIES API ====================

@router.post("/api/v2/jobs/dependencies/")
async def create_job_dependency(
    dependency_data: JobDependencyRequest,
    user=Depends(get_current_user_optional)
):
    """Create job dependency relationship"""
    try:
        dependency = await job_manager.create_job_dependency(
            dependency_data.parent_job_id,
            dependency_data.child_job_id,
            dependency_data.dependency_type,
            dependency_data.condition,
            dependency_data.delay_seconds
        )

        return {
            "dependency_id": dependency.id,
            "parent_job_id": dependency.parent_job_id,
            "child_job_id": dependency.child_job_id,
            "dependency_type": dependency.dependency_type.value,
            "condition": dependency.condition,
            "delay_seconds": dependency.delay_seconds,
            "created_at": dependency.created_at
        }

    except Exception as e:
        logger.error(f"Error creating job dependency: {e}")
        raise HTTPException(status_code=500, detail="Failed to create job dependency")


@router.get("/api/v2/jobs/{job_id}/dependencies/")
async def get_job_dependencies(
    job_id: str,
    user=Depends(get_current_user_optional)
):
    """Get all dependencies for a job"""
    try:
        dependencies = await job_manager.get_job_dependencies(job_id)

        return {
            "job_id": job_id,
            "dependencies": [
                {
                    "dependency_id": dep.id,
                    "parent_job_id": dep.parent_job_id,
                    "child_job_id": dep.child_job_id,
                    "dependency_type": dep.dependency_type.value,
                    "condition": dep.condition,
                    "delay_seconds": dep.delay_seconds,
                    "created_at": dep.created_at
                }
                for dep in dependencies
            ]
        }

    except Exception as e:
        logger.error(f"Error getting job dependencies for {job_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to get job dependencies")


# ==================== JOB SCHEDULING API ====================

@router.post("/api/v2/jobs/schedule/")
async def schedule_job_from_template(
    schedule_data: ScheduleJobRequest,
    user=Depends(get_current_user_optional)
):
    """Schedule a job from template"""
    try:
        job_id = await job_manager.schedule_job_from_template(
            schedule_data.template_id,
            schedule_data.schedule_time,
            schedule_data.args_override,
            schedule_data.settings_override
        )

        return {
            "job_id": job_id,
            "template_id": schedule_data.template_id,
            "scheduled_time": schedule_data.schedule_time,
            "message": "Job scheduled successfully"
        }

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error scheduling job: {e}")
        raise HTTPException(status_code=500, detail="Failed to schedule job")


@router.get("/api/v2/jobs/scheduled/")
async def get_scheduled_jobs(
    limit: int = 50,
    status: Optional[str] = None,
    user=Depends(get_current_user_optional)
):
    """Get scheduled jobs from queue"""
    try:
        jobs = await job_manager.get_scheduled_jobs(limit=limit, status=status)

        return {
            "scheduled_jobs": [
                {
                    "job_id": job["job_id"],
                    "template_id": job["template_id"],
                    "project": job["project"],
                    "spider": job["spider"],
                    "scheduled_time": job["scheduled_time"],
                    "priority": job["priority"].value,
                    "status": job["status"],
                    "created_at": job["created_at"]
                }
                for job in jobs
            ],
            "total": len(jobs)
        }

    except Exception as e:
        logger.error(f"Error getting scheduled jobs: {e}")
        raise HTTPException(status_code=500, detail="Failed to get scheduled jobs")


@router.post("/api/v2/jobs/cron/")
async def create_cron_job(
    cron_data: CronJobRequest,
    user=Depends(get_current_user_optional)
):
    """Create recurring job with cron expression"""
    try:
        cron_job_id = await job_manager.create_cron_job(
            cron_data.template_id,
            cron_data.cron_expression,
            cron_data.timezone,
            cron_data.max_instances
        )

        return {
            "cron_job_id": cron_job_id,
            "template_id": cron_data.template_id,
            "cron_expression": cron_data.cron_expression,
            "timezone": cron_data.timezone,
            "message": "Cron job created successfully"
        }

    except Exception as e:
        logger.error(f"Error creating cron job: {e}")
        raise HTTPException(status_code=500, detail="Failed to create cron job")


# ==================== JOB ANALYTICS API ====================

@router.get("/api/v2/jobs/statistics/")
async def get_job_statistics(
    days: int = 30,
    user=Depends(get_current_user_optional)
):
    """Get job execution statistics"""
    try:
        stats = await job_manager.get_job_statistics(days=days)
        return stats

    except Exception as e:
        logger.error(f"Error getting job statistics: {e}")
        raise HTTPException(status_code=500, detail="Failed to get job statistics")


@router.post("/api/v2/jobs/export/")
async def export_job_data(
    format: str = "json",
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    user=Depends(get_current_user_optional)
):
    """Export job data for analysis"""
    try:
        date_range = None
        if start_date and end_date:
            date_range = (start_date, end_date)

        export_info = await job_manager.export_job_data(
            format=format,
            date_range=date_range
        )

        return export_info

    except Exception as e:
        logger.error(f"Error exporting job data: {e}")
        raise HTTPException(status_code=500, detail="Failed to export job data")


# ==================== WEB INTERFACE ROUTES ====================

@router.get("/1/jobs/advanced/", response_class=HTMLResponse)
async def advanced_job_management_page(
    request: Request,
    user=Depends(get_current_user_optional)
):
    """Advanced job management interface"""
    try:
        # Get job templates for the interface
        templates = await job_manager.list_job_templates()

        # Get scheduled jobs
        scheduled_jobs = await job_manager.get_scheduled_jobs(limit=20)

        # Get job statistics
        stats = await job_manager.get_job_statistics(days=7)

        context = {
            "request": request,
            "title": "Advanced Job Management",
            "templates": [template.__dict__ for template in templates],
            "scheduled_jobs": scheduled_jobs,
            "statistics": stats,
            "job_priorities": [p.value for p in JobPriority],
            "dependency_types": [d.value for d in JobDependencyType],
            "operation_types": [o.value for o in BulkOperationType],
            # Flask compatibility context
            "g": type('FlaskG', (), {
                'SCRAPYDASH_VERSION': '1.6.0',
                'SCRAPYD_SERVERS_PUBLIC_URLS': ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
                'DAEMONSTATUS_REFRESH_INTERVAL': 300,
                'api_base_url': '/api',
                'websocket_url': '/ws'
            })(),
            "url_for": lambda endpoint, **kwargs: f"/{endpoint}/",
            "get_flashed_messages": lambda: []
        }

        return templates.TemplateResponse("advanced_job_management.html", context)

    except Exception as e:
        logger.error(f"Error rendering advanced job management page: {e}")
        raise HTTPException(status_code=500, detail="Failed to load advanced job management page")


@router.get("/1/jobs/templates/", response_class=HTMLResponse)
async def job_templates_page(
    request: Request,
    user=Depends(get_current_user_optional)
):
    """Job templates management interface"""
    try:
        templates = await job_manager.list_job_templates()

        context = {
            "request": request,
            "title": "Job Templates",
            "templates": [template.__dict__ for template in templates],
            "job_priorities": [p.value for p in JobPriority],
            # Flask compatibility context
            "g": type('FlaskG', (), {
                'SCRAPYDASH_VERSION': '1.6.0',
                'SCRAPYD_SERVERS_PUBLIC_URLS': ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
                'DAEMONSTATUS_REFRESH_INTERVAL': 300,
                'api_base_url': '/api',
                'websocket_url': '/ws'
            })(),
            "url_for": lambda endpoint, **kwargs: f"/{endpoint}/",
            "get_flashed_messages": lambda: []
        }

        return templates.TemplateResponse("job_templates.html", context)

    except Exception as e:
        logger.error(f"Error rendering job templates page: {e}")
        raise HTTPException(status_code=500, detail="Failed to load job templates page")
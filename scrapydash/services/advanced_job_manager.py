# coding: utf-8
"""
Advanced Job Management System

Provides enterprise-grade job management capabilities including:
- Bulk job operations (start/stop/cancel multiple spiders)
- Job dependency management (sequential job execution)
- Job templates and presets
- Advanced scheduling with cron expressions
- Job queuing and priority management
"""

import asyncio
import logging
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Union
from enum import Enum
from dataclasses import dataclass, asdict
import croniter
from croniter import croniter
import uuid

from ..database import SessionLocal
from ..models_fastapi import JobInstance, JobExecution

logger = logging.getLogger(__name__)


class JobPriority(Enum):
    """Job execution priority levels"""
    LOW = 1
    NORMAL = 2
    HIGH = 3
    URGENT = 4
    CRITICAL = 5


class JobDependencyType(Enum):
    """Job dependency relationship types"""
    SEQUENTIAL = "sequential"  # Jobs must run in order
    PARALLEL = "parallel"     # Jobs can run simultaneously
    CONDITIONAL = "conditional"  # Jobs run based on previous job status


class BulkOperationType(Enum):
    """Types of bulk operations supported"""
    START = "start"
    STOP = "stop"
    CANCEL = "cancel"
    PAUSE = "pause"
    RESUME = "resume"
    DELETE = "delete"


@dataclass
class JobTemplate:
    """Job template configuration"""
    id: str
    name: str
    description: str
    project: str
    spider: str
    default_settings: Dict[str, Any]
    default_args: Dict[str, str]
    schedule_expression: Optional[str] = None
    priority: JobPriority = JobPriority.NORMAL
    tags: List[str] = None
    created_by: str = "system"
    created_at: datetime = None

    def __post_init__(self):
        if self.tags is None:
            self.tags = []
        if self.created_at is None:
            self.created_at = datetime.utcnow()
        if not self.id:
            self.id = str(uuid.uuid4())


@dataclass
class JobDependency:
    """Job dependency configuration"""
    id: str
    parent_job_id: str
    child_job_id: str
    dependency_type: JobDependencyType
    condition: Optional[str] = None  # Condition for conditional dependencies
    delay_seconds: int = 0  # Delay before starting child job
    created_at: datetime = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()
        if not self.id:
            self.id = str(uuid.uuid4())


@dataclass
class BulkOperationResult:
    """Result of a bulk operation"""
    operation_id: str
    operation_type: BulkOperationType
    total_jobs: int
    successful_jobs: int
    failed_jobs: int
    job_results: List[Dict[str, Any]]
    started_at: datetime
    completed_at: Optional[datetime] = None
    errors: List[str] = None

    def __post_init__(self):
        if self.errors is None:
            self.errors = []
        if self.completed_at is None:
            self.completed_at = datetime.utcnow()


class AdvancedJobManager:
    """
    Advanced job management system with enterprise features
    """

    def __init__(self, scrapyd_servers: List[str] = None):
        self.scrapyd_servers = scrapyd_servers or []
        self.job_templates: Dict[str, JobTemplate] = {}
        self.job_dependencies: Dict[str, List[JobDependency]] = {}
        self.job_queue: List[Dict[str, Any]] = []
        self.active_bulk_operations: Dict[str, BulkOperationResult] = {}
        self._load_templates()

    def _load_templates(self):
        """Load job templates from database or file system"""
        # Mock templates for now - in production would load from database
        default_templates = [
            JobTemplate(
                id="web-scraper-basic",
                name="Basic Web Scraper",
                description="Standard web scraping template with common settings",
                project="default",
                spider="web_spider",
                default_settings={
                    "DOWNLOAD_DELAY": 1,
                    "CONCURRENT_REQUESTS": 16,
                    "COOKIES_ENABLED": True,
                    "ROBOTSTXT_OBEY": True
                },
                default_args={
                    "start_urls": "",
                    "output_format": "json"
                },
                tags=["web", "basic", "standard"]
            ),
            JobTemplate(
                id="ecommerce-scraper",
                name="E-commerce Product Scraper",
                description="Optimized template for e-commerce product data extraction",
                project="ecommerce",
                spider="product_spider",
                default_settings={
                    "DOWNLOAD_DELAY": 2,
                    "CONCURRENT_REQUESTS": 8,
                    "COOKIES_ENABLED": True,
                    "USER_AGENT": "Mozilla/5.0 (compatible; ProductBot/1.0)"
                },
                default_args={
                    "category_urls": "",
                    "extract_images": "true",
                    "price_monitoring": "false"
                },
                tags=["ecommerce", "products", "monitoring"]
            ),
            JobTemplate(
                id="news-aggregator",
                name="News Article Aggregator",
                description="Template for news article collection and analysis",
                project="news",
                spider="news_spider",
                default_settings={
                    "DOWNLOAD_DELAY": 0.5,
                    "CONCURRENT_REQUESTS": 32,
                    "COOKIES_ENABLED": False
                },
                default_args={
                    "news_sources": "",
                    "date_range": "7d",
                    "language": "en"
                },
                schedule_expression="0 */6 * * *",  # Every 6 hours
                tags=["news", "media", "scheduled"]
            )
        ]

        for template in default_templates:
            self.job_templates[template.id] = template

    # ==================== JOB TEMPLATE MANAGEMENT ====================

    async def create_job_template(self, template_data: Dict[str, Any]) -> JobTemplate:
        """Create a new job template"""
        try:
            template = JobTemplate(
                id=template_data.get("id", str(uuid.uuid4())),
                name=template_data["name"],
                description=template_data.get("description", ""),
                project=template_data["project"],
                spider=template_data["spider"],
                default_settings=template_data.get("default_settings", {}),
                default_args=template_data.get("default_args", {}),
                schedule_expression=template_data.get("schedule_expression"),
                priority=JobPriority(template_data.get("priority", JobPriority.NORMAL.value)),
                tags=template_data.get("tags", []),
                created_by=template_data.get("created_by", "system")
            )

            self.job_templates[template.id] = template
            logger.info(f"Created job template: {template.name} ({template.id})")

            return template

        except Exception as e:
            logger.error(f"Error creating job template: {e}")
            raise

    async def get_job_template(self, template_id: str) -> Optional[JobTemplate]:
        """Get job template by ID"""
        return self.job_templates.get(template_id)

    async def list_job_templates(self,
                                tags: Optional[List[str]] = None,
                                project: Optional[str] = None) -> List[JobTemplate]:
        """List job templates with optional filtering"""
        templates = list(self.job_templates.values())

        if tags:
            templates = [t for t in templates if any(tag in t.tags for tag in tags)]

        if project:
            templates = [t for t in templates if t.project == project]

        return sorted(templates, key=lambda x: x.name)

    async def update_job_template(self, template_id: str,
                                 updates: Dict[str, Any]) -> Optional[JobTemplate]:
        """Update existing job template"""
        template = self.job_templates.get(template_id)
        if not template:
            return None

        # Update template fields
        for field, value in updates.items():
            if hasattr(template, field):
                setattr(template, field, value)

        logger.info(f"Updated job template: {template.name}")
        return template

    async def delete_job_template(self, template_id: str) -> bool:
        """Delete job template"""
        if template_id in self.job_templates:
            del self.job_templates[template_id]
            logger.info(f"Deleted job template: {template_id}")
            return True
        return False

    # ==================== BULK JOB OPERATIONS ====================

    async def start_bulk_operation(self,
                                  operation_type: BulkOperationType,
                                  job_ids: List[str],
                                  options: Dict[str, Any] = None) -> str:
        """Start a bulk operation on multiple jobs"""
        operation_id = str(uuid.uuid4())
        options = options or {}

        bulk_result = BulkOperationResult(
            operation_id=operation_id,
            operation_type=operation_type,
            total_jobs=len(job_ids),
            successful_jobs=0,
            failed_jobs=0,
            job_results=[],
            started_at=datetime.utcnow()
        )

        self.active_bulk_operations[operation_id] = bulk_result

        # Start background task for bulk operation
        asyncio.create_task(self._execute_bulk_operation(operation_id, job_ids, options))

        logger.info(f"Started bulk operation {operation_type.value} for {len(job_ids)} jobs")
        return operation_id

    async def _execute_bulk_operation(self,
                                     operation_id: str,
                                     job_ids: List[str],
                                     options: Dict[str, Any]):
        """Execute bulk operation in background"""
        try:
            bulk_result = self.active_bulk_operations[operation_id]

            # Execute operation for each job
            for job_id in job_ids:
                try:
                    result = await self._execute_single_job_operation(
                        bulk_result.operation_type, job_id, options
                    )

                    bulk_result.job_results.append({
                        "job_id": job_id,
                        "success": result["success"],
                        "message": result.get("message", ""),
                        "error": result.get("error")
                    })

                    if result["success"]:
                        bulk_result.successful_jobs += 1
                    else:
                        bulk_result.failed_jobs += 1

                except Exception as e:
                    bulk_result.failed_jobs += 1
                    bulk_result.errors.append(f"Job {job_id}: {str(e)}")
                    bulk_result.job_results.append({
                        "job_id": job_id,
                        "success": False,
                        "error": str(e)
                    })

            bulk_result.completed_at = datetime.utcnow()

            logger.info(f"Completed bulk operation {operation_id}: "
                       f"{bulk_result.successful_jobs}/{bulk_result.total_jobs} successful")

        except Exception as e:
            logger.error(f"Error in bulk operation {operation_id}: {e}")
            bulk_result.errors.append(f"Operation failed: {str(e)}")

    async def _execute_single_job_operation(self,
                                          operation_type: BulkOperationType,
                                          job_id: str,
                                          options: Dict[str, Any]) -> Dict[str, Any]:
        """Execute operation on a single job"""
        try:
            # Mock implementation - in production would interact with Scrapyd API
            if operation_type == BulkOperationType.START:
                return {"success": True, "message": f"Started job {job_id}"}
            elif operation_type == BulkOperationType.STOP:
                return {"success": True, "message": f"Stopped job {job_id}"}
            elif operation_type == BulkOperationType.CANCEL:
                return {"success": True, "message": f"Cancelled job {job_id}"}
            elif operation_type == BulkOperationType.PAUSE:
                return {"success": True, "message": f"Paused job {job_id}"}
            elif operation_type == BulkOperationType.RESUME:
                return {"success": True, "message": f"Resumed job {job_id}"}
            elif operation_type == BulkOperationType.DELETE:
                return {"success": True, "message": f"Deleted job {job_id}"}
            else:
                return {"success": False, "error": f"Unknown operation: {operation_type}"}

        except Exception as e:
            return {"success": False, "error": str(e)}

    async def get_bulk_operation_status(self, operation_id: str) -> Optional[BulkOperationResult]:
        """Get status of bulk operation"""
        return self.active_bulk_operations.get(operation_id)

    # ==================== JOB DEPENDENCY MANAGEMENT ====================

    async def create_job_dependency(self,
                                   parent_job_id: str,
                                   child_job_id: str,
                                   dependency_type: JobDependencyType,
                                   condition: Optional[str] = None,
                                   delay_seconds: int = 0) -> JobDependency:
        """Create job dependency relationship"""
        dependency = JobDependency(
            id=str(uuid.uuid4()),
            parent_job_id=parent_job_id,
            child_job_id=child_job_id,
            dependency_type=dependency_type,
            condition=condition,
            delay_seconds=delay_seconds
        )

        if parent_job_id not in self.job_dependencies:
            self.job_dependencies[parent_job_id] = []

        self.job_dependencies[parent_job_id].append(dependency)

        logger.info(f"Created job dependency: {parent_job_id} -> {child_job_id}")
        return dependency

    async def get_job_dependencies(self, job_id: str) -> List[JobDependency]:
        """Get all dependencies for a job"""
        return self.job_dependencies.get(job_id, [])

    async def trigger_dependent_jobs(self, completed_job_id: str, job_status: str):
        """Trigger dependent jobs when a job completes"""
        dependencies = await self.get_job_dependencies(completed_job_id)

        for dependency in dependencies:
            should_trigger = False

            if dependency.dependency_type == JobDependencyType.SEQUENTIAL:
                should_trigger = job_status in ["finished", "completed"]
            elif dependency.dependency_type == JobDependencyType.CONDITIONAL:
                should_trigger = self._evaluate_condition(dependency.condition, job_status)

            if should_trigger:
                # Schedule dependent job with delay if specified
                if dependency.delay_seconds > 0:
                    asyncio.create_task(
                        self._delayed_job_trigger(dependency.child_job_id, dependency.delay_seconds)
                    )
                else:
                    await self._trigger_job(dependency.child_job_id)

    def _evaluate_condition(self, condition: Optional[str], job_status: str) -> bool:
        """Evaluate conditional dependency"""
        if not condition:
            return job_status == "finished"

        # Simple condition evaluation - in production would support complex expressions
        if condition == "success":
            return job_status in ["finished", "completed"]
        elif condition == "failure":
            return job_status in ["failed", "cancelled"]
        elif condition == "any":
            return True
        else:
            return job_status == condition

    async def _delayed_job_trigger(self, job_id: str, delay_seconds: int):
        """Trigger job after delay"""
        await asyncio.sleep(delay_seconds)
        await self._trigger_job(job_id)

    async def _trigger_job(self, job_id: str):
        """Trigger a specific job"""
        logger.info(f"Triggering dependent job: {job_id}")
        # Implementation would start the job via Scrapyd API

    # ==================== JOB QUEUING & SCHEDULING ====================

    async def schedule_job_from_template(self,
                                        template_id: str,
                                        schedule_time: datetime,
                                        args_override: Dict[str, str] = None,
                                        settings_override: Dict[str, Any] = None) -> str:
        """Schedule a job from template"""
        template = await self.get_job_template(template_id)
        if not template:
            raise ValueError(f"Template not found: {template_id}")

        job_id = str(uuid.uuid4())

        # Merge template args with overrides
        final_args = template.default_args.copy()
        if args_override:
            final_args.update(args_override)

        final_settings = template.default_settings.copy()
        if settings_override:
            final_settings.update(settings_override)

        scheduled_job = {
            "job_id": job_id,
            "template_id": template_id,
            "project": template.project,
            "spider": template.spider,
            "args": final_args,
            "settings": final_settings,
            "scheduled_time": schedule_time,
            "priority": template.priority,
            "created_at": datetime.utcnow(),
            "status": "scheduled"
        }

        self.job_queue.append(scheduled_job)

        logger.info(f"Scheduled job from template {template_id} at {schedule_time}")
        return job_id

    async def get_scheduled_jobs(self,
                                limit: int = 50,
                                status: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get scheduled jobs from queue"""
        jobs = self.job_queue.copy()

        if status:
            jobs = [job for job in jobs if job["status"] == status]

        # Sort by priority (higher first), then by scheduled time
        jobs.sort(key=lambda x: (-x["priority"].value, x["scheduled_time"]))

        return jobs[:limit]

    async def process_job_queue(self):
        """Process scheduled jobs that are ready to run"""
        current_time = datetime.utcnow()
        ready_jobs = [
            job for job in self.job_queue
            if job["status"] == "scheduled" and job["scheduled_time"] <= current_time
        ]

        for job in ready_jobs:
            try:
                # Start the job
                await self._start_scheduled_job(job)
                job["status"] = "running"
                job["started_at"] = current_time

            except Exception as e:
                logger.error(f"Error starting scheduled job {job['job_id']}: {e}")
                job["status"] = "failed"
                job["error"] = str(e)

    async def _start_scheduled_job(self, job: Dict[str, Any]):
        """Start a scheduled job"""
        logger.info(f"Starting scheduled job {job['job_id']}")
        # Implementation would start job via Scrapyd API

    # ==================== CRON SCHEDULING ====================

    async def create_cron_job(self,
                             template_id: str,
                             cron_expression: str,
                             timezone: str = "UTC",
                             max_instances: int = 1) -> str:
        """Create a recurring job with cron expression"""
        try:
            # Validate cron expression
            croniter(cron_expression)

            cron_job_id = str(uuid.uuid4())

            # Mock storage - in production would store in database
            cron_job = {
                "id": cron_job_id,
                "template_id": template_id,
                "cron_expression": cron_expression,
                "timezone": timezone,
                "max_instances": max_instances,
                "active": True,
                "next_run": self._get_next_run_time(cron_expression),
                "created_at": datetime.utcnow(),
                "total_runs": 0,
                "successful_runs": 0,
                "failed_runs": 0
            }

            logger.info(f"Created cron job {cron_job_id} with expression: {cron_expression}")
            return cron_job_id

        except Exception as e:
            logger.error(f"Error creating cron job: {e}")
            raise

    def _get_next_run_time(self, cron_expression: str) -> datetime:
        """Get next run time for cron expression"""
        try:
            cron = croniter(cron_expression, datetime.utcnow())
            return cron.get_next(datetime)
        except Exception:
            return datetime.utcnow() + timedelta(hours=1)

    # ==================== ANALYTICS & REPORTING ====================

    async def get_job_statistics(self,
                                days: int = 30) -> Dict[str, Any]:
        """Get job execution statistics"""
        # Mock statistics - in production would query database
        return {
            "total_jobs": 1250,
            "successful_jobs": 1100,
            "failed_jobs": 120,
            "cancelled_jobs": 30,
            "average_duration_minutes": 25.4,
            "success_rate": 88.0,
            "most_active_templates": [
                {"template_id": "web-scraper-basic", "usage_count": 450},
                {"template_id": "ecommerce-scraper", "usage_count": 380},
                {"template_id": "news-aggregator", "usage_count": 220}
            ],
            "peak_hours": [9, 10, 14, 15, 16],
            "resource_utilization": {
                "cpu_avg": 65.2,
                "memory_avg": 78.1,
                "network_avg": 45.8
            }
        }

    async def export_job_data(self,
                             format: str = "json",
                             date_range: Optional[tuple] = None) -> Dict[str, Any]:
        """Export job data for analysis"""
        # Implementation would export actual job data
        return {
            "export_format": format,
            "date_range": date_range,
            "total_records": 1250,
            "export_url": f"/api/v2/jobs/export/{uuid.uuid4()}.{format}",
            "expires_at": datetime.utcnow() + timedelta(hours=24)
        }
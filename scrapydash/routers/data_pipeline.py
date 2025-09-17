"""
Data Pipeline API Router

This module provides FastAPI endpoints for the advanced data processing pipeline system.
Supports real-time data streaming, transformation, validation, enrichment, and export.

Author: Claude Code Assistant
Date: September 2025
Phase: 4 B3 - Advanced Data Processing Pipeline
"""

import json
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Union
from fastapi import APIRouter, HTTPException, BackgroundTasks, Query, Body, File, UploadFile
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel, Field, validator
from enum import Enum
import tempfile
import csv
import io
import zipfile

try:
    import logfire
    HAS_LOGFIRE = True
except ImportError:
    HAS_LOGFIRE = False
    # import logging
    logger = logging.getLogger(__name__)

from ..services.data_pipeline import (
    DataPipelineProcessor, DataSource, DataValidationRule, DataTransformation,
    DataEnrichment, ExportFormat, ValidationSeverity, PipelineStatus,
    ValidationResult, ProcessingStats, data_pipeline_processor
)

router = APIRouter(prefix="/api/v2/data-pipeline", tags=["Data Pipeline"])

# === Pydantic Models for API ===

class PipelineConfigModel(BaseModel):
    """Pipeline configuration model"""
    pipeline_name: str = Field(..., description="Name of the pipeline")
    max_queue_size: int = Field(10000, description="Maximum queue size", ge=100, le=100000)
    batch_size: int = Field(100, description="Processing batch size", ge=1, le=1000)
    processing_interval: float = Field(1.0, description="Processing interval in seconds", ge=0.1, le=60.0)
    enable_quality_monitoring: bool = Field(True, description="Enable quality monitoring")
    enable_enrichment: bool = Field(True, description="Enable data enrichment")

class DataIngestionModel(BaseModel):
    """Data ingestion model"""
    data: Union[Dict[str, Any], List[Dict[str, Any]]] = Field(..., description="Data to ingest")
    source_type: str = Field("api", description="Source type identifier")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")
    priority: int = Field(1, description="Processing priority", ge=1, le=10)

class ValidationRuleModel(BaseModel):
    """Validation rule model"""
    rule_id: str = Field(..., description="Unique rule identifier")
    field_path: str = Field(..., description="JSON path to field")
    rule_type: str = Field(..., description="Validation rule type")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Rule parameters")
    severity: ValidationSeverity = Field(ValidationSeverity.ERROR, description="Validation severity")
    description: Optional[str] = Field(None, description="Rule description")

class TransformationModel(BaseModel):
    """Data transformation model"""
    transformation_id: str = Field(..., description="Unique transformation identifier")
    operation: str = Field(..., description="Transformation operation")
    source_field: str = Field(..., description="Source field path")
    target_field: Optional[str] = Field(None, description="Target field path")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Transformation parameters")
    condition: Optional[str] = Field(None, description="Conditional expression")

class EnrichmentModel(BaseModel):
    """Data enrichment model"""
    enrichment_id: str = Field(..., description="Unique enrichment identifier")
    enrichment_type: str = Field(..., description="Enrichment type")
    target_field: str = Field(..., description="Target field for enrichment")
    source_fields: List[str] = Field(..., description="Source fields for enrichment")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Enrichment parameters")

class ExportRequestModel(BaseModel):
    """Export request model"""
    format: ExportFormat = Field(..., description="Export format")
    filters: Optional[Dict[str, Any]] = Field(None, description="Data filters")
    fields: Optional[List[str]] = Field(None, description="Fields to export")
    limit: Optional[int] = Field(None, description="Maximum records", ge=1, le=100000)
    compression: bool = Field(False, description="Enable compression")

class StreamingConfigModel(BaseModel):
    """Real-time streaming configuration"""
    stream_name: str = Field(..., description="Stream identifier")
    batch_size: int = Field(100, description="Streaming batch size", ge=1, le=1000)
    interval_seconds: float = Field(1.0, description="Streaming interval", ge=0.1, le=60.0)
    include_metadata: bool = Field(True, description="Include processing metadata")
    format: str = Field("json", description="Streaming format")

# === Pipeline Management Endpoints ===

@router.get("/status")
async def get_pipeline_status():
    """Get current pipeline status and statistics"""
    try:
        if HAS_LOGFIRE:
            with logfire.span("get_pipeline_status"):
                return await _get_pipeline_status()
        else:
            return await _get_pipeline_status()
    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error getting pipeline status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting pipeline status: {str(e)}")

async def _get_pipeline_status():
    """Internal status retrieval"""
    stats = await data_pipeline_processor.get_processing_stats()

    return {
        "pipeline_name": data_pipeline_processor.pipeline_name,
        "status": data_pipeline_processor.status.value,
        "is_running": data_pipeline_processor.is_running,
        "uptime_seconds": (datetime.now() - data_pipeline_processor.start_time).total_seconds() if data_pipeline_processor.start_time else 0,
        "queues": {
            "ingestion": len(data_pipeline_processor.ingestion_queue),
            "processing": len(data_pipeline_processor.processing_queue),
            "export": len(data_pipeline_processor.export_queue)
        },
        "statistics": {
            "total_processed": stats.total_processed,
            "total_validated": stats.total_validated,
            "total_transformed": stats.total_transformed,
            "total_enriched": stats.total_enriched,
            "total_exported": stats.total_exported,
            "total_errors": stats.total_errors,
            "processing_rate": stats.processing_rate,
            "error_rate": stats.error_rate,
            "average_processing_time": stats.average_processing_time
        },
        "configuration": {
            "max_queue_size": data_pipeline_processor.ingestion_queue.maxlen,
            "batch_size": getattr(data_pipeline_processor, 'batch_size', 100),
            "validation_rules": len(data_pipeline_processor.validation_rules),
            "transformations": len(data_pipeline_processor.transformations),
            "enrichments": len(data_pipeline_processor.enrichments)
        }
    }

@router.post("/start")
async def start_pipeline(background_tasks: BackgroundTasks, config: Optional[PipelineConfigModel] = None):
    """Start the data processing pipeline"""
    try:
        if data_pipeline_processor.is_running:
            return {"message": "Pipeline is already running", "status": data_pipeline_processor.status.value}

        if config:
            # Apply configuration changes
            data_pipeline_processor.pipeline_name = config.pipeline_name
            data_pipeline_processor.batch_size = config.batch_size
            data_pipeline_processor.processing_interval = config.processing_interval
            data_pipeline_processor.enable_quality_monitoring = config.enable_quality_monitoring
            data_pipeline_processor.enable_enrichment = config.enable_enrichment

        background_tasks.add_task(data_pipeline_processor.start_processing)

        if HAS_LOGFIRE:
            logfire.info("Data pipeline started", pipeline_name=data_pipeline_processor.pipeline_name)
        else:
            logger.info(f"Data pipeline started: {data_pipeline_processor.pipeline_name}")

        return {
            "message": "Pipeline started successfully",
            "pipeline_name": data_pipeline_processor.pipeline_name,
            "status": PipelineStatus.RUNNING.value
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error starting pipeline: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error starting pipeline: {str(e)}")

@router.post("/stop")
async def stop_pipeline():
    """Stop the data processing pipeline"""
    try:
        if not data_pipeline_processor.is_running:
            return {"message": "Pipeline is not running", "status": data_pipeline_processor.status.value}

        await data_pipeline_processor.stop_processing()

        if HAS_LOGFIRE:
            logfire.info("Data pipeline stopped", pipeline_name=data_pipeline_processor.pipeline_name)
        else:
            logger.info(f"Data pipeline stopped: {data_pipeline_processor.pipeline_name}")

        return {
            "message": "Pipeline stopped successfully",
            "pipeline_name": data_pipeline_processor.pipeline_name,
            "status": data_pipeline_processor.status.value
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error stopping pipeline: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error stopping pipeline: {str(e)}")

@router.post("/configure")
async def configure_pipeline(config: PipelineConfigModel):
    """Configure pipeline parameters"""
    try:
        # Update pipeline configuration
        data_pipeline_processor.pipeline_name = config.pipeline_name
        data_pipeline_processor.batch_size = config.batch_size
        data_pipeline_processor.processing_interval = config.processing_interval
        data_pipeline_processor.enable_quality_monitoring = config.enable_quality_monitoring
        data_pipeline_processor.enable_enrichment = config.enable_enrichment

        # Resize queues if needed (requires restart)
        current_max_size = data_pipeline_processor.ingestion_queue.maxlen
        if config.max_queue_size != current_max_size and data_pipeline_processor.is_running:
            return {
                "message": "Configuration updated (queue resize requires restart)",
                "restart_required": True,
                "changes": config.dict()
            }

        if HAS_LOGFIRE:
            logfire.info("Pipeline configured", config=config.dict())

        return {
            "message": "Pipeline configured successfully",
            "restart_required": False,
            "configuration": config.dict()
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error configuring pipeline: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error configuring pipeline: {str(e)}")

# === Data Ingestion Endpoints ===

@router.post("/ingest")
async def ingest_data(data_request: DataIngestionModel):
    """Ingest data into the processing pipeline"""
    try:
        # Prepare data for ingestion
        if isinstance(data_request.data, list):
            ingested_count = 0
            for item in data_request.data:
                source = DataSource(
                    data=item,
                    source_type=data_request.source_type,
                    metadata=data_request.metadata or {},
                    priority=data_request.priority,
                    timestamp=datetime.now()
                )
                await data_pipeline_processor.ingest_data(source)
                ingested_count += 1
        else:
            source = DataSource(
                data=data_request.data,
                source_type=data_request.source_type,
                metadata=data_request.metadata or {},
                priority=data_request.priority,
                timestamp=datetime.now()
            )
            await data_pipeline_processor.ingest_data(source)
            ingested_count = 1

        if HAS_LOGFIRE:
            logfire.info("Data ingested", count=ingested_count, source_type=data_request.source_type)

        return {
            "message": "Data ingested successfully",
            "ingested_count": ingested_count,
            "queue_size": len(data_pipeline_processor.ingestion_queue),
            "source_type": data_request.source_type
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error ingesting data: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error ingesting data: {str(e)}")

@router.post("/ingest/file")
async def ingest_file(file: UploadFile = File(...), source_type: str = "file", priority: int = 1):
    """Ingest data from uploaded file (JSON, CSV, JSONL)"""
    try:
        content = await file.read()

        # Parse file based on extension
        filename = file.filename.lower()
        if filename.endswith('.json'):
            data = json.loads(content.decode('utf-8'))
        elif filename.endswith('.csv'):
            # Parse CSV to list of dictionaries
            csv_reader = csv.DictReader(io.StringIO(content.decode('utf-8')))
            data = list(csv_reader)
        elif filename.endswith('.jsonl'):
            # Parse JSONL (JSON Lines)
            lines = content.decode('utf-8').strip().split('\n')
            data = [json.loads(line) for line in lines if line.strip()]
        else:
            raise HTTPException(status_code=400, detail="Unsupported file format. Use JSON, CSV, or JSONL")

        # Ingest parsed data
        data_request = DataIngestionModel(
            data=data,
            source_type=source_type,
            metadata={"filename": file.filename, "file_size": len(content)},
            priority=priority
        )

        return await ingest_data(data_request)

    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON format: {str(e)}")
    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error ingesting file: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error ingesting file: {str(e)}")

@router.get("/queues")
async def get_queue_status():
    """Get current queue status and contents preview"""
    try:
        # Get queue sizes
        ingestion_size = len(data_pipeline_processor.ingestion_queue)
        processing_size = len(data_pipeline_processor.processing_queue)
        export_size = len(data_pipeline_processor.export_queue)

        # Get preview of queue contents (first 5 items)
        ingestion_preview = []
        if ingestion_size > 0:
            for i, item in enumerate(list(data_pipeline_processor.ingestion_queue)[:5]):
                ingestion_preview.append({
                    "source_type": item.source_type,
                    "timestamp": item.timestamp.isoformat(),
                    "priority": item.priority,
                    "data_size": len(str(item.data))
                })

        return {
            "queues": {
                "ingestion": {
                    "size": ingestion_size,
                    "max_size": data_pipeline_processor.ingestion_queue.maxlen,
                    "utilization": ingestion_size / data_pipeline_processor.ingestion_queue.maxlen if data_pipeline_processor.ingestion_queue.maxlen else 0,
                    "preview": ingestion_preview
                },
                "processing": {
                    "size": processing_size,
                    "max_size": data_pipeline_processor.processing_queue.maxlen,
                    "utilization": processing_size / data_pipeline_processor.processing_queue.maxlen if data_pipeline_processor.processing_queue.maxlen else 0
                },
                "export": {
                    "size": export_size,
                    "max_size": data_pipeline_processor.export_queue.maxlen,
                    "utilization": export_size / data_pipeline_processor.export_queue.maxlen if data_pipeline_processor.export_queue.maxlen else 0
                }
            },
            "total_items": ingestion_size + processing_size + export_size,
            "pipeline_status": data_pipeline_processor.status.value
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error getting queue status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting queue status: {str(e)}")

# === Validation Management Endpoints ===

@router.get("/validation/rules")
async def get_validation_rules():
    """Get all configured validation rules"""
    try:
        rules = []
        for rule in data_pipeline_processor.validation_rules:
            rules.append({
                "rule_id": rule.rule_id,
                "field_path": rule.field_path,
                "rule_type": rule.rule_type,
                "parameters": rule.parameters,
                "severity": rule.severity.value,
                "description": rule.description,
                "created_at": rule.created_at.isoformat() if rule.created_at else None
            })

        return {
            "validation_rules": rules,
            "total_rules": len(rules)
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error getting validation rules: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting validation rules: {str(e)}")

@router.post("/validation/rules")
async def add_validation_rule(rule: ValidationRuleModel):
    """Add a new validation rule"""
    try:
        # Check if rule already exists
        existing_rule = next((r for r in data_pipeline_processor.validation_rules if r.rule_id == rule.rule_id), None)
        if existing_rule:
            raise HTTPException(status_code=400, detail=f"Validation rule with ID '{rule.rule_id}' already exists")

        # Create validation rule
        validation_rule = DataValidationRule(
            rule_id=rule.rule_id,
            field_path=rule.field_path,
            rule_type=rule.rule_type,
            parameters=rule.parameters,
            severity=rule.severity,
            description=rule.description
        )

        data_pipeline_processor.add_validation_rule(validation_rule)

        if HAS_LOGFIRE:
            logfire.info("Validation rule added", rule_id=rule.rule_id, rule_type=rule.rule_type)

        return {
            "message": "Validation rule added successfully",
            "rule_id": rule.rule_id,
            "total_rules": len(data_pipeline_processor.validation_rules)
        }

    except HTTPException:
        raise
    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error adding validation rule: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error adding validation rule: {str(e)}")

@router.delete("/validation/rules/{rule_id}")
async def remove_validation_rule(rule_id: str):
    """Remove a validation rule"""
    try:
        data_pipeline_processor.remove_validation_rule(rule_id)

        if HAS_LOGFIRE:
            logfire.info("Validation rule removed", rule_id=rule_id)

        return {
            "message": "Validation rule removed successfully",
            "rule_id": rule_id,
            "total_rules": len(data_pipeline_processor.validation_rules)
        }

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error removing validation rule: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error removing validation rule: {str(e)}")

@router.get("/validation/results")
async def get_validation_results(
    limit: int = Query(100, description="Maximum results", ge=1, le=1000),
    severity: Optional[ValidationSeverity] = Query(None, description="Filter by severity"),
    start_time: Optional[datetime] = Query(None, description="Filter from timestamp"),
    end_time: Optional[datetime] = Query(None, description="Filter to timestamp")
):
    """Get recent validation results"""
    try:
        # Get validation results from processor
        results = await data_pipeline_processor.get_validation_results(
            limit=limit,
            severity=severity,
            start_time=start_time,
            end_time=end_time
        )

        validation_results = []
        for result in results:
            validation_results.append({
                "timestamp": result.timestamp.isoformat(),
                "rule_id": result.rule_id,
                "field_path": result.field_path,
                "severity": result.severity.value,
                "message": result.message,
                "is_valid": result.is_valid,
                "error_details": result.error_details,
                "data_id": result.data_id
            })

        return {
            "validation_results": validation_results,
            "total_results": len(validation_results),
            "filters": {
                "limit": limit,
                "severity": severity.value if severity else None,
                "start_time": start_time.isoformat() if start_time else None,
                "end_time": end_time.isoformat() if end_time else None
            }
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error getting validation results: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting validation results: {str(e)}")

# === Transformation Management Endpoints ===

@router.get("/transformations")
async def get_transformations():
    """Get all configured data transformations"""
    try:
        transformations = []
        for transform in data_pipeline_processor.transformations:
            transformations.append({
                "transformation_id": transform.transformation_id,
                "operation": transform.operation,
                "source_field": transform.source_field,
                "target_field": transform.target_field,
                "parameters": transform.parameters,
                "condition": transform.condition,
                "created_at": transform.created_at.isoformat() if transform.created_at else None
            })

        return {
            "transformations": transformations,
            "total_transformations": len(transformations)
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error getting transformations: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting transformations: {str(e)}")

@router.post("/transformations")
async def add_transformation(transform: TransformationModel):
    """Add a new data transformation"""
    try:
        # Check if transformation already exists
        existing_transform = next((t for t in data_pipeline_processor.transformations if t.transformation_id == transform.transformation_id), None)
        if existing_transform:
            raise HTTPException(status_code=400, detail=f"Transformation with ID '{transform.transformation_id}' already exists")

        # Create transformation
        transformation = DataTransformation(
            transformation_id=transform.transformation_id,
            operation=transform.operation,
            source_field=transform.source_field,
            target_field=transform.target_field,
            parameters=transform.parameters,
            condition=transform.condition
        )

        data_pipeline_processor.add_transformation(transformation)

        if HAS_LOGFIRE:
            logfire.info("Transformation added", transformation_id=transform.transformation_id, operation=transform.operation)

        return {
            "message": "Transformation added successfully",
            "transformation_id": transform.transformation_id,
            "total_transformations": len(data_pipeline_processor.transformations)
        }

    except HTTPException:
        raise
    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error adding transformation: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error adding transformation: {str(e)}")

@router.delete("/transformations/{transformation_id}")
async def remove_transformation(transformation_id: str):
    """Remove a data transformation"""
    try:
        data_pipeline_processor.remove_transformation(transformation_id)

        if HAS_LOGFIRE:
            logfire.info("Transformation removed", transformation_id=transformation_id)

        return {
            "message": "Transformation removed successfully",
            "transformation_id": transformation_id,
            "total_transformations": len(data_pipeline_processor.transformations)
        }

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error removing transformation: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error removing transformation: {str(e)}")

# === Enrichment Management Endpoints ===

@router.get("/enrichments")
async def get_enrichments():
    """Get all configured data enrichments"""
    try:
        enrichments = []
        for enrich in data_pipeline_processor.enrichments:
            enrichments.append({
                "enrichment_id": enrich.enrichment_id,
                "enrichment_type": enrich.enrichment_type,
                "target_field": enrich.target_field,
                "source_fields": enrich.source_fields,
                "parameters": enrich.parameters,
                "created_at": enrich.created_at.isoformat() if enrich.created_at else None
            })

        return {
            "enrichments": enrichments,
            "total_enrichments": len(enrichments)
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error getting enrichments: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting enrichments: {str(e)}")

@router.post("/enrichments")
async def add_enrichment(enrich: EnrichmentModel):
    """Add a new data enrichment"""
    try:
        # Check if enrichment already exists
        existing_enrich = next((e for e in data_pipeline_processor.enrichments if e.enrichment_id == enrich.enrichment_id), None)
        if existing_enrich:
            raise HTTPException(status_code=400, detail=f"Enrichment with ID '{enrich.enrichment_id}' already exists")

        # Create enrichment
        enrichment = DataEnrichment(
            enrichment_id=enrich.enrichment_id,
            enrichment_type=enrich.enrichment_type,
            target_field=enrich.target_field,
            source_fields=enrich.source_fields,
            parameters=enrich.parameters
        )

        data_pipeline_processor.add_enrichment(enrichment)

        if HAS_LOGFIRE:
            logfire.info("Enrichment added", enrichment_id=enrich.enrichment_id, enrichment_type=enrich.enrichment_type)

        return {
            "message": "Enrichment added successfully",
            "enrichment_id": enrich.enrichment_id,
            "total_enrichments": len(data_pipeline_processor.enrichments)
        }

    except HTTPException:
        raise
    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error adding enrichment: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error adding enrichment: {str(e)}")

@router.delete("/enrichments/{enrichment_id}")
async def remove_enrichment(enrichment_id: str):
    """Remove a data enrichment"""
    try:
        data_pipeline_processor.remove_enrichment(enrichment_id)

        if HAS_LOGFIRE:
            logfire.info("Enrichment removed", enrichment_id=enrichment_id)

        return {
            "message": "Enrichment removed successfully",
            "enrichment_id": enrichment_id,
            "total_enrichments": len(data_pipeline_processor.enrichments)
        }

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error removing enrichment: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error removing enrichment: {str(e)}")

# === Data Export Endpoints ===

@router.post("/export")
async def export_data(export_request: ExportRequestModel):
    """Export processed data in specified format"""
    try:
        # Get export data
        export_data = await data_pipeline_processor.export_data(
            format=export_request.format,
            filters=export_request.filters,
            fields=export_request.fields,
            limit=export_request.limit
        )

        # Prepare file response
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"pipeline_export_{timestamp}.{export_request.format.value}"

        if export_request.compression and export_request.format in [ExportFormat.JSON, ExportFormat.CSV, ExportFormat.XML]:
            # Create compressed archive
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                zip_file.writestr(filename, export_data)
            buffer.seek(0)

            return StreamingResponse(
                io.BytesIO(buffer.getvalue()),
                media_type="application/zip",
                headers={"Content-Disposition": f"attachment; filename={filename}.zip"}
            )
        else:
            # Return uncompressed data
            media_type = {
                ExportFormat.JSON: "application/json",
                ExportFormat.CSV: "text/csv",
                ExportFormat.XML: "application/xml",
                ExportFormat.JSONL: "application/x-jsonlines",
                ExportFormat.PARQUET: "application/octet-stream",
                ExportFormat.AVRO: "application/octet-stream"
            }.get(export_request.format, "application/octet-stream")

            if isinstance(export_data, str):
                content = io.StringIO(export_data)
            else:
                content = io.BytesIO(export_data)

            return StreamingResponse(
                content,
                media_type=media_type,
                headers={"Content-Disposition": f"attachment; filename={filename}"}
            )

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error exporting data: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error exporting data: {str(e)}")

@router.get("/export/formats")
async def get_export_formats():
    """Get available export formats and their descriptions"""
    try:
        formats = []
        for format_enum in ExportFormat:
            description = {
                ExportFormat.JSON: "JavaScript Object Notation - structured data format",
                ExportFormat.CSV: "Comma-Separated Values - tabular data format",
                ExportFormat.XML: "eXtensible Markup Language - hierarchical data format",
                ExportFormat.JSONL: "JSON Lines - newline-delimited JSON format",
                ExportFormat.PARQUET: "Apache Parquet - columnar storage format",
                ExportFormat.AVRO: "Apache Avro - row-based storage format"
            }.get(format_enum, "Data export format")

            formats.append({
                "format": format_enum.value,
                "description": description,
                "supports_compression": format_enum in [ExportFormat.JSON, ExportFormat.CSV, ExportFormat.XML],
                "binary_format": format_enum in [ExportFormat.PARQUET, ExportFormat.AVRO]
            })

        return {
            "export_formats": formats,
            "total_formats": len(formats)
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error getting export formats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting export formats: {str(e)}")

# === Real-time Streaming Endpoints ===

@router.get("/stream")
async def stream_processed_data(
    stream_config: StreamingConfigModel = None,
    batch_size: int = Query(100, description="Batch size", ge=1, le=1000),
    interval: float = Query(1.0, description="Interval in seconds", ge=0.1, le=60.0),
    include_metadata: bool = Query(True, description="Include metadata")
):
    """Stream processed data in real-time"""
    try:
        async def data_streamer():
            """Async generator for streaming data"""
            while True:
                try:
                    # Get batch of processed data
                    batch_data = await data_pipeline_processor.get_processed_batch(
                        batch_size=batch_size,
                        include_metadata=include_metadata
                    )

                    if batch_data:
                        # Format as JSON with newline for streaming
                        for item in batch_data:
                            yield f"data: {json.dumps(item)}\n\n"

                    # Wait for next interval
                    await asyncio.sleep(interval)

                except Exception as e:
                    error_msg = {"error": f"Streaming error: {str(e)}", "timestamp": datetime.now().isoformat()}
                    yield f"data: {json.dumps(error_msg)}\n\n"
                    if not HAS_LOGFIRE:
                        logger.error(f"Streaming error: {e}")
                    break

        return StreamingResponse(
            data_streamer(),
            media_type="text/plain",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Content-Type": "text/event-stream"
            }
        )

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error starting data stream: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error starting data stream: {str(e)}")

# === Quality Monitoring Endpoints ===

@router.get("/quality/summary")
async def get_quality_summary():
    """Get data quality summary and metrics"""
    try:
        quality_summary = await data_pipeline_processor.get_quality_summary()

        return {
            "quality_summary": quality_summary,
            "timestamp": datetime.now().isoformat(),
            "pipeline_name": data_pipeline_processor.pipeline_name
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error getting quality summary: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting quality summary: {str(e)}")

@router.get("/quality/trends")
async def get_quality_trends(
    hours: int = Query(24, description="Hours of history", ge=1, le=168),
    metric: Optional[str] = Query(None, description="Specific metric")
):
    """Get data quality trends over time"""
    try:
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=hours)

        trends = await data_pipeline_processor.get_quality_trends(
            start_time=start_time,
            end_time=end_time,
            metric=metric
        )

        return {
            "quality_trends": trends,
            "time_range": {
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "hours": hours
            },
            "metric_filter": metric
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error getting quality trends: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting quality trends: {str(e)}")

# === Statistics and Analytics Endpoints ===

@router.get("/statistics")
async def get_pipeline_statistics():
    """Get comprehensive pipeline statistics"""
    try:
        stats = await data_pipeline_processor.get_processing_stats()

        # Get additional analytics
        queue_analytics = {
            "queue_utilization": {
                "ingestion": len(data_pipeline_processor.ingestion_queue) / data_pipeline_processor.ingestion_queue.maxlen if data_pipeline_processor.ingestion_queue.maxlen else 0,
                "processing": len(data_pipeline_processor.processing_queue) / data_pipeline_processor.processing_queue.maxlen if data_pipeline_processor.processing_queue.maxlen else 0,
                "export": len(data_pipeline_processor.export_queue) / data_pipeline_processor.export_queue.maxlen if data_pipeline_processor.export_queue.maxlen else 0
            },
            "throughput": {
                "items_per_second": stats.processing_rate,
                "daily_projection": stats.processing_rate * 86400 if stats.processing_rate else 0,
                "hourly_projection": stats.processing_rate * 3600 if stats.processing_rate else 0
            }
        }

        return {
            "processing_statistics": {
                "total_processed": stats.total_processed,
                "total_validated": stats.total_validated,
                "total_transformed": stats.total_transformed,
                "total_enriched": stats.total_enriched,
                "total_exported": stats.total_exported,
                "total_errors": stats.total_errors,
                "processing_rate": stats.processing_rate,
                "error_rate": stats.error_rate,
                "average_processing_time": stats.average_processing_time
            },
            "queue_analytics": queue_analytics,
            "pipeline_health": {
                "status": data_pipeline_processor.status.value,
                "uptime_seconds": (datetime.now() - data_pipeline_processor.start_time).total_seconds() if data_pipeline_processor.start_time else 0,
                "is_running": data_pipeline_processor.is_running
            },
            "configuration_summary": {
                "validation_rules": len(data_pipeline_processor.validation_rules),
                "transformations": len(data_pipeline_processor.transformations),
                "enrichments": len(data_pipeline_processor.enrichments),
                "enable_quality_monitoring": getattr(data_pipeline_processor, 'enable_quality_monitoring', True),
                "enable_enrichment": getattr(data_pipeline_processor, 'enable_enrichment', True)
            },
            "timestamp": datetime.now().isoformat()
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error getting pipeline statistics: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting pipeline statistics: {str(e)}")

# === Health Check Endpoint ===

@router.get("/health")
async def get_pipeline_health():
    """Get pipeline health status for monitoring"""
    try:
        health_status = "healthy"
        issues = []

        # Check if pipeline is running
        if not data_pipeline_processor.is_running:
            health_status = "degraded"
            issues.append("Pipeline is not running")

        # Check queue utilization
        for queue_name, queue in [
            ("ingestion", data_pipeline_processor.ingestion_queue),
            ("processing", data_pipeline_processor.processing_queue),
            ("export", data_pipeline_processor.export_queue)
        ]:
            if queue.maxlen and len(queue) / queue.maxlen > 0.9:
                health_status = "degraded"
                issues.append(f"{queue_name.title()} queue is {len(queue)/queue.maxlen:.1%} full")

        # Check error rate
        stats = await data_pipeline_processor.get_processing_stats()
        if stats.error_rate and stats.error_rate > 0.1:  # 10% error rate threshold
            health_status = "unhealthy"
            issues.append(f"High error rate: {stats.error_rate:.1%}")

        return {
            "status": health_status,
            "pipeline_name": data_pipeline_processor.pipeline_name,
            "is_running": data_pipeline_processor.is_running,
            "uptime_seconds": (datetime.now() - data_pipeline_processor.start_time).total_seconds() if data_pipeline_processor.start_time else 0,
            "issues": issues,
            "last_check": datetime.now().isoformat()
        }

    except Exception as e:
        if not HAS_LOGFIRE:
            logger.error(f"Error getting pipeline health: {e}", exc_info=True)
        return {
            "status": "unhealthy",
            "pipeline_name": getattr(data_pipeline_processor, 'pipeline_name', 'unknown'),
            "is_running": False,
            "issues": [f"Health check failed: {str(e)}"],
            "last_check": datetime.now().isoformat()
        }
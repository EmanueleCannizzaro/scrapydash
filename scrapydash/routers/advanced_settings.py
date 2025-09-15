# coding: utf-8
"""
Advanced Settings Management API Router

Provides REST API endpoints for enterprise-grade settings management:
- Live configuration editing with validation
- Configuration backup and restore
- Settings import/export functionality
- Environment-specific settings management
- Real-time settings synchronization
"""

import logging
import json
from datetime import datetime
from typing import Dict, List, Optional, Any
from fastapi import APIRouter, Request, HTTPException, Depends, Form, File, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
import io

from ..auth import get_current_user_optional
from ..services.settings_manager import (
    AdvancedSettingsManager, SettingsBackup, SettingsValidationResult,
    SettingsFormat, EnvironmentType, ValidationLevel, SettingsChange
)

logger = logging.getLogger(__name__)

router = APIRouter()
templates = Jinja2Templates(directory="scrapydash/templates")

# Global settings manager instance
settings_manager = AdvancedSettingsManager(
    settings_dir="config",
    backup_dir="config/backups",
    environments=["development", "staging", "production", "testing"]
)

# ==================== PYDANTIC MODELS ====================

class SettingsUpdateRequest(BaseModel):
    """Request model for updating settings"""
    settings: Dict[str, Any] = Field(..., description="Settings to update")
    environment: EnvironmentType = Field(EnvironmentType.PRODUCTION, description="Target environment")
    validate_settings: bool = Field(True, description="Whether to validate settings")
    validation_level: ValidationLevel = Field(ValidationLevel.MODERATE, description="Validation strictness")


class BackupCreateRequest(BaseModel):
    """Request model for creating backups"""
    name: str = Field(..., min_length=1, max_length=100, description="Backup name")
    description: str = Field("", max_length=500, description="Backup description")
    environment: EnvironmentType = Field(EnvironmentType.PRODUCTION, description="Environment type")


class BackupRestoreRequest(BaseModel):
    """Request model for restoring backups"""
    backup_id: str = Field(..., description="Backup ID to restore")
    validate_settings: bool = Field(True, description="Whether to validate restored settings")


class SettingsImportRequest(BaseModel):
    """Request model for importing settings"""
    settings_data: str = Field(..., description="Settings data to import")
    format: SettingsFormat = Field(SettingsFormat.JSON, description="Data format")
    merge: bool = Field(True, description="Whether to merge with existing settings")


class EnvironmentSyncRequest(BaseModel):
    """Request model for environment synchronization"""
    target_environment: EnvironmentType = Field(..., description="Target environment")
    settings_subset: Optional[List[str]] = Field(None, description="Subset of settings to sync")


# ==================== SETTINGS MANAGEMENT API ====================

@router.get("/api/v2/settings/")
async def get_current_settings(
    category: Optional[str] = None,
    include_sensitive: bool = False,
    user=Depends(get_current_user_optional)
):
    """Get current settings with optional filtering"""
    try:
        settings = await settings_manager.get_current_settings(
            category=category,
            include_sensitive=include_sensitive
        )

        return {
            "settings": settings,
            "total_count": len(settings),
            "category": category,
            "include_sensitive": include_sensitive
        }

    except Exception as e:
        logger.error(f"Error getting current settings: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve settings")


@router.get("/api/v2/settings/schema/")
async def get_settings_schema(
    user=Depends(get_current_user_optional)
):
    """Get settings schema with validation rules"""
    try:
        schema = await settings_manager.get_settings_schema()
        categories = await settings_manager.get_settings_categories()

        return {
            "schema": schema,
            "categories": categories,
            "total_settings": len(schema)
        }

    except Exception as e:
        logger.error(f"Error getting settings schema: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve settings schema")


@router.post("/api/v2/settings/validate/")
async def validate_settings(
    settings: Dict[str, Any],
    validation_level: ValidationLevel = ValidationLevel.MODERATE,
    user=Depends(get_current_user_optional)
):
    """Validate settings without applying changes"""
    try:
        validation_result = await settings_manager.validate_settings(
            settings=settings,
            validation_level=validation_level
        )

        return {
            "is_valid": validation_result.is_valid,
            "errors": validation_result.errors,
            "warnings": validation_result.warnings,
            "modified_settings": validation_result.modified_settings,
            "validation_level": validation_level.value
        }

    except Exception as e:
        logger.error(f"Error validating settings: {e}")
        raise HTTPException(status_code=500, detail="Failed to validate settings")


@router.put("/api/v2/settings/")
async def update_settings(
    request_data: SettingsUpdateRequest,
    user=Depends(get_current_user_optional)
):
    """Update current settings"""
    try:
        username = user.get("username", "anonymous") if user else "anonymous"

        validation_result = await settings_manager.update_settings(
            settings=request_data.settings,
            environment=request_data.environment,
            user=username,
            validate=request_data.validate_settings
        )

        if not validation_result.is_valid:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "Settings validation failed",
                    "errors": validation_result.errors,
                    "warnings": validation_result.warnings
                }
            )

        return {
            "message": "Settings updated successfully",
            "updated_count": len(request_data.settings),
            "warnings": validation_result.warnings,
            "environment": request_data.environment.value
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating settings: {e}")
        raise HTTPException(status_code=500, detail="Failed to update settings")


@router.get("/api/v2/settings/categories/")
async def get_settings_categories(
    user=Depends(get_current_user_optional)
):
    """Get settings organized by categories"""
    try:
        categories = await settings_manager.get_settings_categories()

        return {
            "categories": categories,
            "total_categories": len(categories),
            "total_settings": sum(len(settings) for settings in categories.values())
        }

    except Exception as e:
        logger.error(f"Error getting settings categories: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve settings categories")


# ==================== BACKUP MANAGEMENT API ====================

@router.post("/api/v2/settings/backups/")
async def create_backup(
    request_data: BackupCreateRequest,
    user=Depends(get_current_user_optional)
):
    """Create a new settings backup"""
    try:
        username = user.get("username", "anonymous") if user else "anonymous"

        backup = await settings_manager.create_backup(
            name=request_data.name,
            description=request_data.description,
            environment=request_data.environment,
            user=username
        )

        return {
            "backup_id": backup.id,
            "name": backup.name,
            "file_path": backup.file_path,
            "file_size": backup.file_size,
            "settings_count": backup.settings_count,
            "created_at": backup.created_at,
            "checksum": backup.checksum
        }

    except Exception as e:
        logger.error(f"Error creating backup: {e}")
        raise HTTPException(status_code=500, detail="Failed to create backup")


@router.get("/api/v2/settings/backups/")
async def list_backups(
    environment: Optional[EnvironmentType] = None,
    user=Depends(get_current_user_optional)
):
    """List available settings backups"""
    try:
        backups = await settings_manager.list_backups(environment=environment)

        backup_list = []
        for backup in backups:
            backup_list.append({
                "id": backup.id,
                "name": backup.name,
                "description": backup.description,
                "environment": backup.environment.value,
                "created_at": backup.created_at,
                "created_by": backup.created_by,
                "file_size": backup.file_size,
                "settings_count": backup.settings_count,
                "is_automatic": backup.is_automatic
            })

        return {
            "backups": backup_list,
            "total_count": len(backup_list),
            "filter_environment": environment.value if environment else None
        }

    except Exception as e:
        logger.error(f"Error listing backups: {e}")
        raise HTTPException(status_code=500, detail="Failed to list backups")


@router.post("/api/v2/settings/backups/restore/")
async def restore_backup(
    request_data: BackupRestoreRequest,
    user=Depends(get_current_user_optional)
):
    """Restore settings from backup"""
    try:
        username = user.get("username", "anonymous") if user else "anonymous"

        validation_result = await settings_manager.restore_backup(
            backup_id=request_data.backup_id,
            user=username,
            validate=request_data.validate_settings
        )

        if not validation_result.is_valid:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "Settings validation failed during restore",
                    "errors": validation_result.errors,
                    "warnings": validation_result.warnings
                }
            )

        return {
            "message": "Settings restored successfully",
            "backup_id": request_data.backup_id,
            "warnings": validation_result.warnings
        }

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error restoring backup: {e}")
        raise HTTPException(status_code=500, detail="Failed to restore backup")


@router.delete("/api/v2/settings/backups/{backup_id}")
async def delete_backup(
    backup_id: str,
    user=Depends(get_current_user_optional)
):
    """Delete a settings backup"""
    try:
        success = await settings_manager.delete_backup(backup_id)

        if not success:
            raise HTTPException(status_code=404, detail="Backup not found")

        return {"message": "Backup deleted successfully", "backup_id": backup_id}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting backup {backup_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete backup")


# ==================== IMPORT/EXPORT API ====================

@router.get("/api/v2/settings/export/")
async def export_settings(
    format: SettingsFormat = SettingsFormat.JSON,
    include_sensitive: bool = False,
    user=Depends(get_current_user_optional)
):
    """Export current settings"""
    try:
        export_data = await settings_manager.export_settings(
            format=format,
            include_sensitive=include_sensitive
        )

        # Prepare response based on format
        if format == SettingsFormat.JSON:
            filename = f"scrapydash_settings_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            media_type = "application/json"
            content = json.dumps(export_data, indent=2, default=str)
        elif format == SettingsFormat.YAML:
            filename = f"scrapydash_settings_{datetime.now().strftime('%Y%m%d_%H%M%S')}.yaml"
            media_type = "application/x-yaml"
            content = export_data.get("content", str(export_data))
        else:
            filename = f"scrapydash_settings_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            media_type = "text/plain"
            content = str(export_data)

        # Return as downloadable file
        return StreamingResponse(
            io.StringIO(content),
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )

    except Exception as e:
        logger.error(f"Error exporting settings: {e}")
        raise HTTPException(status_code=500, detail="Failed to export settings")


@router.post("/api/v2/settings/import/")
async def import_settings(
    request_data: SettingsImportRequest,
    user=Depends(get_current_user_optional)
):
    """Import settings from external data"""
    try:
        username = user.get("username", "anonymous") if user else "anonymous"

        validation_result = await settings_manager.import_settings(
            data=request_data.settings_data,
            format=request_data.format,
            merge=request_data.merge,
            user=username
        )

        if not validation_result.is_valid:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "Settings validation failed during import",
                    "errors": validation_result.errors,
                    "warnings": validation_result.warnings
                }
            )

        return {
            "message": "Settings imported successfully",
            "format": request_data.format.value,
            "merge": request_data.merge,
            "warnings": validation_result.warnings
        }

    except HTTPException:
        raise
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON data")
    except Exception as e:
        logger.error(f"Error importing settings: {e}")
        raise HTTPException(status_code=500, detail="Failed to import settings")


@router.post("/api/v2/settings/import/file/")
async def import_settings_file(
    file: UploadFile = File(...),
    format: SettingsFormat = SettingsFormat.JSON,
    merge: bool = True,
    user=Depends(get_current_user_optional)
):
    """Import settings from uploaded file"""
    try:
        username = user.get("username", "anonymous") if user else "anonymous"

        # Read file content
        content = await file.read()
        settings_data = content.decode('utf-8')

        validation_result = await settings_manager.import_settings(
            data=settings_data,
            format=format,
            merge=merge,
            user=username
        )

        if not validation_result.is_valid:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "Settings validation failed during file import",
                    "errors": validation_result.errors,
                    "warnings": validation_result.warnings
                }
            )

        return {
            "message": "Settings imported successfully from file",
            "filename": file.filename,
            "format": format.value,
            "merge": merge,
            "warnings": validation_result.warnings
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error importing settings from file: {e}")
        raise HTTPException(status_code=500, detail="Failed to import settings from file")


# ==================== CHANGE TRACKING API ====================

@router.get("/api/v2/settings/history/")
async def get_change_history(
    limit: int = 100,
    setting_key: Optional[str] = None,
    user_filter: Optional[str] = None,
    user=Depends(get_current_user_optional)
):
    """Get settings change history"""
    try:
        changes = await settings_manager.get_change_history(
            limit=limit,
            setting_key=setting_key,
            user=user_filter
        )

        change_list = []
        for change in changes:
            change_list.append({
                "id": change.id,
                "setting_key": change.setting_key,
                "old_value": change.old_value,
                "new_value": change.new_value,
                "changed_at": change.changed_at,
                "changed_by": change.changed_by,
                "environment": change.environment.value,
                "change_reason": change.change_reason
            })

        return {
            "changes": change_list,
            "total_count": len(change_list),
            "filters": {
                "limit": limit,
                "setting_key": setting_key,
                "user": user_filter
            }
        }

    except Exception as e:
        logger.error(f"Error getting change history: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve change history")


# ==================== ENVIRONMENT MANAGEMENT API ====================

@router.post("/api/v2/settings/sync/")
async def sync_settings_to_environment(
    request_data: EnvironmentSyncRequest,
    user=Depends(get_current_user_optional)
):
    """Synchronize settings to different environment"""
    try:
        success = await settings_manager.sync_settings_to_environment(
            target_environment=request_data.target_environment,
            settings_subset=request_data.settings_subset
        )

        if not success:
            raise HTTPException(status_code=500, detail="Failed to synchronize settings")

        return {
            "message": "Settings synchronized successfully",
            "target_environment": request_data.target_environment.value,
            "settings_count": len(request_data.settings_subset) if request_data.settings_subset else "all"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error synchronizing settings: {e}")
        raise HTTPException(status_code=500, detail="Failed to synchronize settings")


@router.get("/api/v2/settings/environments/{source_env}/diff/{target_env}")
async def get_environment_diff(
    source_env: EnvironmentType,
    target_env: EnvironmentType,
    user=Depends(get_current_user_optional)
):
    """Compare settings between environments"""
    try:
        diff = await settings_manager.get_environment_diff(source_env, target_env)

        return {
            "source_environment": source_env.value,
            "target_environment": target_env.value,
            "differences": diff
        }

    except Exception as e:
        logger.error(f"Error getting environment diff: {e}")
        raise HTTPException(status_code=500, detail="Failed to compare environments")


# ==================== WEB INTERFACE ROUTES ====================

@router.get("/1/settings/advanced/", response_class=HTMLResponse)
async def advanced_settings_page(
    request: Request,
    user=Depends(get_current_user_optional)
):
    """Advanced settings management interface"""
    try:
        # Get current settings and schema
        settings = await settings_manager.get_current_settings()
        schema = await settings_manager.get_settings_schema()
        categories = await settings_manager.get_settings_categories()
        backups = await settings_manager.list_backups()

        # Get recent changes
        recent_changes = await settings_manager.get_change_history(limit=10)

        context = {
            "request": request,
            "title": "Advanced Settings Management",
            "current_settings": settings,
            "settings_schema": schema,
            "categories": categories,
            "backups": [
                {
                    "id": backup.id,
                    "name": backup.name,
                    "description": backup.description,
                    "created_at": backup.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                    "created_by": backup.created_by,
                    "environment": backup.environment.value,
                    "file_size": backup.file_size,
                    "settings_count": backup.settings_count
                }
                for backup in backups[:10]  # Show recent 10 backups
            ],
            "recent_changes": [
                {
                    "setting_key": change.setting_key,
                    "changed_at": change.changed_at.strftime('%Y-%m-%d %H:%M:%S'),
                    "changed_by": change.changed_by,
                    "old_value": str(change.old_value)[:50] + "..." if len(str(change.old_value)) > 50 else str(change.old_value),
                    "new_value": str(change.new_value)[:50] + "..." if len(str(change.new_value)) > 50 else str(change.new_value)
                }
                for change in recent_changes
            ],
            "environments": [env.value for env in EnvironmentType],
            "formats": [fmt.value for fmt in SettingsFormat],
            "validation_levels": [level.value for level in ValidationLevel],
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

        return templates.TemplateResponse("advanced_settings.html", context)

    except Exception as e:
        logger.error(f"Error rendering advanced settings page: {e}")
        raise HTTPException(status_code=500, detail="Failed to load advanced settings page")
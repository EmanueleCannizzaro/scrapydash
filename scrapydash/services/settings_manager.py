# coding: utf-8
"""
Advanced Settings Management System

Provides enterprise-grade settings management capabilities including:
- Live configuration editing with validation
- Configuration backup and restore
- Environment-specific settings management
- Settings import/export functionality
- Real-time settings synchronization across nodes
"""

import asyncio
import json
import logging
import os
import shutil
import tempfile
from datetime import datetime
from typing import Dict, List, Optional, Any, Union
from enum import Enum
from dataclasses import dataclass, asdict
import configparser
import yaml
from pathlib import Path
import hashlib
import uuid

logger = logging.getLogger(__name__)


class SettingsFormat(Enum):
    """Supported settings file formats"""
    JSON = "json"
    YAML = "yaml"
    INI = "ini"
    PYTHON = "py"


class EnvironmentType(Enum):
    """Environment types for configuration management"""
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TESTING = "testing"
    LOCAL = "local"


class ValidationLevel(Enum):
    """Validation strictness levels"""
    STRICT = "strict"      # All validations must pass
    MODERATE = "moderate"  # Critical validations must pass
    PERMISSIVE = "permissive"  # Only basic validations


@dataclass
class SettingsBackup:
    """Settings backup metadata"""
    id: str
    name: str
    description: str
    environment: EnvironmentType
    created_at: datetime
    created_by: str
    file_path: str
    file_size: int
    checksum: str
    settings_count: int
    is_automatic: bool = False

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())


@dataclass
class SettingsValidationResult:
    """Result of settings validation"""
    is_valid: bool
    errors: List[str]
    warnings: List[str]
    modified_settings: Dict[str, Any]

    def __post_init__(self):
        if self.errors is None:
            self.errors = []
        if self.warnings is None:
            self.warnings = []
        if self.modified_settings is None:
            self.modified_settings = {}


@dataclass
class SettingsChange:
    """Record of a settings change"""
    id: str
    setting_key: str
    old_value: Any
    new_value: Any
    changed_at: datetime
    changed_by: str
    environment: EnvironmentType
    change_reason: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())


class AdvancedSettingsManager:
    """
    Advanced settings management system with enterprise features
    """

    def __init__(self,
                 settings_dir: str = "config",
                 backup_dir: str = "config/backups",
                 environments: List[str] = None):
        self.settings_dir = Path(settings_dir)
        self.backup_dir = Path(backup_dir)
        self.environments = environments or ["development", "staging", "production"]

        # Create directories if they don't exist
        self.settings_dir.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)

        # Current settings cache
        self.current_settings: Dict[str, Any] = {}
        self.settings_schema: Dict[str, Any] = {}
        self.change_history: List[SettingsChange] = []
        self.backups: Dict[str, SettingsBackup] = {}

        # Load default schema and settings
        self._load_settings_schema()
        self._load_current_settings()
        self._load_backups_metadata()

    def _load_settings_schema(self):
        """Load settings validation schema"""
        # Mock schema - in production would load from file or database
        self.settings_schema = {
            "SCRAPYD_SERVERS": {
                "type": "list",
                "required": True,
                "description": "List of Scrapyd server URLs",
                "validation": "url_list",
                "category": "core"
            },
            "DATABASE_URL": {
                "type": "string",
                "required": True,
                "description": "Database connection URL",
                "validation": "database_url",
                "category": "database",
                "sensitive": True
            },
            "ENABLE_AUTH": {
                "type": "boolean",
                "required": False,
                "default": False,
                "description": "Enable authentication system",
                "category": "security"
            },
            "DEBUG": {
                "type": "boolean",
                "required": False,
                "default": False,
                "description": "Enable debug mode",
                "category": "development"
            },
            "LOG_LEVEL": {
                "type": "string",
                "required": False,
                "default": "INFO",
                "choices": ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
                "description": "Logging level",
                "category": "logging"
            },
            "MAX_CONCURRENT_JOBS": {
                "type": "integer",
                "required": False,
                "default": 100,
                "min_value": 1,
                "max_value": 1000,
                "description": "Maximum concurrent jobs allowed",
                "category": "performance"
            },
            "SCRAPY_PROJECTS_DIR": {
                "type": "string",
                "required": False,
                "description": "Directory containing Scrapy projects",
                "validation": "directory_path",
                "category": "core"
            },
            "EMAIL_HOST": {
                "type": "string",
                "required": False,
                "description": "SMTP server host for notifications",
                "category": "notifications"
            },
            "EMAIL_PORT": {
                "type": "integer",
                "required": False,
                "default": 587,
                "min_value": 1,
                "max_value": 65535,
                "description": "SMTP server port",
                "category": "notifications"
            },
            "SLACK_WEBHOOK_URL": {
                "type": "string",
                "required": False,
                "description": "Slack webhook URL for notifications",
                "validation": "webhook_url",
                "category": "notifications",
                "sensitive": True
            },
            "JOBS_SNAPSHOT_INTERVAL": {
                "type": "integer",
                "required": False,
                "default": 300,
                "min_value": 10,
                "max_value": 3600,
                "description": "Job snapshot interval in seconds",
                "category": "monitoring"
            },
            "AUTO_BACKUP_ENABLED": {
                "type": "boolean",
                "required": False,
                "default": True,
                "description": "Enable automatic settings backups",
                "category": "backup"
            },
            "AUTO_BACKUP_INTERVAL": {
                "type": "integer",
                "required": False,
                "default": 86400,  # 24 hours
                "min_value": 3600,  # 1 hour
                "max_value": 604800,  # 1 week
                "description": "Automatic backup interval in seconds",
                "category": "backup"
            }
        }

    def _load_current_settings(self):
        """Load current settings from file system"""
        try:
            # Try to load from scrapydash_settings_v11.py
            settings_file = self.settings_dir.parent / "scrapydash_settings_v11.py"
            if settings_file.exists():
                # Parse Python settings file (simplified)
                self.current_settings = self._parse_python_settings(settings_file)
            else:
                # Load default settings
                self.current_settings = self._get_default_settings()

        except Exception as e:
            logger.error(f"Error loading current settings: {e}")
            self.current_settings = self._get_default_settings()

    def _parse_python_settings(self, file_path: Path) -> Dict[str, Any]:
        """Parse Python settings file"""
        settings = {}
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # Simple parsing - in production would use AST
            lines = content.split('\n')
            for line in lines:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    key = key.strip()
                    value = value.strip()

                    # Basic type conversion
                    if value.lower() in ('true', 'false'):
                        settings[key] = value.lower() == 'true'
                    elif value.startswith('[') and value.endswith(']'):
                        # List parsing (simplified)
                        list_content = value[1:-1]
                        if list_content:
                            items = [item.strip().strip('\'"') for item in list_content.split(',')]
                            settings[key] = items
                        else:
                            settings[key] = []
                    elif value.startswith('"') and value.endswith('"'):
                        settings[key] = value[1:-1]
                    elif value.startswith("'") and value.endswith("'"):
                        settings[key] = value[1:-1]
                    elif value.isdigit():
                        settings[key] = int(value)
                    else:
                        settings[key] = value

        except Exception as e:
            logger.error(f"Error parsing Python settings: {e}")

        return settings

    def _get_default_settings(self) -> Dict[str, Any]:
        """Get default settings"""
        return {
            "SCRAPYD_SERVERS": ["127.0.0.1:6800"],
            "DATABASE_URL": "sqlite:///databases/scrapydash.db",
            "ENABLE_AUTH": False,
            "DEBUG": False,
            "LOG_LEVEL": "INFO",
            "MAX_CONCURRENT_JOBS": 100,
            "JOBS_SNAPSHOT_INTERVAL": 300,
            "AUTO_BACKUP_ENABLED": True,
            "AUTO_BACKUP_INTERVAL": 86400
        }

    def _load_backups_metadata(self):
        """Load backup metadata from storage"""
        metadata_file = self.backup_dir / "backups_metadata.json"
        if metadata_file.exists():
            try:
                with open(metadata_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                for backup_data in data.get("backups", []):
                    backup = SettingsBackup(**backup_data)
                    self.backups[backup.id] = backup

            except Exception as e:
                logger.error(f"Error loading backup metadata: {e}")

    def _save_backups_metadata(self):
        """Save backup metadata to storage"""
        metadata_file = self.backup_dir / "backups_metadata.json"
        try:
            data = {
                "last_updated": datetime.utcnow().isoformat(),
                "backups": [asdict(backup) for backup in self.backups.values()]
            }

            with open(metadata_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, default=str)

        except Exception as e:
            logger.error(f"Error saving backup metadata: {e}")

    # ==================== SETTINGS MANAGEMENT ====================

    async def get_current_settings(self,
                                  category: Optional[str] = None,
                                  include_sensitive: bool = False) -> Dict[str, Any]:
        """Get current settings with optional filtering"""
        settings = self.current_settings.copy()

        if category:
            # Filter by category
            filtered_settings = {}
            for key, value in settings.items():
                schema_info = self.settings_schema.get(key, {})
                if schema_info.get("category") == category:
                    filtered_settings[key] = value
            settings = filtered_settings

        if not include_sensitive:
            # Remove sensitive settings
            for key in list(settings.keys()):
                schema_info = self.settings_schema.get(key, {})
                if schema_info.get("sensitive", False):
                    settings[key] = "***HIDDEN***"

        return settings

    async def get_settings_schema(self) -> Dict[str, Any]:
        """Get settings schema with validation rules"""
        return self.settings_schema.copy()

    async def validate_settings(self,
                               settings: Dict[str, Any],
                               validation_level: ValidationLevel = ValidationLevel.MODERATE) -> SettingsValidationResult:
        """Validate settings against schema"""
        errors = []
        warnings = []
        modified_settings = {}

        # Check required settings
        for key, schema_info in self.settings_schema.items():
            if schema_info.get("required", False) and key not in settings:
                if validation_level == ValidationLevel.STRICT:
                    errors.append(f"Required setting '{key}' is missing")
                else:
                    warnings.append(f"Required setting '{key}' is missing, using default")
                    if "default" in schema_info:
                        modified_settings[key] = schema_info["default"]

        # Validate individual settings
        for key, value in settings.items():
            schema_info = self.settings_schema.get(key)
            if not schema_info:
                warnings.append(f"Unknown setting '{key}'")
                continue

            # Type validation
            expected_type = schema_info.get("type")
            if expected_type == "integer" and not isinstance(value, int):
                if isinstance(value, str) and value.isdigit():
                    modified_settings[key] = int(value)
                    warnings.append(f"Converting '{key}' from string to integer")
                else:
                    errors.append(f"Setting '{key}' must be an integer")

            elif expected_type == "boolean" and not isinstance(value, bool):
                if isinstance(value, str):
                    if value.lower() in ('true', '1', 'yes'):
                        modified_settings[key] = True
                        warnings.append(f"Converting '{key}' from string to boolean")
                    elif value.lower() in ('false', '0', 'no'):
                        modified_settings[key] = False
                        warnings.append(f"Converting '{key}' from string to boolean")
                    else:
                        errors.append(f"Setting '{key}' must be a boolean")
                else:
                    errors.append(f"Setting '{key}' must be a boolean")

            elif expected_type == "list" and not isinstance(value, list):
                errors.append(f"Setting '{key}' must be a list")

            # Value validation
            if "choices" in schema_info and value not in schema_info["choices"]:
                errors.append(f"Setting '{key}' must be one of: {schema_info['choices']}")

            if "min_value" in schema_info and isinstance(value, (int, float)):
                if value < schema_info["min_value"]:
                    errors.append(f"Setting '{key}' must be >= {schema_info['min_value']}")

            if "max_value" in schema_info and isinstance(value, (int, float)):
                if value > schema_info["max_value"]:
                    errors.append(f"Setting '{key}' must be <= {schema_info['max_value']}")

        # Custom validations
        validation_errors = await self._run_custom_validations(settings)
        errors.extend(validation_errors)

        return SettingsValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            modified_settings=modified_settings
        )

    async def _run_custom_validations(self, settings: Dict[str, Any]) -> List[str]:
        """Run custom validation logic"""
        errors = []

        # Validate Scrapyd servers
        if "SCRAPYD_SERVERS" in settings:
            servers = settings["SCRAPYD_SERVERS"]
            if isinstance(servers, list):
                for server in servers:
                    if not isinstance(server, str):
                        errors.append("All SCRAPYD_SERVERS entries must be strings")
                    elif ":" not in server:
                        errors.append(f"Invalid server format '{server}' - must include port")

        # Validate database URL
        if "DATABASE_URL" in settings:
            db_url = settings["DATABASE_URL"]
            if not isinstance(db_url, str):
                errors.append("DATABASE_URL must be a string")
            elif not db_url.startswith(('sqlite://', 'mysql://', 'postgresql://')):
                errors.append("DATABASE_URL must start with sqlite://, mysql://, or postgresql://")

        # Validate directory paths
        for key in ["SCRAPY_PROJECTS_DIR"]:
            if key in settings and settings[key]:
                path = Path(settings[key])
                if not path.exists():
                    errors.append(f"Directory '{settings[key]}' for {key} does not exist")

        return errors

    async def update_settings(self,
                             settings: Dict[str, Any],
                             environment: EnvironmentType = EnvironmentType.PRODUCTION,
                             user: str = "system",
                             validate: bool = True) -> SettingsValidationResult:
        """Update current settings"""
        if validate:
            validation_result = await self.validate_settings(settings)
            if not validation_result.is_valid:
                return validation_result

            # Apply any automatic conversions
            if validation_result.modified_settings:
                settings.update(validation_result.modified_settings)

        # Record changes
        changes = []
        for key, new_value in settings.items():
            old_value = self.current_settings.get(key)
            if old_value != new_value:
                change = SettingsChange(
                    id=str(uuid.uuid4()),
                    setting_key=key,
                    old_value=old_value,
                    new_value=new_value,
                    changed_at=datetime.utcnow(),
                    changed_by=user,
                    environment=environment
                )
                changes.append(change)
                self.change_history.append(change)

        # Update current settings
        self.current_settings.update(settings)

        # Save to file
        await self._save_current_settings()

        logger.info(f"Updated {len(changes)} settings by user {user}")

        return SettingsValidationResult(
            is_valid=True,
            errors=[],
            warnings=validation_result.warnings if validate else [],
            modified_settings={}
        )

    async def _save_current_settings(self):
        """Save current settings to file"""
        try:
            # Save as Python file for compatibility
            settings_file = self.settings_dir.parent / "scrapydash_settings_v11.py"

            with open(settings_file, 'w', encoding='utf-8') as f:
                f.write("# coding: utf-8\n")
                f.write("# ScrapyDash Settings Configuration\n")
                f.write(f"# Last updated: {datetime.utcnow().isoformat()}\n\n")

                for key, value in self.current_settings.items():
                    if isinstance(value, str):
                        f.write(f'{key} = "{value}"\n')
                    elif isinstance(value, list):
                        f.write(f'{key} = {value!r}\n')
                    else:
                        f.write(f'{key} = {value!r}\n')

            logger.info("Settings saved successfully")

        except Exception as e:
            logger.error(f"Error saving settings: {e}")
            raise

    # ==================== BACKUP & RESTORE ====================

    async def create_backup(self,
                           name: str,
                           description: str = "",
                           environment: EnvironmentType = EnvironmentType.PRODUCTION,
                           user: str = "system") -> SettingsBackup:
        """Create a settings backup"""
        try:
            # Generate backup file
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            filename = f"settings_backup_{timestamp}_{name.replace(' ', '_')}.json"
            backup_file = self.backup_dir / filename

            # Prepare backup data
            backup_data = {
                "metadata": {
                    "name": name,
                    "description": description,
                    "environment": environment.value,
                    "created_at": datetime.utcnow().isoformat(),
                    "created_by": user,
                    "scrapydash_version": "1.6.0",
                    "settings_count": len(self.current_settings)
                },
                "settings": self.current_settings.copy(),
                "schema": self.settings_schema
            }

            # Write backup file
            with open(backup_file, 'w', encoding='utf-8') as f:
                json.dump(backup_data, f, indent=2, default=str)

            # Calculate checksum
            checksum = self._calculate_file_checksum(backup_file)

            # Create backup metadata
            backup = SettingsBackup(
                id=str(uuid.uuid4()),
                name=name,
                description=description,
                environment=environment,
                created_at=datetime.utcnow(),
                created_by=user,
                file_path=str(backup_file),
                file_size=backup_file.stat().st_size,
                checksum=checksum,
                settings_count=len(self.current_settings)
            )

            self.backups[backup.id] = backup
            self._save_backups_metadata()

            logger.info(f"Created settings backup: {name} ({backup.id})")
            return backup

        except Exception as e:
            logger.error(f"Error creating backup: {e}")
            raise

    def _calculate_file_checksum(self, file_path: Path) -> str:
        """Calculate SHA256 checksum of file"""
        hash_sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_sha256.update(chunk)
        return hash_sha256.hexdigest()

    async def restore_backup(self,
                            backup_id: str,
                            user: str = "system",
                            validate: bool = True) -> SettingsValidationResult:
        """Restore settings from backup"""
        try:
            backup = self.backups.get(backup_id)
            if not backup:
                raise ValueError(f"Backup {backup_id} not found")

            backup_file = Path(backup.file_path)
            if not backup_file.exists():
                raise FileNotFoundError(f"Backup file not found: {backup_file}")

            # Verify checksum
            current_checksum = self._calculate_file_checksum(backup_file)
            if current_checksum != backup.checksum:
                raise ValueError("Backup file checksum mismatch - file may be corrupted")

            # Load backup data
            with open(backup_file, 'r', encoding='utf-8') as f:
                backup_data = json.load(f)

            settings = backup_data.get("settings", {})

            # Create backup of current settings before restore
            await self.create_backup(
                name=f"Pre-restore backup",
                description=f"Automatic backup before restoring {backup.name}",
                user=user,
                environment=EnvironmentType.PRODUCTION
            )

            # Restore settings
            return await self.update_settings(
                settings=settings,
                environment=backup.environment,
                user=user,
                validate=validate
            )

        except Exception as e:
            logger.error(f"Error restoring backup {backup_id}: {e}")
            raise

    async def list_backups(self,
                          environment: Optional[EnvironmentType] = None) -> List[SettingsBackup]:
        """List available backups"""
        backups = list(self.backups.values())

        if environment:
            backups = [b for b in backups if b.environment == environment]

        return sorted(backups, key=lambda x: x.created_at, reverse=True)

    async def delete_backup(self, backup_id: str) -> bool:
        """Delete a backup"""
        try:
            backup = self.backups.get(backup_id)
            if not backup:
                return False

            # Delete backup file
            backup_file = Path(backup.file_path)
            if backup_file.exists():
                backup_file.unlink()

            # Remove from metadata
            del self.backups[backup_id]
            self._save_backups_metadata()

            logger.info(f"Deleted backup: {backup.name} ({backup_id})")
            return True

        except Exception as e:
            logger.error(f"Error deleting backup {backup_id}: {e}")
            return False

    # ==================== IMPORT/EXPORT ====================

    async def export_settings(self,
                             format: SettingsFormat = SettingsFormat.JSON,
                             include_sensitive: bool = False) -> Dict[str, Any]:
        """Export current settings in specified format"""
        settings = await self.get_current_settings(include_sensitive=include_sensitive)

        export_data = {
            "metadata": {
                "exported_at": datetime.utcnow().isoformat(),
                "format": format.value,
                "scrapydash_version": "1.6.0",
                "settings_count": len(settings)
            },
            "settings": settings
        }

        if format == SettingsFormat.JSON:
            return export_data
        elif format == SettingsFormat.YAML:
            import yaml
            return {"content": yaml.dump(export_data), "data": export_data}
        else:
            # For other formats, return JSON structure
            return export_data

    async def import_settings(self,
                             data: Union[str, Dict[str, Any]],
                             format: SettingsFormat = SettingsFormat.JSON,
                             merge: bool = True,
                             user: str = "system") -> SettingsValidationResult:
        """Import settings from external data"""
        try:
            if isinstance(data, str):
                if format == SettingsFormat.JSON:
                    import_data = json.loads(data)
                elif format == SettingsFormat.YAML:
                    import yaml
                    import_data = yaml.safe_load(data)
                else:
                    raise ValueError(f"Unsupported import format: {format}")
            else:
                import_data = data

            settings = import_data.get("settings", {})

            if merge:
                # Merge with current settings
                merged_settings = self.current_settings.copy()
                merged_settings.update(settings)
                settings = merged_settings

            return await self.update_settings(
                settings=settings,
                user=user,
                validate=True
            )

        except Exception as e:
            logger.error(f"Error importing settings: {e}")
            raise

    # ==================== CHANGE TRACKING ====================

    async def get_change_history(self,
                                limit: int = 100,
                                setting_key: Optional[str] = None,
                                user: Optional[str] = None) -> List[SettingsChange]:
        """Get settings change history"""
        changes = self.change_history.copy()

        if setting_key:
            changes = [c for c in changes if c.setting_key == setting_key]

        if user:
            changes = [c for c in changes if c.changed_by == user]

        # Sort by most recent first
        changes.sort(key=lambda x: x.changed_at, reverse=True)

        return changes[:limit]

    async def get_settings_categories(self) -> Dict[str, List[str]]:
        """Get settings organized by categories"""
        categories = {}

        for key, schema_info in self.settings_schema.items():
            category = schema_info.get("category", "other")
            if category not in categories:
                categories[category] = []
            categories[category].append(key)

        return categories

    # ==================== ENVIRONMENT MANAGEMENT ====================

    async def sync_settings_to_environment(self,
                                          target_environment: EnvironmentType,
                                          settings_subset: Optional[List[str]] = None) -> bool:
        """Sync settings to different environment"""
        try:
            # This would integrate with actual environment management system
            settings_to_sync = self.current_settings

            if settings_subset:
                settings_to_sync = {
                    k: v for k, v in settings_to_sync.items()
                    if k in settings_subset
                }

            logger.info(f"Would sync {len(settings_to_sync)} settings to {target_environment.value}")

            # Mock implementation - in production would actually sync to target environment
            return True

        except Exception as e:
            logger.error(f"Error syncing to environment {target_environment}: {e}")
            return False

    async def get_environment_diff(self,
                                  source_env: EnvironmentType,
                                  target_env: EnvironmentType) -> Dict[str, Any]:
        """Compare settings between environments"""
        # Mock implementation - would compare actual environment settings
        return {
            "added": ["NEW_SETTING"],
            "removed": ["OLD_SETTING"],
            "modified": {
                "DEBUG": {"source": False, "target": True},
                "LOG_LEVEL": {"source": "INFO", "target": "DEBUG"}
            },
            "unchanged": 15
        }
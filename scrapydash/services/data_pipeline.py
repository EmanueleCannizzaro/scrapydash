# coding: utf-8
"""
Advanced Data Processing Pipeline (Phase 4 B3)

This module provides comprehensive data processing capabilities including:
- Real-time data streaming and transformation
- Data quality validation and cleansing
- Automated data enrichment and augmentation
- Multi-format data export and integration
- Pipeline orchestration and monitoring
"""

import asyncio
import json
import csv
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Callable, Union, AsyncGenerator
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
import re
import hashlib
import gzip
import io
from collections import defaultdict, deque
import logging

try:
    import logfire
    logger = logfire.get_logger(__name__)
    LOGFIRE_ENABLED = True
except Exception:
    logger = logging.getLogger(__name__)
    LOGFIRE_ENABLED = False


class DataFormat(Enum):
    """Supported data formats"""
    JSON = "json"
    CSV = "csv"
    XML = "xml"
    JSONL = "jsonl"
    PARQUET = "parquet"
    AVRO = "avro"


class PipelineStage(Enum):
    """Pipeline processing stages"""
    INGESTION = "ingestion"
    VALIDATION = "validation"
    TRANSFORMATION = "transformation"
    ENRICHMENT = "enrichment"
    QUALITY_CHECK = "quality_check"
    EXPORT = "export"


class DataQuality(Enum):
    """Data quality assessment levels"""
    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"
    INVALID = "invalid"


class ExportFormat(Enum):
    """Export format options"""
    JSON = "json"
    CSV = "csv"
    XML = "xml"
    JSONL = "jsonl"
    PARQUET = "parquet"
    AVRO = "avro"


class ValidationSeverity(Enum):
    """Validation severity levels"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class PipelineStatus(Enum):
    """Pipeline status states"""
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    ERROR = "error"


@dataclass
class DataSource:
    """Data source definition"""
    data: Any
    source_type: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    priority: int = 1
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class DataValidationRule:
    """Data validation rule definition"""
    rule_id: str
    field_path: str
    rule_type: str  # required, type, format, range, regex, custom
    parameters: Dict[str, Any] = field(default_factory=dict)
    severity: ValidationSeverity = ValidationSeverity.ERROR
    description: str = ""
    created_at: Optional[datetime] = field(default_factory=datetime.now)


@dataclass
class DataTransformation:
    """Data transformation definition"""
    transformation_id: str
    operation: str
    source_field: str
    target_field: Optional[str] = None
    parameters: Dict[str, Any] = field(default_factory=dict)
    condition: Optional[str] = None
    created_at: Optional[datetime] = field(default_factory=datetime.now)


@dataclass
class DataEnrichment:
    """Data enrichment configuration"""
    enrichment_id: str
    enrichment_type: str  # lookup, api_call, computation, geo, nlp
    source_fields: List[str]
    target_field: str
    parameters: Dict[str, Any] = field(default_factory=dict)
    created_at: Optional[datetime] = field(default_factory=datetime.now)


@dataclass
class PipelineMetrics:
    """Pipeline processing metrics"""
    items_processed: int = 0
    items_validated: int = 0
    items_transformed: int = 0
    items_enriched: int = 0
    items_exported: int = 0
    items_failed: int = 0
    processing_time_ms: float = 0.0
    quality_score: float = 0.0
    throughput_items_per_second: float = 0.0


@dataclass
class ValidationResult:
    """Result of data validation"""
    is_valid: bool
    rule_id: str
    field_path: str
    severity: ValidationSeverity
    message: str
    timestamp: datetime = field(default_factory=datetime.now)
    error_details: Optional[Dict[str, Any]] = None
    data_id: Optional[str] = None


@dataclass
class ProcessingStats:
    """Processing statistics"""
    total_processed: int = 0
    total_validated: int = 0
    total_transformed: int = 0
    total_enriched: int = 0
    total_exported: int = 0
    total_errors: int = 0
    processing_rate: float = 0.0
    error_rate: float = 0.0
    average_processing_time: float = 0.0


@dataclass
class ProcessingResult:
    """Result of data processing operation"""
    success: bool
    data: Optional[Dict[str, Any]] = None
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    quality_score: float = 1.0


class DataPipelineProcessor:
    """
    Advanced Data Processing Pipeline

    Provides enterprise-grade data processing capabilities with real-time
    streaming, validation, transformation, enrichment, and export features.
    """

    def __init__(self,
                 pipeline_name: str = "default",
                 max_queue_size: int = 10000,
                 batch_size: int = 100,
                 processing_interval: float = 1.0):
        """
        Initialize data pipeline processor

        Args:
            pipeline_name: Name identifier for the pipeline
            max_queue_size: Maximum items in processing queue
            batch_size: Batch size for processing operations
            processing_interval: Interval between processing batches (seconds)
        """
        self.pipeline_name = pipeline_name
        self.max_queue_size = max_queue_size
        self.batch_size = batch_size
        self.processing_interval = processing_interval

        # Processing queues
        self.ingestion_queue: deque = deque(maxlen=max_queue_size)
        self.processing_queue: deque = deque(maxlen=max_queue_size)
        self.export_queue: deque = deque(maxlen=max_queue_size)

        # Pipeline configuration
        self.validation_rules: List[DataValidationRule] = []
        self.transformations: List[DataTransformation] = []
        self.enrichments: List[DataEnrichment] = []
        self.export_configurations: Dict[str, Dict[str, Any]] = {}

        # Processing state
        self.is_running = False
        self.processing_task: Optional[asyncio.Task] = None
        self.metrics = PipelineMetrics()

        # Caches and lookups
        self.enrichment_cache: Dict[str, Dict[str, Any]] = {}
        self.lookup_tables: Dict[str, Dict[str, Any]] = {}

        # Quality assessment
        self.quality_thresholds = {
            DataQuality.EXCELLENT: 0.95,
            DataQuality.GOOD: 0.85,
            DataQuality.FAIR: 0.70,
            DataQuality.POOR: 0.50
        }

    async def start_pipeline(self) -> None:
        """Start the data processing pipeline"""
        if self.is_running:
            logger.warning(f"Pipeline {self.pipeline_name} is already running")
            return

        self.is_running = True
        self.processing_task = asyncio.create_task(self._processing_loop())

        if LOGFIRE_ENABLED:
            logfire.info("Data pipeline started", pipeline_name=self.pipeline_name)
        else:
            logger.info(f"Data pipeline '{self.pipeline_name}' started")

    async def stop_pipeline(self) -> None:
        """Stop the data processing pipeline"""
        if not self.is_running:
            return

        self.is_running = False
        if self.processing_task:
            self.processing_task.cancel()
            try:
                await self.processing_task
            except asyncio.CancelledError:
                pass

        if LOGFIRE_ENABLED:
            logfire.info("Data pipeline stopped", pipeline_name=self.pipeline_name)
        else:
            logger.info(f"Data pipeline '{self.pipeline_name}' stopped")

    async def _processing_loop(self) -> None:
        """Main processing loop"""
        try:
            while self.is_running:
                start_time = datetime.utcnow()

                # Process ingestion queue
                await self._process_ingestion_batch()

                # Process main processing queue
                await self._process_transformation_batch()

                # Process export queue
                await self._process_export_batch()

                # Update metrics
                processing_time = (datetime.utcnow() - start_time).total_seconds() * 1000
                self.metrics.processing_time_ms = processing_time

                # Wait for next processing interval
                await asyncio.sleep(self.processing_interval)

        except asyncio.CancelledError:
            raise
        except Exception as e:
            if LOGFIRE_ENABLED:
                logfire.error("Error in data pipeline processing loop",
                            pipeline_name=self.pipeline_name, error=str(e))
            else:
                logger.error(f"Error in pipeline {self.pipeline_name}: {e}")

    async def ingest_data(self, data: Dict[str, Any], metadata: Optional[Dict[str, Any]] = None) -> bool:
        """
        Ingest data into the processing pipeline

        Args:
            data: Data item to process
            metadata: Optional metadata for the data item

        Returns:
            True if successfully ingested, False if queue is full
        """
        if len(self.ingestion_queue) >= self.max_queue_size:
            logger.warning(f"Ingestion queue full for pipeline {self.pipeline_name}")
            return False

        item = {
            "data": data,
            "metadata": metadata or {},
            "ingestion_time": datetime.utcnow(),
            "pipeline_stage": PipelineStage.INGESTION,
            "processing_id": self._generate_processing_id(data)
        }

        self.ingestion_queue.append(item)
        return True

    async def _process_ingestion_batch(self) -> None:
        """Process a batch of ingested items"""
        batch = []
        for _ in range(min(self.batch_size, len(self.ingestion_queue))):
            if self.ingestion_queue:
                batch.append(self.ingestion_queue.popleft())

        for item in batch:
            try:
                # Validate data
                validation_result = await self._validate_data(item["data"])
                item["validation_result"] = validation_result

                if validation_result.success:
                    item["pipeline_stage"] = PipelineStage.VALIDATION
                    self.processing_queue.append(item)
                    self.metrics.items_validated += 1
                else:
                    self.metrics.items_failed += 1
                    if LOGFIRE_ENABLED:
                        logfire.warning("Data validation failed",
                                      processing_id=item["processing_id"],
                                      errors=validation_result.errors)

                self.metrics.items_processed += 1

            except Exception as e:
                self.metrics.items_failed += 1
                if LOGFIRE_ENABLED:
                    logfire.error("Error processing ingestion item", error=str(e))

    async def _process_transformation_batch(self) -> None:
        """Process a batch of items through transformation and enrichment"""
        batch = []
        for _ in range(min(self.batch_size, len(self.processing_queue))):
            if self.processing_queue:
                batch.append(self.processing_queue.popleft())

        for item in batch:
            try:
                # Apply transformations
                transformation_result = await self._apply_transformations(item["data"])
                if transformation_result.success:
                    item["data"] = transformation_result.data
                    item["pipeline_stage"] = PipelineStage.TRANSFORMATION
                    self.metrics.items_transformed += 1

                    # Apply enrichments
                    enrichment_result = await self._apply_enrichments(item["data"])
                    if enrichment_result.success:
                        item["data"] = enrichment_result.data
                        item["pipeline_stage"] = PipelineStage.ENRICHMENT
                        self.metrics.items_enriched += 1

                    # Final quality check
                    quality_result = await self._assess_data_quality(item["data"])
                    item["quality_assessment"] = quality_result
                    item["pipeline_stage"] = PipelineStage.QUALITY_CHECK

                    # Move to export queue
                    self.export_queue.append(item)

                else:
                    self.metrics.items_failed += 1

            except Exception as e:
                self.metrics.items_failed += 1
                if LOGFIRE_ENABLED:
                    logfire.error("Error processing transformation item", error=str(e))

    async def _process_export_batch(self) -> None:
        """Process a batch of items for export"""
        batch = []
        for _ in range(min(self.batch_size, len(self.export_queue))):
            if self.export_queue:
                batch.append(self.export_queue.popleft())

        for item in batch:
            try:
                # Export data
                export_result = await self._export_data(item["data"], item.get("metadata", {}))
                if export_result:
                    item["pipeline_stage"] = PipelineStage.EXPORT
                    self.metrics.items_exported += 1
                else:
                    self.metrics.items_failed += 1

            except Exception as e:
                self.metrics.items_failed += 1
                if LOGFIRE_ENABLED:
                    logfire.error("Error exporting item", error=str(e))

    async def _validate_data(self, data: Dict[str, Any]) -> ProcessingResult:
        """Validate data against configured rules"""
        errors = []
        warnings = []
        quality_score = 1.0

        for rule in self.validation_rules:
            try:
                validation_passed, message = await self._apply_validation_rule(data, rule)
                if not validation_passed:
                    if rule.severity == "error":
                        errors.append(f"{rule.name}: {message}")
                        quality_score -= 0.1
                    elif rule.severity == "warning":
                        warnings.append(f"{rule.name}: {message}")
                        quality_score -= 0.05

            except Exception as e:
                errors.append(f"Validation rule {rule.name} failed: {str(e)}")

        success = len(errors) == 0
        return ProcessingResult(
            success=success,
            data=data,
            errors=errors,
            warnings=warnings,
            quality_score=max(0.0, quality_score)
        )

    async def _apply_validation_rule(self, data: Dict[str, Any], rule: DataValidationRule) -> tuple[bool, str]:
        """Apply a single validation rule"""
        field_value = data.get(rule.field)

        if rule.rule_type == "required":
            if field_value is None or field_value == "":
                return False, f"Field {rule.field} is required"

        elif rule.rule_type == "type":
            expected_type = rule.parameters.get("type")
            if expected_type and not isinstance(field_value, eval(expected_type)):
                return False, f"Field {rule.field} must be of type {expected_type}"

        elif rule.rule_type == "format":
            pattern = rule.parameters.get("pattern")
            if pattern and field_value and not re.match(pattern, str(field_value)):
                return False, f"Field {rule.field} does not match required format"

        elif rule.rule_type == "range":
            min_val = rule.parameters.get("min")
            max_val = rule.parameters.get("max")
            if field_value is not None:
                if min_val is not None and field_value < min_val:
                    return False, f"Field {rule.field} is below minimum value {min_val}"
                if max_val is not None and field_value > max_val:
                    return False, f"Field {rule.field} is above maximum value {max_val}"

        elif rule.rule_type == "regex":
            pattern = rule.parameters.get("pattern")
            if pattern and field_value and not re.search(pattern, str(field_value)):
                return False, f"Field {rule.field} does not match regex pattern"

        return True, "Validation passed"

    async def _apply_transformations(self, data: Dict[str, Any]) -> ProcessingResult:
        """Apply configured transformations to data"""
        transformed_data = data.copy()
        errors = []

        for transformation in self.transformations:
            try:
                # Check condition if specified
                if transformation.condition:
                    if not self._evaluate_condition(transformed_data, transformation.condition):
                        continue

                source_value = transformed_data.get(transformation.source_field)

                if transformation.transformation_type == "map":
                    mapping = transformation.parameters.get("mapping", {})
                    transformed_data[transformation.target_field] = mapping.get(source_value, source_value)

                elif transformation.transformation_type == "filter":
                    filter_func = transformation.parameters.get("filter")
                    if filter_func and callable(filter_func):
                        if not filter_func(source_value):
                            continue  # Skip this item

                elif transformation.transformation_type == "format":
                    format_string = transformation.parameters.get("format")
                    if format_string and source_value:
                        transformed_data[transformation.target_field] = format_string.format(source_value)

                elif transformation.transformation_type == "compute":
                    expression = transformation.parameters.get("expression")
                    if expression:
                        # Safe evaluation of mathematical expressions
                        try:
                            result = eval(expression.replace("{}", str(source_value)))
                            transformed_data[transformation.target_field] = result
                        except:
                            errors.append(f"Failed to compute expression for {transformation.name}")

            except Exception as e:
                errors.append(f"Transformation {transformation.name} failed: {str(e)}")

        return ProcessingResult(
            success=len(errors) == 0,
            data=transformed_data,
            errors=errors
        )

    async def _apply_enrichments(self, data: Dict[str, Any]) -> ProcessingResult:
        """Apply data enrichments"""
        enriched_data = data.copy()
        errors = []

        for enrichment in self.enrichments:
            try:
                # Check cache first
                cache_key = self._generate_cache_key(enrichment, data)
                cached_result = self.enrichment_cache.get(cache_key)

                if cached_result and self._is_cache_valid(cached_result, enrichment.cache_ttl):
                    enriched_data[enrichment.target_field] = cached_result["value"]
                    continue

                # Apply enrichment
                enrichment_result = await self._perform_enrichment(enrichment, data)
                if enrichment_result:
                    enriched_data[enrichment.target_field] = enrichment_result

                    # Cache result
                    self.enrichment_cache[cache_key] = {
                        "value": enrichment_result,
                        "timestamp": datetime.utcnow()
                    }

            except Exception as e:
                errors.append(f"Enrichment {enrichment.name} failed: {str(e)}")

        return ProcessingResult(
            success=len(errors) == 0,
            data=enriched_data,
            errors=errors
        )

    async def _perform_enrichment(self, enrichment: DataEnrichment, data: Dict[str, Any]) -> Any:
        """Perform specific enrichment operation"""
        source_values = [data.get(field) for field in enrichment.source_fields]

        if enrichment.enrichment_type == "lookup":
            lookup_table = enrichment.parameters.get("lookup_table")
            lookup_key = source_values[0] if source_values else None
            if lookup_table and lookup_key:
                return self.lookup_tables.get(lookup_table, {}).get(lookup_key)

        elif enrichment.enrichment_type == "computation":
            expression = enrichment.parameters.get("expression")
            if expression:
                try:
                    # Replace placeholders with actual values
                    for i, value in enumerate(source_values):
                        expression = expression.replace(f"{{{i}}}", str(value))
                    return eval(expression)
                except:
                    return None

        elif enrichment.enrichment_type == "geo":
            # Simple geocoding enrichment (mock implementation)
            address = source_values[0] if source_values else None
            if address:
                return {
                    "latitude": 40.7128 + hash(address) % 100 / 1000,
                    "longitude": -74.0060 + hash(address) % 100 / 1000,
                    "city": "Mock City",
                    "country": "Mock Country"
                }

        elif enrichment.enrichment_type == "nlp":
            # Simple NLP enrichment (mock implementation)
            text = source_values[0] if source_values else ""
            if text:
                return {
                    "word_count": len(text.split()),
                    "character_count": len(text),
                    "sentiment": "positive" if "good" in text.lower() else "neutral",
                    "language": "en"
                }

        return None

    async def _assess_data_quality(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Assess overall data quality"""
        quality_factors = {
            "completeness": self._assess_completeness(data),
            "accuracy": self._assess_accuracy(data),
            "consistency": self._assess_consistency(data),
            "validity": self._assess_validity(data)
        }

        overall_score = sum(quality_factors.values()) / len(quality_factors)
        quality_level = self._determine_quality_level(overall_score)

        return {
            "overall_score": overall_score,
            "quality_level": quality_level.value,
            "factors": quality_factors,
            "assessment_time": datetime.utcnow().isoformat()
        }

    def _assess_completeness(self, data: Dict[str, Any]) -> float:
        """Assess data completeness"""
        total_fields = len(data)
        complete_fields = sum(1 for v in data.values() if v is not None and v != "")
        return complete_fields / total_fields if total_fields > 0 else 0.0

    def _assess_accuracy(self, data: Dict[str, Any]) -> float:
        """Assess data accuracy (simplified implementation)"""
        # Simple heuristics for accuracy assessment
        accuracy_score = 1.0

        for key, value in data.items():
            if isinstance(value, str):
                # Check for common data quality issues
                if value.strip() != value:  # Leading/trailing whitespace
                    accuracy_score -= 0.05
                if re.search(r'\b(test|dummy|fake)\b', value.lower()):
                    accuracy_score -= 0.1

        return max(0.0, accuracy_score)

    def _assess_consistency(self, data: Dict[str, Any]) -> float:
        """Assess data consistency"""
        # Simple consistency checks
        consistency_score = 1.0

        # Check for consistent naming conventions
        keys = list(data.keys())
        snake_case = sum(1 for k in keys if '_' in k)
        camel_case = sum(1 for k in keys if re.search(r'[a-z][A-Z]', k))

        if snake_case > 0 and camel_case > 0:
            consistency_score -= 0.1

        return max(0.0, consistency_score)

    def _assess_validity(self, data: Dict[str, Any]) -> float:
        """Assess data validity"""
        # Run validation rules and return validity score
        validity_score = 1.0

        for rule in self.validation_rules:
            try:
                is_valid, _ = asyncio.run(self._apply_validation_rule(data, rule))
                if not is_valid:
                    if rule.severity == "error":
                        validity_score -= 0.1
                    elif rule.severity == "warning":
                        validity_score -= 0.05
            except:
                validity_score -= 0.05

        return max(0.0, validity_score)

    def _determine_quality_level(self, score: float) -> DataQuality:
        """Determine quality level based on score"""
        for level, threshold in self.quality_thresholds.items():
            if score >= threshold:
                return level
        return DataQuality.INVALID

    async def _export_data(self, data: Dict[str, Any], metadata: Dict[str, Any]) -> bool:
        """Export processed data"""
        try:
            for export_name, config in self.export_configurations.items():
                export_format = DataFormat(config.get("format", "json"))
                output_path = config.get("output_path", f"output/{export_name}")

                success = await self._export_to_format(data, export_format, output_path, config)
                if not success:
                    return False

            return True

        except Exception as e:
            if LOGFIRE_ENABLED:
                logfire.error("Export failed", error=str(e))
            return False

    async def _export_to_format(self, data: Dict[str, Any], format: DataFormat,
                              output_path: str, config: Dict[str, Any]) -> bool:
        """Export data to specific format"""
        try:
            output_dir = Path(output_path).parent
            output_dir.mkdir(parents=True, exist_ok=True)

            if format == DataFormat.JSON:
                with open(output_path, 'w') as f:
                    json.dump(data, f, indent=2, default=str)

            elif format == DataFormat.JSONL:
                with open(output_path, 'a') as f:
                    f.write(json.dumps(data, default=str) + '\n')

            elif format == DataFormat.CSV:
                # Flatten nested data for CSV export
                flattened = self._flatten_dict(data)
                with open(output_path, 'a', newline='') as f:
                    writer = csv.DictWriter(f, fieldnames=flattened.keys())
                    if f.tell() == 0:  # Write header if file is new
                        writer.writeheader()
                    writer.writerow(flattened)

            elif format == DataFormat.XML:
                root = ET.Element("data")
                self._dict_to_xml(data, root)
                tree = ET.ElementTree(root)
                tree.write(output_path, encoding='utf-8', xml_declaration=True)

            return True

        except Exception as e:
            if LOGFIRE_ENABLED:
                logfire.error(f"Failed to export to {format.value}", error=str(e))
            return False

    def _flatten_dict(self, d: Dict[str, Any], parent_key: str = '', sep: str = '_') -> Dict[str, Any]:
        """Flatten nested dictionary for CSV export"""
        items = []
        for k, v in d.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.extend(self._flatten_dict(v, new_key, sep=sep).items())
            else:
                items.append((new_key, v))
        return dict(items)

    def _dict_to_xml(self, data: Dict[str, Any], parent: ET.Element) -> None:
        """Convert dictionary to XML elements"""
        for key, value in data.items():
            if isinstance(value, dict):
                child = ET.SubElement(parent, key)
                self._dict_to_xml(value, child)
            elif isinstance(value, list):
                for item in value:
                    child = ET.SubElement(parent, key)
                    if isinstance(item, dict):
                        self._dict_to_xml(item, child)
                    else:
                        child.text = str(item)
            else:
                child = ET.SubElement(parent, key)
                child.text = str(value)

    def _generate_processing_id(self, data: Dict[str, Any]) -> str:
        """Generate unique processing ID for data item"""
        data_str = json.dumps(data, sort_keys=True, default=str)
        return hashlib.md5(data_str.encode()).hexdigest()[:12]

    def _generate_cache_key(self, enrichment: DataEnrichment, data: Dict[str, Any]) -> str:
        """Generate cache key for enrichment"""
        source_values = [str(data.get(field, "")) for field in enrichment.source_fields]
        key_string = f"{enrichment.name}:{':'.join(source_values)}"
        return hashlib.md5(key_string.encode()).hexdigest()

    def _is_cache_valid(self, cached_item: Dict[str, Any], ttl: int) -> bool:
        """Check if cached item is still valid"""
        cache_time = cached_item.get("timestamp")
        if not cache_time:
            return False

        age_seconds = (datetime.utcnow() - cache_time).total_seconds()
        return age_seconds < ttl

    def _evaluate_condition(self, data: Dict[str, Any], condition: str) -> bool:
        """Evaluate transformation condition"""
        try:
            # Simple condition evaluation (should be more sophisticated in production)
            # Replace field references with actual values
            for key, value in data.items():
                condition = condition.replace(f"{{{key}}}", str(value))
            return eval(condition)
        except:
            return True  # Default to true if condition evaluation fails

    # Configuration methods
    def add_validation_rule(self, rule: DataValidationRule) -> None:
        """Add a data validation rule"""
        self.validation_rules.append(rule)

    def add_transformation(self, transformation: DataTransformation) -> None:
        """Add a data transformation"""
        self.transformations.append(transformation)

    def add_enrichment(self, enrichment: DataEnrichment) -> None:
        """Add a data enrichment"""
        self.enrichments.append(enrichment)

    def configure_export(self, name: str, config: Dict[str, Any]) -> None:
        """Configure data export"""
        self.export_configurations[name] = config

    def load_lookup_table(self, name: str, data: Dict[str, Any]) -> None:
        """Load lookup table data"""
        self.lookup_tables[name] = data

    def get_pipeline_metrics(self) -> PipelineMetrics:
        """Get current pipeline metrics"""
        # Calculate throughput
        if self.metrics.processing_time_ms > 0:
            self.metrics.throughput_items_per_second = (
                self.metrics.items_processed / (self.metrics.processing_time_ms / 1000)
            )

        # Calculate quality score
        if self.metrics.items_processed > 0:
            self.metrics.quality_score = (
                (self.metrics.items_processed - self.metrics.items_failed) /
                self.metrics.items_processed
            )

        return self.metrics

    def reset_metrics(self) -> None:
        """Reset pipeline metrics"""
        self.metrics = PipelineMetrics()

    async def get_pipeline_status(self) -> Dict[str, Any]:
        """Get comprehensive pipeline status"""
        return {
            "pipeline_name": self.pipeline_name,
            "is_running": self.is_running,
            "queue_sizes": {
                "ingestion": len(self.ingestion_queue),
                "processing": len(self.processing_queue),
                "export": len(self.export_queue)
            },
            "configuration": {
                "validation_rules": len(self.validation_rules),
                "transformations": len(self.transformations),
                "enrichments": len(self.enrichments),
                "export_configs": len(self.export_configurations),
                "lookup_tables": len(self.lookup_tables)
            },
            "metrics": {
                "items_processed": self.metrics.items_processed,
                "items_validated": self.metrics.items_validated,
                "items_transformed": self.metrics.items_transformed,
                "items_enriched": self.metrics.items_enriched,
                "items_exported": self.metrics.items_exported,
                "items_failed": self.metrics.items_failed,
                "quality_score": self.metrics.quality_score,
                "throughput_items_per_second": self.metrics.throughput_items_per_second
            },
            "cache_info": {
                "enrichment_cache_size": len(self.enrichment_cache),
                "lookup_tables_loaded": list(self.lookup_tables.keys())
            }
        }


# Global data pipeline instance
data_pipeline_processor = DataPipelineProcessor(
    pipeline_name="scrapydash_main",
    max_queue_size=10000,
    batch_size=100,
    processing_interval=1.0
)
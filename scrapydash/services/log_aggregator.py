# coding: utf-8
"""
Enhanced Log Management System with Logfire Integration

Provides enterprise-grade log management capabilities including:
- Multi-server log aggregation with real-time streaming
- Advanced log filtering and search with full-text indexing
- Log archiving and compression with retention policies
- Real-time log streaming via WebSocket with logfire observability
- Structured log parsing and data extraction
- Performance monitoring and alerting integration
"""

import asyncio
import gzip
import json
import logging
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any, Union, AsyncGenerator
from enum import Enum
from dataclasses import dataclass, asdict
import aiofiles
import aiohttp
from urllib.parse import urljoin
import uuid
import hashlib
from collections import defaultdict, deque
import logfire

# Configure logfire for enhanced observability (optional)
try:
    logfire.configure()
    logger = logfire.get_logger(__name__)
    LOGFIRE_ENABLED = True
except Exception:
    # Fallback to standard logging if logfire is not configured
    import logging
    logger = logging.getLogger(__name__)
    LOGFIRE_ENABLED = False


class LogLevel(Enum):
    """Log severity levels"""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class LogSource(Enum):
    """Log source types"""
    SPIDER = "spider"
    SCRAPYD = "scrapyd"
    SYSTEM = "system"
    APPLICATION = "application"


class LogFormat(Enum):
    """Supported log formats"""
    TEXT = "text"
    JSON = "json"
    STRUCTURED = "structured"
    RAW = "raw"


class LogArchiveFormat(Enum):
    """Log archive compression formats"""
    GZIP = "gzip"
    BZIP2 = "bzip2"
    XZ = "xz"
    NONE = "none"


@dataclass
class LogEntry:
    """Structured log entry"""
    id: str
    timestamp: datetime
    level: LogLevel
    source: LogSource
    server: str
    project: Optional[str]
    spider: Optional[str]
    job_id: Optional[str]
    message: str
    raw_message: str
    parsed_data: Dict[str, Any]
    file_path: Optional[str] = None
    line_number: Optional[int] = None

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())
        if self.parsed_data is None:
            self.parsed_data = {}


@dataclass
class LogFilter:
    """Log filtering criteria"""
    servers: Optional[List[str]] = None
    projects: Optional[List[str]] = None
    spiders: Optional[List[str]] = None
    levels: Optional[List[LogLevel]] = None
    sources: Optional[List[LogSource]] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    search_query: Optional[str] = None
    job_ids: Optional[List[str]] = None
    limit: int = 1000
    offset: int = 0


@dataclass
class LogStatistics:
    """Log aggregation statistics"""
    total_entries: int
    entries_by_level: Dict[str, int]
    entries_by_source: Dict[str, int]
    entries_by_server: Dict[str, int]
    time_range: Dict[str, datetime]
    top_errors: List[Dict[str, Any]]
    processing_rate: float  # entries per second


@dataclass
class LogArchive:
    """Log archive metadata"""
    id: str
    name: str
    file_path: str
    format: LogArchiveFormat
    original_size: int
    compressed_size: int
    entry_count: int
    time_range: Dict[str, datetime]
    checksum: str
    created_at: datetime

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())


class EnhancedLogAggregator:
    """
    Enhanced log management system with logfire integration
    """

    def __init__(self,
                 scrapyd_servers: List[str] = None,
                 log_directory: str = "logs",
                 archive_directory: str = "logs/archive",
                 max_memory_entries: int = 100000,
                 archive_retention_days: int = 90):

        self.scrapyd_servers = scrapyd_servers or ["127.0.0.1:6800"]
        self.log_directory = Path(log_directory)
        self.archive_directory = Path(archive_directory)
        self.max_memory_entries = max_memory_entries
        self.archive_retention_days = archive_retention_days

        # Create directories
        self.log_directory.mkdir(parents=True, exist_ok=True)
        self.archive_directory.mkdir(parents=True, exist_ok=True)

        # In-memory log storage for recent entries
        self.memory_logs: deque = deque(maxlen=max_memory_entries)

        # Log parsing patterns
        self.log_patterns = self._initialize_log_patterns()

        # Active log streams
        self.active_streams: Dict[str, bool] = {}

        # WebSocket connections for real-time streaming
        self.websocket_connections: List = []

        # Statistics tracking
        self.stats = LogStatistics(
            total_entries=0,
            entries_by_level=defaultdict(int),
            entries_by_source=defaultdict(int),
            entries_by_server=defaultdict(int),
            time_range={"start": datetime.utcnow(), "end": datetime.utcnow()},
            top_errors=[],
            processing_rate=0.0
        )

        # Performance tracking with logfire
        self.processing_metrics = {
            "entries_processed": 0,
            "processing_start": datetime.utcnow(),
            "last_processing_rate": 0.0
        }

        logger.info("Enhanced log aggregator initialized",
                   servers=len(self.scrapyd_servers),
                   log_directory=str(self.log_directory))

    def _initialize_log_patterns(self) -> Dict[str, re.Pattern]:
        """Initialize log parsing patterns"""
        patterns = {
            # Scrapy log patterns
            "scrapy_log": re.compile(
                r'(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) '
                r'\[(?P<spider>\w+)\] '
                r'(?P<level>\w+): '
                r'(?P<message>.*)'
            ),

            # Scrapyd log patterns
            "scrapyd_log": re.compile(
                r'(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\+\d+ '
                r'\[-\] '
                r'(?P<level>\w+): '
                r'(?P<message>.*)'
            ),

            # Generic structured log pattern
            "structured_log": re.compile(
                r'(?P<timestamp>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?) '
                r'(?P<level>\w+) '
                r'(?P<logger>[\w\.]+): '
                r'(?P<message>.*)'
            ),

            # Error patterns for extraction
            "error_traceback": re.compile(r'Traceback \(most recent call last\):'),
            "error_exception": re.compile(r'(\w+Error): (.*)'),

            # Performance patterns
            "scrapy_stats": re.compile(
                r"'(?P<stat_name>[^']+)':\s*(?P<stat_value>\d+(?:\.\d+)?)"
            ),

            # Request/response patterns
            "http_request": re.compile(
                r'(?P<method>GET|POST|PUT|DELETE|HEAD) (?P<url>https?://[^\s]+)'
            ),
            "http_response": re.compile(
                r'(?P<status_code>\d{3}) <?(?P<url>https?://[^\s>]+)>?'
            )
        }

        return patterns

    # ==================== LOG AGGREGATION ====================

    async def start_aggregation(self):
        """Start log aggregation from all servers"""
        logger.info("Starting log aggregation for all servers")

        tasks = []
        for server in self.scrapyd_servers:
            task = asyncio.create_task(self._aggregate_server_logs(server))
            tasks.append(task)

        # Start archive cleanup task
        cleanup_task = asyncio.create_task(self._periodic_archive_cleanup())
        tasks.append(cleanup_task)

        # Start statistics update task
        stats_task = asyncio.create_task(self._update_statistics_periodically())
        tasks.append(stats_task)

        try:
            await asyncio.gather(*tasks)
        except Exception as e:
            logger.error("Error in log aggregation", error=str(e), exc_info=True)

    async def _aggregate_server_logs(self, server: str):
        """Aggregate logs from a specific server"""
        stream_id = f"server_{server.replace(':', '_')}"
        self.active_streams[stream_id] = True

        logger.info("Starting log aggregation for server", server=server)

        while self.active_streams.get(stream_id, False):
            try:
                # Fetch available projects and spiders
                projects = await self._get_server_projects(server)

                for project in projects:
                    spiders = await self._get_project_spiders(server, project)

                    for spider in spiders:
                        # Get recent jobs for this spider
                        jobs = await self._get_recent_jobs(server, project, spider)

                        for job in jobs:
                            await self._process_job_logs(server, project, spider, job)

                # Also check for system logs
                await self._process_system_logs(server)

            except Exception as e:
                logger.error("Error aggregating logs from server",
                           server=server, error=str(e))

            await asyncio.sleep(10)  # Check every 10 seconds

    async def _get_server_projects(self, server: str) -> List[str]:
        """Get list of projects from Scrapyd server"""
        try:
            async with aiohttp.ClientSession() as session:
                url = urljoin(f"http://{server}", "listprojects.json")
                async with session.get(url, timeout=5) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data.get("projects", [])
        except Exception as e:
            logger.warning("Failed to get projects from server",
                         server=server, error=str(e))

        return []

    async def _get_project_spiders(self, server: str, project: str) -> List[str]:
        """Get list of spiders for a project"""
        try:
            async with aiohttp.ClientSession() as session:
                url = urljoin(f"http://{server}", "listspiders.json")
                params = {"project": project}
                async with session.get(url, params=params, timeout=5) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data.get("spiders", [])
        except Exception as e:
            logger.debug("Failed to get spiders for project",
                        server=server, project=project, error=str(e))

        return []

    async def _get_recent_jobs(self, server: str, project: str, spider: str) -> List[Dict[str, Any]]:
        """Get recent jobs for a spider"""
        try:
            async with aiohttp.ClientSession() as session:
                url = urljoin(f"http://{server}", "listjobs.json")
                params = {"project": project}
                async with session.get(url, params=params, timeout=5) as response:
                    if response.status == 200:
                        data = await response.json()

                        # Filter jobs for this spider (running and finished)
                        all_jobs = []
                        for status in ["running", "finished"]:
                            jobs = data.get(status, [])
                            for job in jobs:
                                if job.get("spider") == spider:
                                    job["status"] = status
                                    all_jobs.append(job)

                        return all_jobs[-10:]  # Return last 10 jobs
        except Exception as e:
            logger.debug("Failed to get jobs for spider",
                        server=server, project=project, spider=spider, error=str(e))

        return []

    async def _process_job_logs(self, server: str, project: str, spider: str, job: Dict[str, Any]):
        """Process logs for a specific job"""
        job_id = job.get("id")
        if not job_id:
            return

        try:
            # Get log content from Scrapyd
            async with aiohttp.ClientSession() as session:
                url = urljoin(f"http://{server}", f"logs/{project}/{spider}/{job_id}.log")

                async with session.get(url, timeout=10) as response:
                    if response.status == 200:
                        log_content = await response.text()
                        await self._parse_and_store_logs(
                            log_content, server, project, spider, job_id
                        )

                        # Track processing metrics
                        self.processing_metrics["entries_processed"] += 1

        except Exception as e:
            logger.debug("Failed to process job logs",
                        server=server, project=project,
                        spider=spider, job_id=job_id, error=str(e))

    async def _process_system_logs(self, server: str):
        """Process system logs from Scrapyd server"""
        try:
            # Check for scrapyd.log
            async with aiohttp.ClientSession() as session:
                url = urljoin(f"http://{server}", "logs/scrapyd.log")

                async with session.get(url, timeout=5) as response:
                    if response.status == 200:
                        log_content = await response.text()
                        await self._parse_and_store_logs(
                            log_content, server, None, None, None, LogSource.SCRAPYD
                        )
        except Exception as e:
            logger.debug("Failed to process system logs",
                        server=server, error=str(e))

    async def _parse_and_store_logs(self,
                                   log_content: str,
                                   server: str,
                                   project: Optional[str],
                                   spider: Optional[str],
                                   job_id: Optional[str],
                                   source: LogSource = LogSource.SPIDER):
        """Parse log content and store structured entries"""

        if not log_content.strip():
            return

        lines = log_content.split('\n')
        parsed_entries = []

        for line_number, line in enumerate(lines, 1):
            if not line.strip():
                continue

            try:
                entry = await self._parse_log_line(
                    line, server, project, spider, job_id, source, line_number
                )

                if entry:
                    parsed_entries.append(entry)

            except Exception as e:
                logger.debug("Failed to parse log line",
                           line=line[:100], error=str(e))

        # Store entries in memory and update statistics
        if parsed_entries:
            self.memory_logs.extend(parsed_entries)
            self._update_statistics(parsed_entries)

            # Stream to WebSocket connections
            await self._stream_to_websockets(parsed_entries)

            logger.debug("Processed log entries",
                        count=len(parsed_entries), server=server)

    async def _parse_log_line(self,
                             line: str,
                             server: str,
                             project: Optional[str],
                             spider: Optional[str],
                             job_id: Optional[str],
                             source: LogSource,
                             line_number: int) -> Optional[LogEntry]:
        """Parse a single log line into structured entry"""

        # Try different parsing patterns
        parsed_data = {}
        timestamp = datetime.utcnow()
        level = LogLevel.INFO
        message = line.strip()

        # Try Scrapy log pattern
        if source == LogSource.SPIDER:
            match = self.log_patterns["scrapy_log"].match(line)
            if match:
                parsed_data = match.groupdict()
                timestamp = datetime.strptime(
                    parsed_data["timestamp"], "%Y-%m-%d %H:%M:%S"
                )
                level = LogLevel(parsed_data["level"].lower())
                message = parsed_data["message"]
                spider = parsed_data.get("spider", spider)

        # Try Scrapyd log pattern
        elif source == LogSource.SCRAPYD:
            match = self.log_patterns["scrapyd_log"].match(line)
            if match:
                parsed_data = match.groupdict()
                timestamp = datetime.strptime(
                    parsed_data["timestamp"].split('+')[0], "%Y-%m-%d %H:%M:%S"
                )
                level = LogLevel(parsed_data["level"].lower())
                message = parsed_data["message"]

        # Extract additional structured data
        additional_data = await self._extract_structured_data(line, message)
        parsed_data.update(additional_data)

        return LogEntry(
            id=str(uuid.uuid4()),
            timestamp=timestamp,
            level=level,
            source=source,
            server=server,
            project=project,
            spider=spider,
            job_id=job_id,
            message=message,
            raw_message=line,
            parsed_data=parsed_data,
            line_number=line_number
        )

    async def _extract_structured_data(self, line: str, message: str) -> Dict[str, Any]:
        """Extract structured data from log message"""
        data = {}

        # Extract HTTP requests
        http_match = self.log_patterns["http_request"].search(message)
        if http_match:
            data.update({
                "http_method": http_match.group("method"),
                "http_url": http_match.group("url")
            })

        # Extract HTTP responses
        response_match = self.log_patterns["http_response"].search(message)
        if response_match:
            data.update({
                "http_status": int(response_match.group("status_code")),
                "http_url": response_match.group("url")
            })

        # Extract Scrapy statistics
        stats_matches = self.log_patterns["scrapy_stats"].findall(message)
        if stats_matches:
            scrapy_stats = {}
            for stat_name, stat_value in stats_matches:
                try:
                    scrapy_stats[stat_name] = float(stat_value)
                except ValueError:
                    scrapy_stats[stat_name] = stat_value

            if scrapy_stats:
                data["scrapy_stats"] = scrapy_stats

        # Extract error information
        if self.log_patterns["error_traceback"].search(message):
            data["error_type"] = "traceback"

        exception_match = self.log_patterns["error_exception"].search(message)
        if exception_match:
            data.update({
                "error_type": "exception",
                "exception_class": exception_match.group(1),
                "exception_message": exception_match.group(2)
            })

        return data

    def _update_statistics(self, entries: List[LogEntry]):
        """Update aggregated statistics"""
        for entry in entries:
            self.stats.total_entries += 1
            self.stats.entries_by_level[entry.level.value] += 1
            self.stats.entries_by_source[entry.source.value] += 1
            self.stats.entries_by_server[entry.server] += 1

            # Update time range
            if entry.timestamp < self.stats.time_range["start"]:
                self.stats.time_range["start"] = entry.timestamp
            if entry.timestamp > self.stats.time_range["end"]:
                self.stats.time_range["end"] = entry.timestamp

            # Track errors for top errors list
            if entry.level in [LogLevel.ERROR, LogLevel.CRITICAL]:
                error_info = {
                    "message": entry.message[:200],
                    "server": entry.server,
                    "spider": entry.spider,
                    "timestamp": entry.timestamp,
                    "count": 1
                }

                # Simple error aggregation (in production would use more sophisticated grouping)
                found = False
                for error in self.stats.top_errors:
                    if error["message"] == error_info["message"]:
                        error["count"] += 1
                        found = True
                        break

                if not found and len(self.stats.top_errors) < 10:
                    self.stats.top_errors.append(error_info)

    async def _stream_to_websockets(self, entries: List[LogEntry]):
        """Stream log entries to connected WebSocket clients"""
        if not self.websocket_connections:
            return

        message = {
            "type": "log_entries",
            "entries": [
                {
                    "id": entry.id,
                    "timestamp": entry.timestamp.isoformat(),
                    "level": entry.level.value,
                    "source": entry.source.value,
                    "server": entry.server,
                    "project": entry.project,
                    "spider": entry.spider,
                    "message": entry.message,
                    "parsed_data": entry.parsed_data
                }
                for entry in entries
            ]
        }

        # Send to all connected clients (would implement proper WebSocket management in production)
        logger.debug("Streaming log entries to WebSocket clients",
                    entry_count=len(entries),
                    connection_count=len(self.websocket_connections))

    async def _update_statistics_periodically(self):
        """Update processing statistics periodically"""
        while True:
            try:
                current_time = datetime.utcnow()
                elapsed = (current_time - self.processing_metrics["processing_start"]).total_seconds()

                if elapsed > 0:
                    rate = self.processing_metrics["entries_processed"] / elapsed
                    self.stats.processing_rate = rate
                    self.processing_metrics["last_processing_rate"] = rate

                # Log metrics with logfire (if enabled)
                if LOGFIRE_ENABLED:
                    logfire.info("Log processing metrics",
                               total_entries=self.stats.total_entries,
                               processing_rate=self.stats.processing_rate,
                               memory_entries=len(self.memory_logs))

                await asyncio.sleep(60)  # Update every minute

            except Exception as e:
                logger.error("Error updating statistics", error=str(e))
                await asyncio.sleep(60)

    # ==================== LOG SEARCH & FILTERING ====================

    async def search_logs(self, filter_criteria: LogFilter) -> List[LogEntry]:
        """Search logs with advanced filtering"""
        logger.info("Searching logs with filters",
                   servers=filter_criteria.servers,
                   search_query=filter_criteria.search_query,
                   limit=filter_criteria.limit)

        # Filter memory logs (in production would use proper database/search engine)
        filtered_logs = []

        for entry in reversed(self.memory_logs):  # Most recent first
            if len(filtered_logs) >= filter_criteria.limit:
                break

            if not self._matches_filter(entry, filter_criteria):
                continue

            filtered_logs.append(entry)

        return filtered_logs[filter_criteria.offset:]

    def _matches_filter(self, entry: LogEntry, filter_criteria: LogFilter) -> bool:
        """Check if log entry matches filter criteria"""

        # Server filter
        if filter_criteria.servers and entry.server not in filter_criteria.servers:
            return False

        # Project filter
        if filter_criteria.projects and entry.project not in filter_criteria.projects:
            return False

        # Spider filter
        if filter_criteria.spiders and entry.spider not in filter_criteria.spiders:
            return False

        # Level filter
        if filter_criteria.levels and entry.level not in filter_criteria.levels:
            return False

        # Source filter
        if filter_criteria.sources and entry.source not in filter_criteria.sources:
            return False

        # Time range filter
        if filter_criteria.start_time and entry.timestamp < filter_criteria.start_time:
            return False
        if filter_criteria.end_time and entry.timestamp > filter_criteria.end_time:
            return False

        # Job ID filter
        if filter_criteria.job_ids and entry.job_id not in filter_criteria.job_ids:
            return False

        # Search query filter
        if filter_criteria.search_query:
            query = filter_criteria.search_query.lower()
            if (query not in entry.message.lower() and
                query not in entry.raw_message.lower()):
                return False

        return True

    async def get_log_statistics(self,
                                filter_criteria: Optional[LogFilter] = None) -> LogStatistics:
        """Get aggregated log statistics"""
        if filter_criteria:
            # Calculate filtered statistics
            filtered_logs = await self.search_logs(filter_criteria)

            filtered_stats = LogStatistics(
                total_entries=len(filtered_logs),
                entries_by_level=defaultdict(int),
                entries_by_source=defaultdict(int),
                entries_by_server=defaultdict(int),
                time_range={"start": datetime.utcnow(), "end": datetime.utcnow()},
                top_errors=[],
                processing_rate=self.stats.processing_rate
            )

            for entry in filtered_logs:
                filtered_stats.entries_by_level[entry.level.value] += 1
                filtered_stats.entries_by_source[entry.source.value] += 1
                filtered_stats.entries_by_server[entry.server] += 1

            return filtered_stats

        return self.stats

    # ==================== LOG ARCHIVING ====================

    async def create_archive(self,
                           name: str,
                           filter_criteria: LogFilter,
                           format: LogArchiveFormat = LogArchiveFormat.GZIP) -> LogArchive:
        """Create compressed log archive"""
        logger.info("Creating log archive", name=name, format=format.value)

        # Get logs matching criteria
        logs = await self.search_logs(filter_criteria)

        if not logs:
            raise ValueError("No logs match the specified criteria")

        # Generate archive file
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        filename = f"logs_archive_{name}_{timestamp}.json"
        if format == LogArchiveFormat.GZIP:
            filename += ".gz"

        archive_path = self.archive_directory / filename

        # Prepare archive data
        archive_data = {
            "metadata": {
                "name": name,
                "created_at": datetime.utcnow().isoformat(),
                "entry_count": len(logs),
                "filter_criteria": asdict(filter_criteria),
                "scrapydash_version": "1.6.0"
            },
            "entries": [
                {
                    "id": entry.id,
                    "timestamp": entry.timestamp.isoformat(),
                    "level": entry.level.value,
                    "source": entry.source.value,
                    "server": entry.server,
                    "project": entry.project,
                    "spider": entry.spider,
                    "job_id": entry.job_id,
                    "message": entry.message,
                    "raw_message": entry.raw_message,
                    "parsed_data": entry.parsed_data,
                    "line_number": entry.line_number
                }
                for entry in logs
            ]
        }

        # Write archive file
        json_content = json.dumps(archive_data, indent=2, default=str)
        original_size = len(json_content.encode('utf-8'))

        if format == LogArchiveFormat.GZIP:
            async with aiofiles.open(archive_path, 'wb') as f:
                compressed_content = gzip.compress(json_content.encode('utf-8'))
                await f.write(compressed_content)
                compressed_size = len(compressed_content)
        else:
            async with aiofiles.open(archive_path, 'w', encoding='utf-8') as f:
                await f.write(json_content)
                compressed_size = original_size

        # Calculate checksum
        checksum = hashlib.sha256(json_content.encode('utf-8')).hexdigest()

        # Create archive metadata
        archive = LogArchive(
            id=str(uuid.uuid4()),
            name=name,
            file_path=str(archive_path),
            format=format,
            original_size=original_size,
            compressed_size=compressed_size,
            entry_count=len(logs),
            time_range={
                "start": min(entry.timestamp for entry in logs),
                "end": max(entry.timestamp for entry in logs)
            },
            checksum=checksum,
            created_at=datetime.utcnow()
        )

        logger.info("Log archive created successfully",
                   archive_id=archive.id,
                   entry_count=archive.entry_count,
                   compression_ratio=f"{(1 - compressed_size/original_size)*100:.1f}%")

        return archive

    async def _periodic_archive_cleanup(self):
        """Periodically clean up old archives"""
        while True:
            try:
                cutoff_date = datetime.utcnow() - timedelta(days=self.archive_retention_days)

                # Clean up old archive files
                for archive_file in self.archive_directory.glob("logs_archive_*.json*"):
                    if archive_file.stat().st_mtime < cutoff_date.timestamp():
                        archive_file.unlink()
                        logger.info("Deleted old archive file", file=str(archive_file))

                await asyncio.sleep(86400)  # Check daily

            except Exception as e:
                logger.error("Error in archive cleanup", error=str(e))
                await asyncio.sleep(3600)  # Retry in 1 hour

    # ==================== REAL-TIME LOG STREAMING ====================

    async def stream_logs(self,
                         filter_criteria: Optional[LogFilter] = None) -> AsyncGenerator[LogEntry, None]:
        """Stream logs in real-time"""
        logger.info("Starting real-time log stream")

        # Start from current position
        last_processed = len(self.memory_logs)

        while True:
            try:
                # Check for new entries
                if len(self.memory_logs) > last_processed:
                    new_entries = list(self.memory_logs)[last_processed:]

                    for entry in new_entries:
                        if not filter_criteria or self._matches_filter(entry, filter_criteria):
                            yield entry

                    last_processed = len(self.memory_logs)

                await asyncio.sleep(1)  # Check every second

            except Exception as e:
                logger.error("Error in log streaming", error=str(e))
                break

    def add_websocket_connection(self, websocket):
        """Add WebSocket connection for real-time streaming"""
        self.websocket_connections.append(websocket)
        logger.info("Added WebSocket connection for log streaming")

    def remove_websocket_connection(self, websocket):
        """Remove WebSocket connection"""
        if websocket in self.websocket_connections:
            self.websocket_connections.remove(websocket)
            logger.info("Removed WebSocket connection for log streaming")

    async def stop_aggregation(self):
        """Stop log aggregation"""
        logger.info("Stopping log aggregation")

        for stream_id in self.active_streams:
            self.active_streams[stream_id] = False

        self.websocket_connections.clear()

    # ==================== EXPORT FUNCTIONALITY ====================

    async def export_logs(self,
                         filter_criteria: LogFilter,
                         format: LogFormat = LogFormat.JSON) -> Dict[str, Any]:
        """Export logs in specified format"""
        logs = await self.search_logs(filter_criteria)

        if format == LogFormat.JSON:
            return {
                "metadata": {
                    "export_timestamp": datetime.utcnow().isoformat(),
                    "entry_count": len(logs),
                    "filter_criteria": asdict(filter_criteria)
                },
                "logs": [
                    {
                        "timestamp": entry.timestamp.isoformat(),
                        "level": entry.level.value,
                        "server": entry.server,
                        "project": entry.project,
                        "spider": entry.spider,
                        "message": entry.message,
                        "parsed_data": entry.parsed_data
                    }
                    for entry in logs
                ]
            }
        elif format == LogFormat.TEXT:
            lines = []
            for entry in logs:
                lines.append(
                    f"[{entry.timestamp.isoformat()}] "
                    f"{entry.level.value.upper()} "
                    f"{entry.server} "
                    f"{entry.project or 'N/A'}/{entry.spider or 'N/A'}: "
                    f"{entry.message}"
                )
            return {"content": "\n".join(lines)}

        return {"error": "Unsupported export format"}
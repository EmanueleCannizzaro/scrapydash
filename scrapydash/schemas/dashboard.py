# coding: utf-8
"""
Pydantic schemas for sophisticated job execution dashboard
"""
from typing import Optional, List, Dict, Any, Union
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field, ConfigDict


class TimeRange(str, Enum):
    """Time range options for dashboard data"""
    LAST_HOUR = "1h"
    LAST_6_HOURS = "6h"
    LAST_24_HOURS = "24h"
    LAST_7_DAYS = "7d"
    LAST_30_DAYS = "30d"
    CUSTOM = "custom"


class ChartType(str, Enum):
    """Chart visualization types"""
    LINE = "line"
    BAR = "bar"
    PIE = "pie"
    AREA = "area"
    SCATTER = "scatter"
    HEATMAP = "heatmap"
    GAUGE = "gauge"


class DashboardMetric(BaseModel):
    """Single dashboard metric"""
    name: str = Field(..., description="Metric name")
    value: Union[int, float, str] = Field(..., description="Current metric value")
    previous_value: Optional[Union[int, float]] = Field(None, description="Previous period value")
    change_percentage: Optional[float] = Field(None, description="Percentage change")
    trend: Optional[str] = Field(None, description="Trend direction: up/down/stable")
    unit: Optional[str] = Field(None, description="Metric unit")
    description: Optional[str] = Field(None, description="Metric description")
    
    model_config = ConfigDict(from_attributes=True)


class TimeSeriesDataPoint(BaseModel):
    """Time series data point"""
    timestamp: datetime = Field(..., description="Data timestamp")
    value: Union[int, float] = Field(..., description="Data value")
    label: Optional[str] = Field(None, description="Data point label")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")
    
    model_config = ConfigDict(from_attributes=True)


class ChartData(BaseModel):
    """Chart data structure"""
    chart_id: str = Field(..., description="Unique chart identifier")
    title: str = Field(..., description="Chart title")
    chart_type: ChartType = Field(..., description="Chart visualization type")
    
    # Data
    datasets: List[Dict[str, Any]] = Field(..., description="Chart datasets")
    labels: Optional[List[str]] = Field(None, description="Chart labels")
    
    # Configuration
    options: Dict[str, Any] = Field(default_factory=dict, description="Chart.js options")
    responsive: bool = Field(True, description="Responsive chart")
    
    # Metadata
    last_updated: datetime = Field(..., description="Last update timestamp")
    update_interval: Optional[int] = Field(None, description="Auto-update interval in seconds")
    
    model_config = ConfigDict(from_attributes=True)


class JobExecutionStatus(BaseModel):
    """Real-time job execution status"""
    execution_id: int = Field(..., description="Job execution ID")
    job_id: str = Field(..., description="Job identifier")
    spider_name: str = Field(..., description="Spider name")
    project_name: str = Field(..., description="Project name")
    
    # Status information
    status: str = Field(..., description="Current execution status")
    progress_percentage: Optional[float] = Field(None, description="Progress percentage (0-100)")
    
    # Timing information
    started_at: Optional[datetime] = Field(None, description="Start timestamp")
    estimated_completion: Optional[datetime] = Field(None, description="Estimated completion time")
    elapsed_time: Optional[float] = Field(None, description="Elapsed time in seconds")
    remaining_time: Optional[float] = Field(None, description="Estimated remaining time in seconds")
    
    # Progress metrics
    pages_scraped: int = Field(0, description="Pages scraped so far")
    items_parsed: int = Field(0, description="Items parsed so far")
    errors_count: int = Field(0, description="Error count")
    
    # Performance metrics
    pages_per_minute: Optional[float] = Field(None, description="Current scraping rate")
    items_per_minute: Optional[float] = Field(None, description="Current parsing rate")
    
    # Resource usage
    memory_usage_mb: Optional[float] = Field(None, description="Current memory usage")
    cpu_usage_percent: Optional[float] = Field(None, description="Current CPU usage")
    
    # Node information
    node_url: Optional[str] = Field(None, description="Executing node URL")
    scrapyd_job_id: Optional[str] = Field(None, description="Scrapyd job ID")
    
    model_config = ConfigDict(from_attributes=True)


class DashboardWidget(BaseModel):
    """Dashboard widget configuration"""
    widget_id: str = Field(..., description="Unique widget identifier")
    title: str = Field(..., description="Widget title")
    widget_type: str = Field(..., description="Widget type: metric/chart/table/log")
    
    # Layout
    position: Dict[str, int] = Field(..., description="Widget position (x, y, w, h)")
    resizable: bool = Field(True, description="Widget is resizable")
    movable: bool = Field(True, description="Widget is movable")
    
    # Configuration
    config: Dict[str, Any] = Field(default_factory=dict, description="Widget-specific configuration")
    data_source: str = Field(..., description="Data source identifier")
    refresh_interval: Optional[int] = Field(None, description="Auto-refresh interval in seconds")
    
    # Filters and parameters
    filters: Dict[str, Any] = Field(default_factory=dict, description="Applied filters")
    time_range: Optional[TimeRange] = Field(None, description="Time range for data")
    
    model_config = ConfigDict(from_attributes=True)


class DashboardLayout(BaseModel):
    """Complete dashboard layout configuration"""
    dashboard_id: str = Field(..., description="Dashboard identifier")
    name: str = Field(..., description="Dashboard name")
    description: Optional[str] = Field(None, description="Dashboard description")
    
    # Layout configuration
    widgets: List[DashboardWidget] = Field(..., description="Dashboard widgets")
    grid_config: Dict[str, Any] = Field(default_factory=dict, description="Grid layout configuration")
    
    # Settings
    auto_refresh: bool = Field(True, description="Auto-refresh enabled")
    refresh_interval: int = Field(30, description="Global refresh interval in seconds")
    theme: str = Field("light", description="Dashboard theme")
    
    # Metadata
    created_by: Optional[str] = Field(None, description="Dashboard creator")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")
    is_default: bool = Field(False, description="Default dashboard")
    
    model_config = ConfigDict(from_attributes=True)


class LiveJobMetrics(BaseModel):
    """Live aggregated job metrics"""
    # Current status counts
    running_jobs: int = Field(0, description="Currently running jobs")
    pending_jobs: int = Field(0, description="Pending jobs")
    completed_last_hour: int = Field(0, description="Completed in last hour")
    failed_last_hour: int = Field(0, description="Failed in last hour")
    
    # Performance metrics
    total_pages_scraped: int = Field(0, description="Total pages scraped today")
    total_items_parsed: int = Field(0, description="Total items parsed today")
    average_success_rate: float = Field(0.0, description="Average success rate")
    average_runtime: float = Field(0.0, description="Average job runtime in minutes")
    
    # Resource metrics
    total_memory_usage: float = Field(0.0, description="Total memory usage in MB")
    total_cpu_usage: float = Field(0.0, description="Total CPU usage percentage")
    active_nodes: int = Field(0, description="Number of active nodes")
    
    # Trend data
    hourly_job_counts: List[int] = Field(default_factory=list, description="Jobs per hour (last 24 hours)")
    hourly_success_rates: List[float] = Field(default_factory=list, description="Success rates per hour")
    
    # Update timestamp
    updated_at: datetime = Field(..., description="Metrics update timestamp")
    
    model_config = ConfigDict(from_attributes=True)


class ExecutionLog(BaseModel):
    """Job execution log entry"""
    log_id: str = Field(..., description="Log entry identifier")
    execution_id: int = Field(..., description="Job execution ID")
    timestamp: datetime = Field(..., description="Log timestamp")
    level: str = Field(..., description="Log level")
    message: str = Field(..., description="Log message")
    spider_name: str = Field(..., description="Spider name")
    node_url: Optional[str] = Field(None, description="Source node URL")
    
    # Parsed metadata
    pages_scraped: Optional[int] = Field(None, description="Parsed pages count")
    items_scraped: Optional[int] = Field(None, description="Parsed items count")
    error_type: Optional[str] = Field(None, description="Error type if applicable")
    
    model_config = ConfigDict(from_attributes=True)


class NodePerformance(BaseModel):
    """Individual node performance metrics"""
    node_url: str = Field(..., description="Node URL")
    node_name: str = Field(..., description="Node display name")
    
    # Status
    is_online: bool = Field(..., description="Node online status")
    response_time_ms: float = Field(..., description="Response time in milliseconds")
    
    # Job metrics
    running_jobs: int = Field(0, description="Currently running jobs")
    pending_jobs: int = Field(0, description="Pending jobs")
    completed_today: int = Field(0, description="Jobs completed today")
    failed_today: int = Field(0, description="Jobs failed today")
    
    # Resource usage
    cpu_usage: float = Field(0.0, description="CPU usage percentage")
    memory_usage: float = Field(0.0, description="Memory usage percentage")
    disk_usage: float = Field(0.0, description="Disk usage percentage")
    
    # Performance metrics
    average_job_duration: float = Field(0.0, description="Average job duration in minutes")
    success_rate_24h: float = Field(0.0, description="24-hour success rate")
    pages_per_minute: float = Field(0.0, description="Pages per minute rate")
    
    # Health indicators
    health_score: float = Field(100.0, description="Overall health score (0-100)")
    last_heartbeat: datetime = Field(..., description="Last heartbeat timestamp")
    uptime_hours: float = Field(0.0, description="Uptime in hours")
    
    model_config = ConfigDict(from_attributes=True)


class AlertDefinition(BaseModel):
    """Dashboard alert definition"""
    alert_id: str = Field(..., description="Alert identifier")
    name: str = Field(..., description="Alert name")
    description: Optional[str] = Field(None, description="Alert description")
    
    # Trigger conditions
    metric_name: str = Field(..., description="Metric to monitor")
    operator: str = Field(..., description="Comparison operator: >, <, >=, <=, ==, !=")
    threshold: float = Field(..., description="Alert threshold value")
    duration_minutes: int = Field(5, description="Condition duration in minutes")
    
    # Alert settings
    severity: str = Field("warning", description="Alert severity: info/warning/error/critical")
    enabled: bool = Field(True, description="Alert is active")
    
    # Notification settings
    notify_email: bool = Field(False, description="Send email notifications")
    notify_webhook: bool = Field(False, description="Send webhook notifications")
    webhook_url: Optional[str] = Field(None, description="Webhook URL")
    
    # State tracking
    current_value: Optional[float] = Field(None, description="Current metric value")
    is_triggered: bool = Field(False, description="Alert is currently triggered")
    last_triggered: Optional[datetime] = Field(None, description="Last trigger timestamp")
    
    model_config = ConfigDict(from_attributes=True)


class DashboardAlert(BaseModel):
    """Active dashboard alert"""
    alert_id: str = Field(..., description="Alert identifier")
    name: str = Field(..., description="Alert name")
    severity: str = Field(..., description="Alert severity")
    message: str = Field(..., description="Alert message")
    
    # Trigger information
    triggered_at: datetime = Field(..., description="Alert trigger timestamp")
    metric_name: str = Field(..., description="Triggered metric")
    current_value: float = Field(..., description="Current metric value")
    threshold: float = Field(..., description="Alert threshold")
    
    # Context
    spider_name: Optional[str] = Field(None, description="Related spider")
    project_name: Optional[str] = Field(None, description="Related project")
    node_url: Optional[str] = Field(None, description="Related node")
    
    # Status
    acknowledged: bool = Field(False, description="Alert acknowledged")
    acknowledged_by: Optional[str] = Field(None, description="Acknowledged by user")
    acknowledged_at: Optional[datetime] = Field(None, description="Acknowledgment timestamp")
    
    model_config = ConfigDict(from_attributes=True)


class DashboardData(BaseModel):
    """Complete dashboard data response"""
    dashboard_id: str = Field(..., description="Dashboard identifier")
    
    # Core metrics
    live_metrics: LiveJobMetrics = Field(..., description="Live job metrics")
    node_performance: List[NodePerformance] = Field(..., description="Node performance data")
    
    # Active executions
    running_executions: List[JobExecutionStatus] = Field(..., description="Currently running executions")
    recent_executions: List[JobExecutionStatus] = Field(..., description="Recently completed executions")
    
    # Charts and visualizations
    charts: List[ChartData] = Field(..., description="Dashboard charts")
    
    # Alerts
    active_alerts: List[DashboardAlert] = Field(default_factory=list, description="Active alerts")
    
    # Recent logs
    recent_logs: List[ExecutionLog] = Field(default_factory=list, description="Recent execution logs")
    
    # Metadata
    generated_at: datetime = Field(..., description="Data generation timestamp")
    cache_expires_at: Optional[datetime] = Field(None, description="Cache expiration timestamp")
    
    model_config = ConfigDict(from_attributes=True)


class DashboardFilter(BaseModel):
    """Dashboard data filters"""
    # Time range
    time_range: TimeRange = Field(TimeRange.LAST_24_HOURS, description="Time range for data")
    start_time: Optional[datetime] = Field(None, description="Custom start time")
    end_time: Optional[datetime] = Field(None, description="Custom end time")
    
    # Entity filters
    project_ids: Optional[List[int]] = Field(None, description="Filter by project IDs")
    spider_names: Optional[List[str]] = Field(None, description="Filter by spider names")
    node_urls: Optional[List[str]] = Field(None, description="Filter by node URLs")
    
    # Status filters
    job_statuses: Optional[List[str]] = Field(None, description="Filter by job statuses")
    
    # Performance filters
    min_success_rate: Optional[float] = Field(None, description="Minimum success rate filter")
    max_runtime: Optional[int] = Field(None, description="Maximum runtime filter in minutes")
    
    model_config = ConfigDict(from_attributes=True)


class ExportRequest(BaseModel):
    """Dashboard data export request"""
    export_format: str = Field(..., description="Export format: csv/json/excel/pdf")
    
    # Data selection
    include_metrics: bool = Field(True, description="Include metrics data")
    include_executions: bool = Field(True, description="Include execution data")
    include_logs: bool = Field(False, description="Include log data")
    include_charts: bool = Field(False, description="Include chart data")
    
    # Filters
    filters: DashboardFilter = Field(..., description="Data filters")
    
    # Export options
    file_name: Optional[str] = Field(None, description="Custom file name")
    compress: bool = Field(False, description="Compress output file")
    
    model_config = ConfigDict(from_attributes=True)
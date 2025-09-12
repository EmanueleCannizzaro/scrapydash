# coding: utf-8
"""
Pydantic schemas for advanced spider management
"""
from typing import Optional, List, Dict, Any, Union
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field, ConfigDict, validator


class SpiderStatus(str, Enum):
    """Spider status enumeration"""
    ACTIVE = "active"
    INACTIVE = "inactive"
    DEPRECATED = "deprecated"
    DEVELOPMENT = "development"
    TESTING = "testing"


class SpiderCategory(str, Enum):
    """Spider category enumeration"""
    E_COMMERCE = "e_commerce"
    NEWS = "news"
    SOCIAL_MEDIA = "social_media"
    REAL_ESTATE = "real_estate"
    JOB_LISTINGS = "job_listings"
    PRODUCT_CATALOG = "product_catalog"
    API_SCRAPER = "api_scraper"
    MONITORING = "monitoring"
    OTHER = "other"


class SpiderComplexity(str, Enum):
    """Spider complexity level"""
    SIMPLE = "simple"
    MODERATE = "moderate"
    COMPLEX = "complex"
    ENTERPRISE = "enterprise"


class SpiderTemplate(BaseModel):
    """Spider configuration template"""
    id: Optional[int] = None
    name: str = Field(..., description="Template name")
    description: Optional[str] = Field(None, description="Template description")
    category: SpiderCategory = Field(..., description="Spider category")
    complexity: SpiderComplexity = Field(..., description="Complexity level")
    
    # Template configuration
    default_settings: Dict[str, Any] = Field(default_factory=dict, description="Default Scrapy settings")
    required_arguments: List[str] = Field(default_factory=list, description="Required spider arguments")
    optional_arguments: List[str] = Field(default_factory=list, description="Optional spider arguments")
    
    # Code templates
    spider_code_template: str = Field(..., description="Spider code template")
    items_template: Optional[str] = Field(None, description="Items.py template")
    pipelines_template: Optional[str] = Field(None, description="Pipelines.py template")
    middlewares_template: Optional[str] = Field(None, description="Middlewares.py template")
    
    # Metadata
    author: Optional[str] = Field(None, description="Template author")
    version: str = Field("1.0", description="Template version")
    tags: List[str] = Field(default_factory=list, description="Template tags")
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    
    model_config = ConfigDict(from_attributes=True)


class SpiderConfiguration(BaseModel):
    """Spider configuration settings"""
    spider_name: str = Field(..., description="Spider name")
    project_id: int = Field(..., description="Project ID")
    
    # Basic configuration
    allowed_domains: List[str] = Field(default_factory=list, description="Allowed domains")
    start_urls: List[str] = Field(default_factory=list, description="Start URLs")
    custom_settings: Dict[str, Any] = Field(default_factory=dict, description="Custom spider settings")
    
    # Advanced configuration
    concurrent_requests: Optional[int] = Field(16, description="Concurrent requests")
    download_delay: Optional[float] = Field(0.0, description="Download delay in seconds")
    randomize_download_delay: Optional[bool] = Field(True, description="Randomize download delay")
    respect_robots_txt: Optional[bool] = Field(True, description="Respect robots.txt")
    
    # Headers and user agents
    default_headers: Dict[str, str] = Field(default_factory=dict, description="Default headers")
    user_agents: List[str] = Field(default_factory=list, description="User agent rotation list")
    
    # Retry and error handling
    retry_times: Optional[int] = Field(3, description="Retry attempts")
    retry_http_codes: List[int] = Field(default_factory=list, description="HTTP codes to retry")
    
    # Output configuration
    feeds: Dict[str, Dict[str, Any]] = Field(default_factory=dict, description="Feed exports configuration")
    
    model_config = ConfigDict(from_attributes=True)


class SpiderMetrics(BaseModel):
    """Spider performance metrics"""
    spider_name: str = Field(..., description="Spider name")
    project_id: int = Field(..., description="Project ID")
    
    # Execution metrics
    total_runs: int = Field(0, description="Total execution count")
    successful_runs: int = Field(0, description="Successful execution count")
    failed_runs: int = Field(0, description="Failed execution count")
    
    # Performance metrics
    avg_runtime_seconds: float = Field(0.0, description="Average runtime in seconds")
    avg_pages_per_minute: float = Field(0.0, description="Average pages per minute")
    avg_items_per_minute: float = Field(0.0, description="Average items per minute")
    avg_memory_usage_mb: float = Field(0.0, description="Average memory usage in MB")
    avg_cpu_usage_percent: float = Field(0.0, description="Average CPU usage percentage")
    
    # Data quality metrics
    success_rate: float = Field(0.0, description="Success rate (0.0-1.0)")
    data_quality_score: float = Field(0.0, description="Data quality score (0.0-100.0)")
    error_rate: float = Field(0.0, description="Error rate (0.0-1.0)")
    
    # Recent performance
    last_run_at: Optional[datetime] = Field(None, description="Last execution timestamp")
    last_run_duration: Optional[float] = Field(None, description="Last run duration in seconds")
    last_run_items: Optional[int] = Field(None, description="Items from last run")
    performance_trend: str = Field("stable", description="Performance trend: improving/stable/declining")
    
    # Health indicators
    health_score: float = Field(100.0, description="Overall health score (0.0-100.0)")
    issues: List[str] = Field(default_factory=list, description="Current issues or warnings")
    
    model_config = ConfigDict(from_attributes=True)


class SpiderProfile(BaseModel):
    """Comprehensive spider profile"""
    # Basic information
    spider_name: str = Field(..., description="Spider name")
    project_name: str = Field(..., description="Project name")
    project_id: int = Field(..., description="Project ID")
    
    # Classification
    status: SpiderStatus = Field(SpiderStatus.ACTIVE, description="Spider status")
    category: Optional[SpiderCategory] = Field(None, description="Spider category")
    complexity: Optional[SpiderComplexity] = Field(None, description="Complexity level")
    
    # Metadata
    description: Optional[str] = Field(None, description="Spider description")
    author: Optional[str] = Field(None, description="Spider author")
    version: Optional[str] = Field(None, description="Spider version")
    tags: List[str] = Field(default_factory=list, description="Spider tags")
    
    # Configuration
    configuration: Optional[SpiderConfiguration] = Field(None, description="Spider configuration")
    
    # Metrics and performance
    metrics: Optional[SpiderMetrics] = Field(None, description="Performance metrics")
    
    # Dependencies and requirements
    dependencies: List[str] = Field(default_factory=list, description="Python dependencies")
    scrapy_version: Optional[str] = Field(None, description="Required Scrapy version")
    python_version: Optional[str] = Field(None, description="Required Python version")
    
    # File information
    file_path: Optional[str] = Field(None, description="Spider file path")
    file_size: Optional[int] = Field(None, description="Spider file size in bytes")
    last_modified: Optional[datetime] = Field(None, description="Last modification time")
    
    # Runtime information
    is_deployed: bool = Field(False, description="Whether spider is deployed")
    deployment_nodes: List[str] = Field(default_factory=list, description="Nodes where spider is deployed")
    last_deployment: Optional[datetime] = Field(None, description="Last deployment time")
    
    model_config = ConfigDict(from_attributes=True)


class SpiderBatchOperation(BaseModel):
    """Batch operation on multiple spiders"""
    operation: str = Field(..., description="Operation type: deploy, undeploy, schedule, cancel, delete")
    spider_names: List[str] = Field(..., description="List of spider names")
    project_id: int = Field(..., description="Project ID")
    
    # Operation-specific parameters
    target_nodes: Optional[List[str]] = Field(None, description="Target deployment nodes")
    schedule_params: Optional[Dict[str, Any]] = Field(None, description="Scheduling parameters")
    force: bool = Field(False, description="Force operation even if risky")
    
    # Execution options
    parallel: bool = Field(True, description="Execute operations in parallel")
    max_concurrent: int = Field(5, description="Maximum concurrent operations")
    timeout_seconds: int = Field(300, description="Operation timeout")
    
    model_config = ConfigDict(from_attributes=True)


class SpiderBatchResult(BaseModel):
    """Result of batch spider operation"""
    operation: str = Field(..., description="Operation type")
    total_spiders: int = Field(..., description="Total number of spiders")
    successful: int = Field(..., description="Successfully processed spiders")
    failed: int = Field(..., description="Failed spiders")
    
    # Detailed results
    success_details: List[Dict[str, Any]] = Field(default_factory=list, description="Success details")
    failure_details: List[Dict[str, Any]] = Field(default_factory=list, description="Failure details")
    
    # Execution info
    started_at: datetime = Field(..., description="Operation start time")
    completed_at: Optional[datetime] = Field(None, description="Operation completion time")
    duration_seconds: Optional[float] = Field(None, description="Total duration")
    
    model_config = ConfigDict(from_attributes=True)


class SpiderSearchFilter(BaseModel):
    """Advanced spider search and filtering"""
    # Text search
    search_query: Optional[str] = Field(None, description="Text search query")
    search_fields: List[str] = Field(["name", "description"], description="Fields to search in")
    
    # Filters
    project_ids: Optional[List[int]] = Field(None, description="Filter by project IDs")
    statuses: Optional[List[SpiderStatus]] = Field(None, description="Filter by statuses")
    categories: Optional[List[SpiderCategory]] = Field(None, description="Filter by categories")
    complexity_levels: Optional[List[SpiderComplexity]] = Field(None, description="Filter by complexity")
    tags: Optional[List[str]] = Field(None, description="Filter by tags")
    authors: Optional[List[str]] = Field(None, description="Filter by authors")
    
    # Performance filters
    min_success_rate: Optional[float] = Field(None, description="Minimum success rate")
    max_error_rate: Optional[float] = Field(None, description="Maximum error rate")
    min_health_score: Optional[float] = Field(None, description="Minimum health score")
    
    # Date filters
    created_after: Optional[datetime] = Field(None, description="Created after date")
    created_before: Optional[datetime] = Field(None, description="Created before date")
    last_run_after: Optional[datetime] = Field(None, description="Last run after date")
    last_run_before: Optional[datetime] = Field(None, description="Last run before date")
    
    # Deployment filters
    is_deployed: Optional[bool] = Field(None, description="Filter by deployment status")
    deployment_nodes: Optional[List[str]] = Field(None, description="Filter by deployment nodes")
    
    # Sorting
    sort_by: str = Field("name", description="Sort field")
    sort_order: str = Field("asc", description="Sort order: asc or desc")
    
    # Pagination
    page: int = Field(1, description="Page number")
    page_size: int = Field(20, description="Items per page")
    
    model_config = ConfigDict(from_attributes=True)


class SpiderSearchResult(BaseModel):
    """Spider search result"""
    spiders: List[SpiderProfile] = Field(..., description="Found spiders")
    total: int = Field(..., description="Total matching spiders")
    page: int = Field(..., description="Current page")
    page_size: int = Field(..., description="Page size")
    total_pages: int = Field(..., description="Total pages")
    
    # Search metadata
    search_duration_ms: float = Field(..., description="Search duration in milliseconds")
    filters_applied: Dict[str, Any] = Field(..., description="Applied filters summary")
    
    model_config = ConfigDict(from_attributes=True)


class SpiderDeployment(BaseModel):
    """Spider deployment information"""
    spider_name: str = Field(..., description="Spider name")
    project_name: str = Field(..., description="Project name")
    project_id: int = Field(..., description="Project ID")
    
    # Deployment details
    deployment_id: str = Field(..., description="Unique deployment ID")
    target_nodes: List[str] = Field(..., description="Target deployment nodes")
    deployment_status: str = Field(..., description="Deployment status")
    
    # Deployment configuration
    version: Optional[str] = Field(None, description="Deployment version")
    settings_override: Dict[str, Any] = Field(default_factory=dict, description="Settings overrides")
    
    # Timestamps
    initiated_at: datetime = Field(..., description="Deployment initiation time")
    completed_at: Optional[datetime] = Field(None, description="Deployment completion time")
    
    # Results
    successful_nodes: List[str] = Field(default_factory=list, description="Successfully deployed nodes")
    failed_nodes: List[Dict[str, str]] = Field(default_factory=list, description="Failed nodes with errors")
    
    model_config = ConfigDict(from_attributes=True)


class SpiderComparisonReport(BaseModel):
    """Spider comparison report for analysis"""
    spider_names: List[str] = Field(..., description="Compared spider names")
    project_id: int = Field(..., description="Project ID")
    
    # Comparison metrics
    performance_comparison: Dict[str, Dict[str, float]] = Field(..., description="Performance metrics comparison")
    configuration_differences: Dict[str, Dict[str, Any]] = Field(..., description="Configuration differences")
    
    # Recommendations
    recommendations: List[str] = Field(default_factory=list, description="Optimization recommendations")
    best_practices: List[str] = Field(default_factory=list, description="Best practice suggestions")
    
    # Analysis metadata
    generated_at: datetime = Field(..., description="Report generation time")
    analysis_period_days: int = Field(..., description="Analysis period in days")
    
    model_config = ConfigDict(from_attributes=True)
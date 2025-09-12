# coding: utf-8
"""
Advanced spider management API endpoints
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, Depends, Query, BackgroundTasks
from sqlalchemy.orm import Session

from ..database import get_db
from ..services.spider_manager import spider_manager
from ..schemas.analytics import BaseResponse
from ..schemas.spider_management import (
    SpiderProfile, SpiderSearchFilter, SpiderSearchResult, SpiderMetrics,
    SpiderBatchOperation, SpiderBatchResult, SpiderTemplate, SpiderConfiguration,
    SpiderDeployment, SpiderComparisonReport, SpiderStatus, SpiderCategory, SpiderComplexity
)

router = APIRouter(prefix="/api/v2/spiders", tags=["Spider Management"])


@router.get("/search", response_model=SpiderSearchResult)
async def search_spiders(
    # Text search parameters
    search_query: Optional[str] = Query(None, description="Search query"),
    search_fields: List[str] = Query(["name", "description"], description="Fields to search in"),
    
    # Filter parameters
    project_ids: Optional[List[int]] = Query(None, description="Filter by project IDs"),
    statuses: Optional[List[SpiderStatus]] = Query(None, description="Filter by statuses"),
    categories: Optional[List[SpiderCategory]] = Query(None, description="Filter by categories"),
    complexity_levels: Optional[List[SpiderComplexity]] = Query(None, description="Filter by complexity"),
    tags: Optional[List[str]] = Query(None, description="Filter by tags"),
    authors: Optional[List[str]] = Query(None, description="Filter by authors"),
    
    # Performance filters
    min_success_rate: Optional[float] = Query(None, ge=0.0, le=1.0, description="Minimum success rate"),
    max_error_rate: Optional[float] = Query(None, ge=0.0, le=1.0, description="Maximum error rate"),
    min_health_score: Optional[float] = Query(None, ge=0.0, le=100.0, description="Minimum health score"),
    
    # Deployment filters
    is_deployed: Optional[bool] = Query(None, description="Filter by deployment status"),
    deployment_nodes: Optional[List[str]] = Query(None, description="Filter by deployment nodes"),
    
    # Sorting and pagination
    sort_by: str = Query("name", description="Sort field"),
    sort_order: str = Query("asc", description="Sort order: asc or desc"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
):
    """Advanced spider search with comprehensive filtering and sorting"""
    try:
        search_filter = SpiderSearchFilter(
            search_query=search_query,
            search_fields=search_fields,
            project_ids=project_ids,
            statuses=statuses,
            categories=categories,
            complexity_levels=complexity_levels,
            tags=tags,
            authors=authors,
            min_success_rate=min_success_rate,
            max_error_rate=max_error_rate,
            min_health_score=min_health_score,
            is_deployed=is_deployed,
            deployment_nodes=deployment_nodes,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            page_size=page_size
        )
        
        result = await spider_manager.search_spiders(search_filter)
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to search spiders: {str(e)}")


@router.get("/discover", response_model=BaseResponse)
async def discover_spiders(
    force_refresh: bool = Query(False, description="Force refresh of spider cache"),
    background_tasks: BackgroundTasks = BackgroundTasks()
):
    """Trigger spider discovery across all projects"""
    try:
        if force_refresh:
            # Run discovery in background for force refresh
            background_tasks.add_task(spider_manager.discovery_engine.discover_all_spiders, True)
            
            return BaseResponse(
                status="success",
                message="Spider discovery initiated in background",
                data={"refresh_forced": True}
            )
        else:
            # Quick discovery from cache
            spiders = await spider_manager.discovery_engine.discover_all_spiders(False)
            
            return BaseResponse(
                status="success",
                message=f"Discovered {len(spiders)} spiders",
                data={
                    "spider_count": len(spiders),
                    "projects_scanned": len(set(s.project_name for s in spiders)),
                    "cache_used": spider_manager.discovery_engine.last_scan is not None
                }
            )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to discover spiders: {str(e)}")


@router.get("/{spider_name}/profile", response_model=BaseResponse)
async def get_spider_profile(
    spider_name: str,
    project_id: int = Query(..., description="Project ID"),
    include_metrics: bool = Query(True, description="Include performance metrics")
):
    """Get comprehensive spider profile with metrics and deployment info"""
    try:
        spider_profile = await spider_manager.get_spider_profile(spider_name, project_id)
        
        if not spider_profile:
            raise HTTPException(status_code=404, detail=f"Spider '{spider_name}' not found in project {project_id}")
        
        return BaseResponse(
            status="success",
            data={"profile": spider_profile.dict()}
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get spider profile: {str(e)}")


@router.get("/{spider_name}/metrics", response_model=BaseResponse)
async def get_spider_metrics(
    spider_name: str,
    project_id: int = Query(..., description="Project ID"),
    period_days: int = Query(30, ge=1, le=365, description="Analysis period in days")
):
    """Get detailed spider performance metrics"""
    try:
        metrics = await spider_manager.metrics_calculator.calculate_spider_metrics(
            spider_name, project_id, period_days
        )
        
        return BaseResponse(
            status="success",
            data={"metrics": metrics.dict()}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get spider metrics: {str(e)}")


@router.get("/overview", response_model=BaseResponse)
async def get_spiders_overview():
    """Get overview of all spiders with summary statistics"""
    try:
        # Get all spiders
        all_spiders = await spider_manager.discovery_engine.discover_all_spiders()
        
        # Calculate summary statistics
        total_spiders = len(all_spiders)
        projects = set(s.project_name for s in all_spiders)
        categories = {}
        complexity_stats = {}
        status_stats = {}
        
        for spider in all_spiders:
            # Category distribution
            category = spider.category.value if spider.category else "unknown"
            categories[category] = categories.get(category, 0) + 1
            
            # Complexity distribution
            complexity = spider.complexity.value if spider.complexity else "unknown"
            complexity_stats[complexity] = complexity_stats.get(complexity, 0) + 1
            
            # Status distribution
            status = spider.status.value if spider.status else "unknown"
            status_stats[status] = status_stats.get(status, 0) + 1
        
        return BaseResponse(
            status="success",
            data={
                "overview": {
                    "total_spiders": total_spiders,
                    "total_projects": len(projects),
                    "category_distribution": categories,
                    "complexity_distribution": complexity_stats,
                    "status_distribution": status_stats,
                    "projects": list(projects)
                }
            }
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get spiders overview: {str(e)}")


@router.get("/templates", response_model=BaseResponse)
async def list_spider_templates(
    category: Optional[SpiderCategory] = Query(None, description="Filter by category"),
    complexity: Optional[SpiderComplexity] = Query(None, description="Filter by complexity")
):
    """List available spider templates"""
    try:
        # For now, return sample templates (in real implementation, these would be stored in database)
        templates = [
            {
                "id": 1,
                "name": "Basic E-commerce Spider",
                "description": "Template for scraping e-commerce product pages",
                "category": "e_commerce",
                "complexity": "moderate",
                "default_settings": {
                    "CONCURRENT_REQUESTS": 16,
                    "DOWNLOAD_DELAY": 1,
                    "RESPECT_ROBOTS_TXT": True
                },
                "required_arguments": ["start_urls"],
                "optional_arguments": ["max_pages", "categories"],
                "tags": ["ecommerce", "products", "scraping"],
                "author": "ScrapyDash Team",
                "version": "1.0"
            },
            {
                "id": 2,
                "name": "News Article Spider",
                "description": "Template for scraping news articles",
                "category": "news",
                "complexity": "simple",
                "default_settings": {
                    "CONCURRENT_REQUESTS": 8,
                    "DOWNLOAD_DELAY": 2,
                    "RESPECT_ROBOTS_TXT": True
                },
                "required_arguments": ["start_urls"],
                "optional_arguments": ["date_from", "date_to"],
                "tags": ["news", "articles", "content"],
                "author": "ScrapyDash Team",
                "version": "1.0"
            },
            {
                "id": 3,
                "name": "API Scraper Spider",
                "description": "Template for scraping REST APIs",
                "category": "api_scraper",
                "complexity": "complex",
                "default_settings": {
                    "CONCURRENT_REQUESTS": 32,
                    "DOWNLOAD_DELAY": 0.5,
                    "DEFAULT_REQUEST_HEADERS": {
                        "Accept": "application/json"
                    }
                },
                "required_arguments": ["api_endpoint", "api_key"],
                "optional_arguments": ["pagination", "filters"],
                "tags": ["api", "json", "rest"],
                "author": "ScrapyDash Team",
                "version": "1.0"
            }
        ]
        
        # Apply filters
        if category:
            templates = [t for t in templates if t["category"] == category.value]
        if complexity:
            templates = [t for t in templates if t["complexity"] == complexity.value]
        
        return BaseResponse(
            status="success",
            data={
                "templates": templates,
                "total": len(templates)
            }
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list spider templates: {str(e)}")


@router.post("/templates", response_model=BaseResponse)
async def create_spider_template(
    template: SpiderTemplate,
    db: Session = Depends(get_db)
):
    """Create a new spider template"""
    try:
        # In real implementation, save template to database
        # For now, return success response
        
        return BaseResponse(
            status="success",
            message="Spider template created successfully",
            data={
                "template_id": 4,  # Mock ID
                "name": template.name
            }
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create spider template: {str(e)}")


@router.post("/batch-operations", response_model=BaseResponse)
async def execute_batch_operation(
    operation: SpiderBatchOperation,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Execute batch operations on multiple spiders"""
    try:
        # Validate operation
        if not operation.spider_names:
            raise HTTPException(status_code=400, detail="No spiders specified for batch operation")
        
        if operation.operation not in ["deploy", "undeploy", "schedule", "cancel", "delete"]:
            raise HTTPException(status_code=400, detail="Invalid batch operation")
        
        # Execute batch operation in background
        background_tasks.add_task(
            _execute_batch_operation_background,
            operation
        )
        
        return BaseResponse(
            status="success",
            message=f"Batch {operation.operation} operation initiated for {len(operation.spider_names)} spiders",
            data={
                "operation_id": f"batch_{operation.operation}_{hash(tuple(operation.spider_names))}",
                "spider_count": len(operation.spider_names),
                "operation": operation.operation
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to execute batch operation: {str(e)}")


@router.get("/categories", response_model=BaseResponse)
async def get_spider_categories():
    """Get list of available spider categories"""
    try:
        categories = [
            {
                "value": category.value,
                "name": category.value.replace('_', ' ').title(),
                "description": _get_category_description(category)
            }
            for category in SpiderCategory
        ]
        
        return BaseResponse(
            status="success",
            data={"categories": categories}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get spider categories: {str(e)}")


@router.get("/complexity-levels", response_model=BaseResponse)
async def get_complexity_levels():
    """Get list of spider complexity levels"""
    try:
        levels = [
            {
                "value": level.value,
                "name": level.value.title(),
                "description": _get_complexity_description(level)
            }
            for level in SpiderComplexity
        ]
        
        return BaseResponse(
            status="success",
            data={"complexity_levels": levels}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get complexity levels: {str(e)}")


@router.post("/{spider_name}/compare", response_model=BaseResponse)
async def compare_spiders(
    spider_name: str,
    project_id: int = Query(..., description="Project ID"),
    compare_with: List[str] = Query(..., description="Spider names to compare with"),
    analysis_period_days: int = Query(30, ge=1, le=365, description="Analysis period in days")
):
    """Compare spider performance with other spiders"""
    try:
        if not compare_with:
            raise HTTPException(status_code=400, detail="No comparison spiders specified")
        
        # Get metrics for all spiders
        all_spider_names = [spider_name] + compare_with
        spider_metrics = {}
        
        for name in all_spider_names:
            metrics = await spider_manager.metrics_calculator.calculate_spider_metrics(
                name, project_id, analysis_period_days
            )
            spider_metrics[name] = metrics.dict()
        
        # Generate comparison analysis
        comparison_data = {
            "performance_comparison": spider_metrics,
            "recommendations": _generate_comparison_recommendations(spider_metrics),
            "best_practices": _generate_best_practices(spider_metrics)
        }
        
        return BaseResponse(
            status="success",
            data={
                "comparison": comparison_data,
                "analysis_period_days": analysis_period_days
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to compare spiders: {str(e)}")


# Helper functions

async def _execute_batch_operation_background(operation: SpiderBatchOperation):
    """Execute batch operation in background"""
    # This would implement the actual batch operation logic
    # For now, just simulate the operation
    import asyncio
    await asyncio.sleep(5)  # Simulate processing time
    
    # Log completion
    logger.info(f"Completed batch {operation.operation} for {len(operation.spider_names)} spiders")


def _get_category_description(category: SpiderCategory) -> str:
    """Get description for spider category"""
    descriptions = {
        SpiderCategory.E_COMMERCE: "Spiders for scraping e-commerce websites, product catalogs, and shopping sites",
        SpiderCategory.NEWS: "Spiders for scraping news articles, blogs, and content websites",
        SpiderCategory.SOCIAL_MEDIA: "Spiders for scraping social media platforms and user-generated content",
        SpiderCategory.REAL_ESTATE: "Spiders for scraping real estate listings and property information",
        SpiderCategory.JOB_LISTINGS: "Spiders for scraping job boards and career websites",
        SpiderCategory.PRODUCT_CATALOG: "Spiders for scraping product information and catalogs",
        SpiderCategory.API_SCRAPER: "Spiders for scraping REST APIs and structured data endpoints",
        SpiderCategory.MONITORING: "Spiders for monitoring websites and checking status/changes",
        SpiderCategory.OTHER: "General purpose spiders that don't fit other categories"
    }
    return descriptions.get(category, "No description available")


def _get_complexity_description(complexity: SpiderComplexity) -> str:
    """Get description for complexity level"""
    descriptions = {
        SpiderComplexity.SIMPLE: "Basic spiders with straightforward scraping logic, minimal configuration",
        SpiderComplexity.MODERATE: "Spiders with moderate complexity, some custom settings and processing",
        SpiderComplexity.COMPLEX: "Advanced spiders with complex logic, custom middlewares, and pipelines",
        SpiderComplexity.ENTERPRISE: "Enterprise-grade spiders with sophisticated processing and integrations"
    }
    return descriptions.get(complexity, "No description available")


def _generate_comparison_recommendations(spider_metrics: Dict[str, Any]) -> List[str]:
    """Generate recommendations based on spider comparison"""
    recommendations = []
    
    # Find best performing spider
    best_spider = None
    best_success_rate = 0
    
    for spider_name, metrics in spider_metrics.items():
        success_rate = metrics.get('success_rate', 0)
        if success_rate > best_success_rate:
            best_success_rate = success_rate
            best_spider = spider_name
    
    if best_spider:
        recommendations.append(f"Consider using {best_spider} as a performance benchmark (success rate: {best_success_rate:.2%})")
    
    # Check for performance issues
    for spider_name, metrics in spider_metrics.items():
        if metrics.get('health_score', 100) < 70:
            recommendations.append(f"Spider '{spider_name}' needs attention - health score below 70%")
        
        if metrics.get('error_rate', 0) > 0.2:
            recommendations.append(f"Spider '{spider_name}' has high error rate - consider optimization")
    
    return recommendations


def _generate_best_practices(spider_metrics: Dict[str, Any]) -> List[str]:
    """Generate best practices based on spider analysis"""
    practices = [
        "Monitor spider health scores regularly and investigate scores below 80%",
        "Keep error rates below 10% for optimal performance",
        "Implement proper retry logic and error handling",
        "Use appropriate download delays to be respectful to target websites",
        "Regular testing and validation of scraped data quality"
    ]
    
    return practices
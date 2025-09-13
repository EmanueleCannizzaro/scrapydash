# coding: utf-8
"""
Sophisticated job execution dashboard API endpoints
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, Query, BackgroundTasks
from fastapi.responses import StreamingResponse
import json
import csv
import io
from datetime import datetime, timedelta

from ..services.dashboard_manager import dashboard_manager
from ..schemas.analytics import BaseResponse
from ..schemas.dashboard import (
    DashboardData, DashboardFilter, TimeRange, LiveJobMetrics,
    JobExecutionStatus, NodePerformance, ChartData, ExportRequest
)

router = APIRouter(prefix="/api/v2/dashboard", tags=["Job Execution Dashboard"])


@router.get("/data", response_model=DashboardData)
async def get_dashboard_data(
    time_range: TimeRange = Query(TimeRange.LAST_24_HOURS, description="Time range for dashboard data"),
    project_ids: Optional[List[int]] = Query(None, description="Filter by project IDs"),
    spider_names: Optional[List[str]] = Query(None, description="Filter by spider names"),
    node_urls: Optional[List[str]] = Query(None, description="Filter by node URLs"),
    job_statuses: Optional[List[str]] = Query(None, description="Filter by job statuses"),
    start_time: Optional[datetime] = Query(None, description="Custom start time (for CUSTOM time range)"),
    end_time: Optional[datetime] = Query(None, description="Custom end time (for CUSTOM time range)")
):
    """Get comprehensive dashboard data with real-time metrics and visualizations"""
    try:
        # Create dashboard filter
        dashboard_filter = DashboardFilter(
            time_range=time_range,
            start_time=start_time,
            end_time=end_time,
            project_ids=project_ids,
            spider_names=spider_names,
            node_urls=node_urls,
            job_statuses=job_statuses
        )
        
        # Get dashboard data
        dashboard_data = await dashboard_manager.get_dashboard_data(dashboard_filter)
        return dashboard_data
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get dashboard data: {str(e)}")


@router.get("/metrics/live", response_model=BaseResponse)
async def get_live_metrics(
    time_range: TimeRange = Query(TimeRange.LAST_24_HOURS, description="Time range for metrics")
):
    """Get live job metrics for quick dashboard updates"""
    try:
        dashboard_filter = DashboardFilter(time_range=time_range)
        live_metrics = await dashboard_manager._get_live_metrics(dashboard_filter)
        
        return BaseResponse(
            status="success",
            data={"metrics": live_metrics.dict()}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get live metrics: {str(e)}")


@router.get("/executions/running", response_model=BaseResponse)
async def get_running_executions(
    limit: int = Query(50, ge=1, le=100, description="Maximum number of executions to return")
):
    """Get currently running job executions with real-time status"""
    try:
        dashboard_filter = DashboardFilter()
        running_executions = await dashboard_manager._get_running_executions(dashboard_filter)
        
        # Limit results
        limited_executions = running_executions[:limit]
        
        return BaseResponse(
            status="success",
            data={
                "executions": [exec.dict() for exec in limited_executions],
                "total_running": len(running_executions)
            }
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get running executions: {str(e)}")


@router.get("/executions/recent", response_model=BaseResponse)
async def get_recent_executions(
    hours: int = Query(1, ge=1, le=24, description="Hours back to look for recent executions"),
    limit: int = Query(20, ge=1, le=100, description="Maximum number of executions to return")
):
    """Get recently completed job executions"""
    try:
        dashboard_filter = DashboardFilter()
        recent_executions = await dashboard_manager._get_recent_executions(dashboard_filter)
        
        # Filter by time and limit
        cutoff_time = datetime.now() - timedelta(hours=hours)
        filtered_executions = [
            exec for exec in recent_executions 
            if exec.started_at and exec.started_at >= cutoff_time
        ][:limit]
        
        return BaseResponse(
            status="success",
            data={
                "executions": [exec.dict() for exec in filtered_executions],
                "hours_back": hours
            }
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get recent executions: {str(e)}")


@router.get("/nodes/performance", response_model=BaseResponse)
async def get_node_performance():
    """Get performance metrics for all cluster nodes"""
    try:
        node_performance = await dashboard_manager._get_node_performance()
        
        return BaseResponse(
            status="success",
            data={
                "nodes": [node.dict() for node in node_performance],
                "total_nodes": len(node_performance),
                "online_nodes": len([n for n in node_performance if n.is_online])
            }
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get node performance: {str(e)}")


@router.get("/charts/{chart_id}", response_model=BaseResponse)
async def get_chart_data(
    chart_id: str,
    time_range: TimeRange = Query(TimeRange.LAST_24_HOURS, description="Time range for chart data"),
    refresh: bool = Query(False, description="Force refresh chart data")
):
    """Get specific chart data for dashboard widgets"""
    try:
        dashboard_filter = DashboardFilter(time_range=time_range)
        
        # Generate all charts and find the requested one
        charts = await dashboard_manager._generate_charts(dashboard_filter)
        chart = next((c for c in charts if c.chart_id == chart_id), None)
        
        if not chart:
            raise HTTPException(status_code=404, detail=f"Chart '{chart_id}' not found")
        
        return BaseResponse(
            status="success",
            data={"chart": chart.dict()}
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get chart data: {str(e)}")


@router.get("/charts", response_model=BaseResponse)
async def get_all_charts(
    time_range: TimeRange = Query(TimeRange.LAST_24_HOURS, description="Time range for chart data")
):
    """Get all dashboard charts"""
    try:
        dashboard_filter = DashboardFilter(time_range=time_range)
        charts = await dashboard_manager._generate_charts(dashboard_filter)
        
        return BaseResponse(
            status="success",
            data={
                "charts": [chart.dict() for chart in charts],
                "total_charts": len(charts)
            }
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get charts: {str(e)}")


@router.get("/statistics/summary", response_model=BaseResponse)
async def get_statistics_summary(
    time_range: TimeRange = Query(TimeRange.LAST_24_HOURS, description="Time range for statistics")
):
    """Get dashboard statistics summary"""
    try:
        dashboard_filter = DashboardFilter(time_range=time_range)
        live_metrics = await dashboard_manager._get_live_metrics(dashboard_filter)
        node_performance = await dashboard_manager._get_node_performance()
        
        # Calculate summary statistics
        total_nodes = len(node_performance)
        online_nodes = len([n for n in node_performance if n.is_online])
        avg_success_rate = live_metrics.average_success_rate
        
        # Performance indicators
        performance_indicators = {
            "cluster_health": "healthy" if online_nodes / total_nodes >= 0.8 else "degraded" if online_nodes > 0 else "down",
            "success_rate_status": "excellent" if avg_success_rate >= 0.95 else "good" if avg_success_rate >= 0.8 else "poor",
            "load_status": "normal" if live_metrics.running_jobs < 50 else "high" if live_metrics.running_jobs < 100 else "critical"
        }
        
        summary = {
            "cluster_status": {
                "total_nodes": total_nodes,
                "online_nodes": online_nodes,
                "cluster_health": performance_indicators["cluster_health"]
            },
            "job_metrics": {
                "running_jobs": live_metrics.running_jobs,
                "pending_jobs": live_metrics.pending_jobs,
                "completed_last_hour": live_metrics.completed_last_hour,
                "failed_last_hour": live_metrics.failed_last_hour,
                "success_rate": avg_success_rate,
                "success_rate_status": performance_indicators["success_rate_status"]
            },
            "performance_metrics": {
                "total_pages_scraped": live_metrics.total_pages_scraped,
                "total_items_parsed": live_metrics.total_items_parsed,
                "average_runtime": live_metrics.average_runtime,
                "load_status": performance_indicators["load_status"]
            },
            "resource_usage": {
                "total_memory_usage": live_metrics.total_memory_usage,
                "total_cpu_usage": live_metrics.total_cpu_usage,
                "active_nodes": live_metrics.active_nodes
            }
        }
        
        return BaseResponse(
            status="success",
            data={"summary": summary}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get statistics summary: {str(e)}")


@router.post("/export", response_model=BaseResponse)
async def export_dashboard_data(
    export_request: ExportRequest,
    background_tasks: BackgroundTasks
):
    """Export dashboard data in various formats"""
    try:
        # Validate export format
        if export_request.export_format not in ["csv", "json", "excel"]:
            raise HTTPException(status_code=400, detail="Invalid export format. Supported: csv, json, excel")
        
        # Get dashboard data based on filters
        dashboard_data = await dashboard_manager.get_dashboard_data(export_request.filters)
        
        # Generate export file in background
        export_id = f"export_{int(datetime.now().timestamp())}"
        
        if export_request.export_format == "csv":
            return await _export_csv(dashboard_data, export_request, export_id)
        elif export_request.export_format == "json":
            return await _export_json(dashboard_data, export_request, export_id)
        elif export_request.export_format == "excel":
            return await _export_excel(dashboard_data, export_request, export_id)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to export dashboard data: {str(e)}")


async def _export_csv(dashboard_data: DashboardData, export_request: ExportRequest, export_id: str):
    """Export dashboard data as CSV"""
    output = io.StringIO()
    
    if export_request.include_executions:
        # Export execution data
        writer = csv.writer(output)
        
        # Write headers
        headers = [
            "execution_id", "job_id", "spider_name", "project_name", "status",
            "started_at", "progress_percentage", "pages_scraped", "items_parsed",
            "memory_usage_mb", "cpu_usage_percent", "node_url"
        ]
        writer.writerow(headers)
        
        # Write running executions
        for execution in dashboard_data.running_executions:
            writer.writerow([
                execution.execution_id, execution.job_id, execution.spider_name,
                execution.project_name, execution.status, execution.started_at,
                execution.progress_percentage, execution.pages_scraped,
                execution.items_parsed, execution.memory_usage_mb,
                execution.cpu_usage_percent, execution.node_url
            ])
        
        # Write recent executions
        for execution in dashboard_data.recent_executions:
            writer.writerow([
                execution.execution_id, execution.job_id, execution.spider_name,
                execution.project_name, execution.status, execution.started_at,
                execution.progress_percentage, execution.pages_scraped,
                execution.items_parsed, execution.memory_usage_mb,
                execution.cpu_usage_percent, execution.node_url
            ])
    
    # Create streaming response
    output.seek(0)
    filename = export_request.file_name or f"dashboard_export_{export_id}.csv"
    
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode()),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


async def _export_json(dashboard_data: DashboardData, export_request: ExportRequest, export_id: str):
    """Export dashboard data as JSON"""
    export_data = {}
    
    if export_request.include_metrics:
        export_data["live_metrics"] = dashboard_data.live_metrics.dict()
    
    if export_request.include_executions:
        export_data["running_executions"] = [exec.dict() for exec in dashboard_data.running_executions]
        export_data["recent_executions"] = [exec.dict() for exec in dashboard_data.recent_executions]
    
    if export_request.include_charts:
        export_data["charts"] = [chart.dict() for chart in dashboard_data.charts]
    
    export_data["node_performance"] = [node.dict() for node in dashboard_data.node_performance]
    export_data["generated_at"] = dashboard_data.generated_at.isoformat()
    
    # Create JSON response
    json_data = json.dumps(export_data, indent=2, default=str)
    filename = export_request.file_name or f"dashboard_export_{export_id}.json"
    
    return StreamingResponse(
        io.BytesIO(json_data.encode()),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


async def _export_excel(dashboard_data: DashboardData, export_request: ExportRequest, export_id: str):
    """Export dashboard data as Excel (placeholder - would need openpyxl)"""
    # For now, return CSV format
    return await _export_csv(dashboard_data, export_request, export_id)


@router.get("/alerts", response_model=BaseResponse)
async def get_dashboard_alerts():
    """Get active dashboard alerts"""
    try:
        active_alerts = await dashboard_manager._get_active_alerts()
        
        return BaseResponse(
            status="success",
            data={
                "alerts": [alert.dict() for alert in active_alerts],
                "total_alerts": len(active_alerts)
            }
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get dashboard alerts: {str(e)}")


@router.post("/alerts/{alert_id}/acknowledge", response_model=BaseResponse)
async def acknowledge_alert(alert_id: str):
    """Acknowledge a dashboard alert"""
    try:
        # Placeholder for alert acknowledgment logic
        return BaseResponse(
            status="success",
            message=f"Alert {alert_id} acknowledged",
            data={"alert_id": alert_id, "acknowledged_at": datetime.now()}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to acknowledge alert: {str(e)}")


@router.get("/logs/recent", response_model=BaseResponse)
async def get_recent_logs(
    limit: int = Query(50, ge=1, le=500, description="Maximum number of log entries"),
    level: Optional[str] = Query(None, description="Filter by log level"),
    spider_name: Optional[str] = Query(None, description="Filter by spider name")
):
    """Get recent execution logs for dashboard"""
    try:
        dashboard_filter = DashboardFilter()
        recent_logs = await dashboard_manager._get_recent_logs(dashboard_filter)
        
        # Apply filters
        filtered_logs = recent_logs
        if level:
            filtered_logs = [log for log in filtered_logs if log.level.lower() == level.lower()]
        if spider_name:
            filtered_logs = [log for log in filtered_logs if log.spider_name == spider_name]
        
        # Limit results
        limited_logs = filtered_logs[:limit]
        
        return BaseResponse(
            status="success",
            data={
                "logs": [log.dict() for log in limited_logs],
                "total_logs": len(filtered_logs)
            }
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get recent logs: {str(e)}")


@router.get("/health", response_model=BaseResponse)
async def dashboard_health_check():
    """Health check for dashboard service"""
    try:
        # Check if dashboard manager is working
        test_filter = DashboardFilter(time_range=TimeRange.LAST_HOUR)
        live_metrics = await dashboard_manager._get_live_metrics(test_filter)
        
        return BaseResponse(
            status="success",
            message="Dashboard service is healthy",
            data={
                "service_status": "healthy",
                "last_update": live_metrics.updated_at,
                "cache_size": len(dashboard_manager.cache)
            }
        )
        
    except Exception as e:
        return BaseResponse(
            status="error",
            message=f"Dashboard service health check failed: {str(e)}",
            data={"service_status": "unhealthy"}
        )
# coding: utf-8
"""
Performance Monitoring API Router (Phase 4 B2)

Provides REST API endpoints for enhanced performance monitoring capabilities:
- Real-time performance status
- Bottleneck detection and analysis
- Optimization recommendations
- Performance forecasting
- Historical performance analysis
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, Query, status
from datetime import datetime, timedelta
import asyncio

from ..services.performance_monitor import (
    performance_monitor,
    PerformanceLevel,
    BottleneckType,
    OptimizationRecommendation,
    PerformanceForecast
)

try:
    import logfire
    logger = logfire.get_logger(__name__)
    LOGFIRE_ENABLED = True
except Exception:
    import logging
    logger = logging.getLogger(__name__)
    LOGFIRE_ENABLED = False

router = APIRouter(prefix="/api/v2/performance", tags=["Performance Monitoring"])


@router.post("/monitoring/start")
async def start_performance_monitoring():
    """Start the performance monitoring service"""
    try:
        await performance_monitor.start_monitoring()

        if LOGFIRE_ENABLED:
            logfire.info("Performance monitoring started via API")
        else:
            logger.info("Performance monitoring started via API")

        return {
            "status": "success",
            "message": "Performance monitoring started",
            "sampling_interval": performance_monitor.sampling_interval
        }
    except Exception as e:
        if LOGFIRE_ENABLED:
            logfire.error("Failed to start performance monitoring", error=str(e))
        else:
            logger.error(f"Failed to start performance monitoring: {e}")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start performance monitoring: {str(e)}"
        )


@router.post("/monitoring/stop")
async def stop_performance_monitoring():
    """Stop the performance monitoring service"""
    try:
        await performance_monitor.stop_monitoring()

        if LOGFIRE_ENABLED:
            logfire.info("Performance monitoring stopped via API")
        else:
            logger.info("Performance monitoring stopped via API")

        return {
            "status": "success",
            "message": "Performance monitoring stopped"
        }
    except Exception as e:
        if LOGFIRE_ENABLED:
            logfire.error("Failed to stop performance monitoring", error=str(e))
        else:
            logger.error(f"Failed to stop performance monitoring: {e}")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to stop performance monitoring: {str(e)}"
        )


@router.get("/status")
async def get_performance_status():
    """Get current performance monitoring status"""
    try:
        status_data = await performance_monitor.get_current_performance_status()
        return status_data
    except Exception as e:
        if LOGFIRE_ENABLED:
            logfire.error("Failed to get performance status", error=str(e))
        else:
            logger.error(f"Failed to get performance status: {e}")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get performance status: {str(e)}"
        )


@router.get("/summary")
async def get_performance_summary():
    """Get comprehensive performance summary"""
    try:
        summary = await performance_monitor.get_performance_summary()
        return summary
    except Exception as e:
        if LOGFIRE_ENABLED:
            logfire.error("Failed to get performance summary", error=str(e))
        else:
            logger.error(f"Failed to get performance summary: {e}")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get performance summary: {str(e)}"
        )


@router.get("/metrics/current")
async def get_current_metrics():
    """Get current system resource metrics"""
    try:
        if not performance_monitor.current_metrics:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No current metrics available - monitoring may not be started"
            )

        metrics = performance_monitor.current_metrics
        return {
            "timestamp": metrics.timestamp.isoformat(),
            "cpu_percent": metrics.cpu_percent,
            "memory_percent": metrics.memory_percent,
            "memory_mb": metrics.memory_mb,
            "disk_io": {
                "read_mb": metrics.disk_io_read_mb,
                "write_mb": metrics.disk_io_write_mb,
                "total_mb": metrics.disk_io_read_mb + metrics.disk_io_write_mb
            },
            "network_io": {
                "sent_mb": metrics.network_io_sent_mb,
                "recv_mb": metrics.network_io_recv_mb,
                "total_mb": metrics.network_io_sent_mb + metrics.network_io_recv_mb
            },
            "connections": {
                "active": metrics.active_connections,
                "processes": metrics.process_count
            },
            "load_average": {
                "1min": metrics.load_average[0],
                "5min": metrics.load_average[1],
                "15min": metrics.load_average[2]
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        if LOGFIRE_ENABLED:
            logfire.error("Failed to get current metrics", error=str(e))
        else:
            logger.error(f"Failed to get current metrics: {e}")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get current metrics: {str(e)}"
        )


@router.get("/metrics/history")
async def get_metrics_history(
    hours: int = Query(1, ge=1, le=168, description="Hours of history to retrieve"),
    metric: Optional[str] = Query(None, description="Specific metric to retrieve")
):
    """Get historical performance metrics"""
    try:
        if not performance_monitor.metrics_history:
            return {
                "metrics": [],
                "message": "No historical data available"
            }

        # Filter by time range
        cutoff_time = datetime.utcnow() - timedelta(hours=hours)
        historical_metrics = [
            m for m in performance_monitor.metrics_history
            if m.timestamp > cutoff_time
        ]

        if metric:
            # Return specific metric data for charting
            metric_data = []
            for m in historical_metrics:
                value = None
                if metric == "cpu_percent":
                    value = m.cpu_percent
                elif metric == "memory_percent":
                    value = m.memory_percent
                elif metric == "memory_mb":
                    value = m.memory_mb
                elif metric == "disk_io_total":
                    value = m.disk_io_read_mb + m.disk_io_write_mb
                elif metric == "network_io_total":
                    value = m.network_io_sent_mb + m.network_io_recv_mb
                elif metric == "active_connections":
                    value = m.active_connections
                elif metric == "load_average":
                    value = m.load_average[0]

                if value is not None:
                    metric_data.append({
                        "timestamp": m.timestamp.isoformat(),
                        "value": value
                    })

            return {
                "metric": metric,
                "data": metric_data,
                "count": len(metric_data)
            }
        else:
            # Return full metrics
            return {
                "metrics": [
                    {
                        "timestamp": m.timestamp.isoformat(),
                        "cpu_percent": m.cpu_percent,
                        "memory_percent": m.memory_percent,
                        "memory_mb": m.memory_mb,
                        "disk_io_read_mb": m.disk_io_read_mb,
                        "disk_io_write_mb": m.disk_io_write_mb,
                        "network_io_sent_mb": m.network_io_sent_mb,
                        "network_io_recv_mb": m.network_io_recv_mb,
                        "active_connections": m.active_connections,
                        "process_count": m.process_count,
                        "load_average": m.load_average
                    }
                    for m in historical_metrics
                ],
                "count": len(historical_metrics),
                "time_range_hours": hours
            }

    except Exception as e:
        if LOGFIRE_ENABLED:
            logfire.error("Failed to get metrics history", error=str(e))
        else:
            logger.error(f"Failed to get metrics history: {e}")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get metrics history: {str(e)}"
        )


@router.get("/bottlenecks")
async def get_bottlenecks(
    hours: int = Query(24, ge=1, le=168, description="Hours to look back"),
    severity_threshold: float = Query(0.5, ge=0.0, le=1.0, description="Minimum severity")
):
    """Get detected performance bottlenecks"""
    try:
        cutoff_time = datetime.utcnow() - timedelta(hours=hours)

        filtered_bottlenecks = [
            b for b in performance_monitor.bottleneck_history
            if b.timestamp > cutoff_time and b.severity >= severity_threshold
        ]

        # Sort by severity (highest first)
        filtered_bottlenecks.sort(key=lambda x: x.severity, reverse=True)

        return {
            "bottlenecks": [
                {
                    "type": b.type.value,
                    "severity": b.severity,
                    "description": b.description,
                    "recommendations": b.recommendations,
                    "affected_metrics": b.affected_metrics,
                    "timestamp": b.timestamp.isoformat(),
                    "duration_seconds": b.duration_seconds
                }
                for b in filtered_bottlenecks
            ],
            "count": len(filtered_bottlenecks),
            "summary": {
                "total_bottlenecks": len(filtered_bottlenecks),
                "average_severity": sum(b.severity for b in filtered_bottlenecks) / len(filtered_bottlenecks) if filtered_bottlenecks else 0,
                "most_common_type": max(
                    set(b.type.value for b in filtered_bottlenecks),
                    key=lambda x: sum(1 for b in filtered_bottlenecks if b.type.value == x)
                ) if filtered_bottlenecks else None
            }
        }

    except Exception as e:
        if LOGFIRE_ENABLED:
            logfire.error("Failed to get bottlenecks", error=str(e))
        else:
            logger.error(f"Failed to get bottlenecks: {e}")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get bottlenecks: {str(e)}"
        )


@router.get("/recommendations")
async def get_optimization_recommendations():
    """Get automated optimization recommendations"""
    try:
        recommendations = await performance_monitor.generate_optimization_recommendations()

        return {
            "recommendations": [
                {
                    "category": r.category,
                    "priority": r.priority,
                    "title": r.title,
                    "description": r.description,
                    "estimated_impact": r.estimated_impact,
                    "implementation_effort": r.implementation_effort,
                    "technical_details": r.technical_details,
                    "confidence_score": r.confidence_score
                }
                for r in recommendations
            ],
            "count": len(recommendations),
            "generated_at": datetime.utcnow().isoformat()
        }

    except Exception as e:
        if LOGFIRE_ENABLED:
            logfire.error("Failed to get optimization recommendations", error=str(e))
        else:
            logger.error(f"Failed to get optimization recommendations: {e}")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get optimization recommendations: {str(e)}"
        )


@router.get("/forecast/{metric_name}")
async def get_performance_forecast(
    metric_name: str,
    hours_ahead: int = Query(24, ge=1, le=168, description="Hours to forecast ahead")
):
    """Get performance forecast for a specific metric"""
    try:
        forecast = await performance_monitor.get_performance_forecast(metric_name, hours_ahead)

        if not forecast:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Forecast not available for metric '{metric_name}' - insufficient data or invalid metric"
            )

        return {
            "metric_name": forecast.metric_name,
            "current_value": forecast.current_value,
            "forecast": {
                "predicted_values": forecast.predicted_values,
                "timestamps": [t.isoformat() for t in forecast.timestamps],
                "trend_direction": forecast.trend_direction,
                "confidence_interval": {
                    "lower": forecast.confidence_interval[0],
                    "upper": forecast.confidence_interval[1]
                },
                "seasonality_detected": forecast.seasonality_detected
            },
            "forecast_hours": hours_ahead,
            "generated_at": datetime.utcnow().isoformat()
        }

    except HTTPException:
        raise
    except Exception as e:
        if LOGFIRE_ENABLED:
            logfire.error(f"Failed to get forecast for {metric_name}", error=str(e))
        else:
            logger.error(f"Failed to get forecast for {metric_name}: {e}")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get forecast for {metric_name}: {str(e)}"
        )


@router.get("/baseline")
async def get_performance_baseline():
    """Get performance baseline metrics"""
    try:
        if not performance_monitor.baseline_metrics:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Performance baseline not yet established - need more monitoring data"
            )

        baseline = performance_monitor.baseline_metrics
        return {
            "baseline": {
                "timestamp": baseline.timestamp.isoformat(),
                "cpu_percent": baseline.cpu_percent,
                "memory_percent": baseline.memory_percent,
                "memory_mb": baseline.memory_mb,
                "disk_io_read_mb": baseline.disk_io_read_mb,
                "disk_io_write_mb": baseline.disk_io_write_mb,
                "network_io_sent_mb": baseline.network_io_sent_mb,
                "network_io_recv_mb": baseline.network_io_recv_mb,
                "active_connections": baseline.active_connections,
                "process_count": baseline.process_count,
                "load_average": baseline.load_average
            },
            "comparison_with_current": None
        }

        # Add comparison with current if available
        if performance_monitor.current_metrics:
            current = performance_monitor.current_metrics
            comparison = {
                "cpu_percent_change": current.cpu_percent - baseline.cpu_percent,
                "memory_percent_change": current.memory_percent - baseline.memory_percent,
                "connections_change": current.active_connections - baseline.active_connections,
                "load_average_change": current.load_average[0] - baseline.load_average[0]
            }
            return {
                **{"baseline": {
                    "timestamp": baseline.timestamp.isoformat(),
                    "cpu_percent": baseline.cpu_percent,
                    "memory_percent": baseline.memory_percent,
                    "memory_mb": baseline.memory_mb,
                    "disk_io_read_mb": baseline.disk_io_read_mb,
                    "disk_io_write_mb": baseline.disk_io_write_mb,
                    "network_io_sent_mb": baseline.network_io_sent_mb,
                    "network_io_recv_mb": baseline.network_io_recv_mb,
                    "active_connections": baseline.active_connections,
                    "process_count": baseline.process_count,
                    "load_average": baseline.load_average
                }},
                "comparison_with_current": comparison
            }

    except HTTPException:
        raise
    except Exception as e:
        if LOGFIRE_ENABLED:
            logfire.error("Failed to get performance baseline", error=str(e))
        else:
            logger.error(f"Failed to get performance baseline: {e}")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get performance baseline: {str(e)}"
        )


@router.get("/trends")
async def get_performance_trends():
    """Get current performance trends for all tracked metrics"""
    try:
        trends = {}

        for metric_name, values in performance_monitor.performance_trends.items():
            if len(values) >= 10:  # Need minimum data for trend analysis
                # Calculate simple trend statistics
                recent_values = values[-10:]  # Last 10 values
                older_values = values[-20:-10] if len(values) >= 20 else values[:-10]

                if older_values:
                    recent_avg = sum(recent_values) / len(recent_values)
                    older_avg = sum(older_values) / len(older_values)
                    change_percent = ((recent_avg - older_avg) / older_avg * 100) if older_avg > 0 else 0

                    trends[metric_name] = {
                        "current_value": values[-1],
                        "recent_average": recent_avg,
                        "change_percent": change_percent,
                        "trend_direction": "increasing" if change_percent > 5 else "decreasing" if change_percent < -5 else "stable",
                        "data_points": len(values)
                    }

        return {
            "trends": trends,
            "summary": {
                "total_metrics": len(trends),
                "increasing_trends": len([t for t in trends.values() if t["trend_direction"] == "increasing"]),
                "decreasing_trends": len([t for t in trends.values() if t["trend_direction"] == "decreasing"]),
                "stable_trends": len([t for t in trends.values() if t["trend_direction"] == "stable"])
            },
            "generated_at": datetime.utcnow().isoformat()
        }

    except Exception as e:
        if LOGFIRE_ENABLED:
            logfire.error("Failed to get performance trends", error=str(e))
        else:
            logger.error(f"Failed to get performance trends: {e}")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get performance trends: {str(e)}"
        )


@router.post("/analysis/trigger")
async def trigger_performance_analysis():
    """Trigger immediate performance analysis and bottleneck detection"""
    try:
        if not performance_monitor.current_metrics:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No current metrics available for analysis"
            )

        # Trigger immediate bottleneck detection
        bottlenecks = await performance_monitor._detect_bottlenecks(performance_monitor.current_metrics)

        # Generate recommendations
        recommendations = await performance_monitor.generate_optimization_recommendations()

        # Get current performance level
        performance_level = performance_monitor._calculate_performance_level(performance_monitor.current_metrics)

        return {
            "analysis_timestamp": datetime.utcnow().isoformat(),
            "performance_level": performance_level.value,
            "bottlenecks_detected": len(bottlenecks),
            "bottlenecks": [
                {
                    "type": b.type.value,
                    "severity": b.severity,
                    "description": b.description,
                    "recommendations": b.recommendations
                }
                for b in bottlenecks
            ],
            "optimization_recommendations": [
                {
                    "category": r.category,
                    "priority": r.priority,
                    "title": r.title,
                    "estimated_impact": r.estimated_impact,
                    "confidence_score": r.confidence_score
                }
                for r in recommendations
            ]
        }

    except HTTPException:
        raise
    except Exception as e:
        if LOGFIRE_ENABLED:
            logfire.error("Failed to trigger performance analysis", error=str(e))
        else:
            logger.error(f"Failed to trigger performance analysis: {e}")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to trigger performance analysis: {str(e)}"
        )


@router.get("/health")
async def performance_monitoring_health():
    """Health check for performance monitoring service"""
    try:
        is_active = performance_monitor.is_monitoring
        has_data = len(performance_monitor.metrics_history) > 0
        has_baseline = performance_monitor.baseline_metrics is not None

        health_status = "healthy" if is_active and has_data else "degraded" if is_active else "inactive"

        return {
            "status": health_status,
            "monitoring_active": is_active,
            "has_historical_data": has_data,
            "baseline_established": has_baseline,
            "data_points_collected": len(performance_monitor.metrics_history),
            "sampling_interval": performance_monitor.sampling_interval,
            "bottlenecks_detected": len(performance_monitor.bottleneck_history),
            "last_update": performance_monitor.current_metrics.timestamp.isoformat() if performance_monitor.current_metrics else None
        }

    except Exception as e:
        if LOGFIRE_ENABLED:
            logfire.error("Performance monitoring health check failed", error=str(e))
        else:
            logger.error(f"Performance monitoring health check failed: {e}")

        return {
            "status": "error",
            "error": str(e)
        }
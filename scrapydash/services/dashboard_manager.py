# coding: utf-8
"""
Sophisticated job execution dashboard service with real-time data aggregation
"""

import asyncio
import logging
import json
import time
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timedelta
from collections import defaultdict, deque
from dataclasses import dataclass, field
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, func, desc

from ..database import SessionLocal
from ..models_fastapi import JobExecution, JobInstance, Project, SpiderInstance
from ..services.cluster_monitor import cluster_monitor
from ..schemas.dashboard import (
    DashboardData, LiveJobMetrics, JobExecutionStatus, NodePerformance,
    ChartData, ChartType, ExecutionLog, DashboardAlert, DashboardFilter,
    TimeRange, TimeSeriesDataPoint, DashboardMetric
)

logger = logging.getLogger(__name__)


@dataclass
class RealTimeMetricsBuffer:
    """Buffer for real-time metrics calculation"""
    job_counts: deque = field(default_factory=lambda: deque(maxlen=1440))  # 24 hours in minutes
    success_rates: deque = field(default_factory=lambda: deque(maxlen=1440))
    resource_usage: deque = field(default_factory=lambda: deque(maxlen=1440))
    last_update: datetime = field(default_factory=datetime.now)


class DashboardDataAggregator:
    """Service for aggregating dashboard data from various sources"""
    
    def __init__(self):
        self.metrics_buffer = RealTimeMetricsBuffer()
        self.active_executions = {}
        self.websocket_manager = None
        self.cache = {}
        self.cache_ttl = 30  # 30 seconds cache TTL
        
    def set_websocket_manager(self, manager):
        """Set WebSocket manager for real-time updates"""
        self.websocket_manager = manager
    
    async def get_dashboard_data(self, dashboard_filter: DashboardFilter) -> DashboardData:
        """Get comprehensive dashboard data"""
        try:
            # Check cache first
            cache_key = self._get_cache_key(dashboard_filter)
            cached_data = self._get_from_cache(cache_key)
            if cached_data:
                return cached_data
            
            # Gather data from various sources
            live_metrics = await self._get_live_metrics(dashboard_filter)
            node_performance = await self._get_node_performance()
            running_executions = await self._get_running_executions(dashboard_filter)
            recent_executions = await self._get_recent_executions(dashboard_filter)
            charts = await self._generate_charts(dashboard_filter)
            active_alerts = await self._get_active_alerts()
            recent_logs = await self._get_recent_logs(dashboard_filter)
            
            # Create dashboard data
            dashboard_data = DashboardData(
                dashboard_id="main",
                live_metrics=live_metrics,
                node_performance=node_performance,
                running_executions=running_executions,
                recent_executions=recent_executions,
                charts=charts,
                active_alerts=active_alerts,
                recent_logs=recent_logs,
                generated_at=datetime.now()
            )
            
            # Cache the result
            self._set_cache(cache_key, dashboard_data)
            
            return dashboard_data
            
        except Exception as e:
            logger.error(f"Error getting dashboard data: {e}")
            # Return minimal data structure on error
            return self._get_empty_dashboard_data()
    
    async def _get_live_metrics(self, dashboard_filter: DashboardFilter) -> LiveJobMetrics:
        """Get live job metrics"""
        try:
            db = SessionLocal()
            try:
                # Time range for queries
                end_time = datetime.now()
                start_time = self._get_start_time(dashboard_filter.time_range, end_time)
                
                # Current job counts
                running_count = db.query(JobExecution).filter(
                    JobExecution.status == 'running'
                ).count()
                
                pending_count = db.query(JobExecution).filter(
                    JobExecution.status == 'pending'
                ).count()
                
                # Recent completion counts
                recent_completed = db.query(JobExecution).filter(
                    and_(
                        JobExecution.status == 'finished',
                        JobExecution.finished_at >= end_time - timedelta(hours=1)
                    )
                ).count()
                
                recent_failed = db.query(JobExecution).filter(
                    and_(
                        JobExecution.status.in_(['failed', 'cancelled']),
                        JobExecution.updated_at >= end_time - timedelta(hours=1)
                    )
                ).count()
                
                # Aggregate metrics for the time period
                executions = db.query(JobExecution).filter(
                    and_(
                        JobExecution.created_at >= start_time,
                        JobExecution.created_at <= end_time
                    )
                ).all()
                
                total_pages = sum(e.pages_scraped or 0 for e in executions)
                total_items = sum(e.items_parsed or 0 for e in executions)
                
                # Success rate calculation
                completed_jobs = [e for e in executions if e.status in ['finished', 'failed', 'cancelled']]
                successful_jobs = [e for e in completed_jobs if e.status == 'finished']
                success_rate = len(successful_jobs) / len(completed_jobs) if completed_jobs else 0.0
                
                # Average runtime
                finished_jobs = [e for e in executions if e.status == 'finished' and e.started_at and e.finished_at]
                avg_runtime = 0.0
                if finished_jobs:
                    total_runtime = sum((e.finished_at - e.started_at).total_seconds() for e in finished_jobs)
                    avg_runtime = (total_runtime / len(finished_jobs)) / 60  # Convert to minutes
                
                # Hourly job counts (last 24 hours)
                hourly_counts = await self._get_hourly_job_counts(db, end_time)
                hourly_success_rates = await self._get_hourly_success_rates(db, end_time)
                
                # Resource metrics from cluster monitor
                cluster_health = await cluster_monitor.get_cluster_health()
                node_healths = await cluster_monitor.get_all_node_healths()
                
                total_memory = sum(n.memory_usage or 0 for n in node_healths.values() if n.is_online)
                total_cpu = sum(n.cpu_usage or 0 for n in node_healths.values() if n.is_online)
                active_nodes = sum(1 for n in node_healths.values() if n.is_online)
                
                return LiveJobMetrics(
                    running_jobs=running_count,
                    pending_jobs=pending_count,
                    completed_last_hour=recent_completed,
                    failed_last_hour=recent_failed,
                    total_pages_scraped=total_pages,
                    total_items_parsed=total_items,
                    average_success_rate=success_rate,
                    average_runtime=avg_runtime,
                    total_memory_usage=total_memory,
                    total_cpu_usage=total_cpu,
                    active_nodes=active_nodes,
                    hourly_job_counts=hourly_counts,
                    hourly_success_rates=hourly_success_rates,
                    updated_at=datetime.now()
                )
                
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Error getting live metrics: {e}")
            return LiveJobMetrics(updated_at=datetime.now())
    
    async def _get_hourly_job_counts(self, db: Session, end_time: datetime) -> List[int]:
        """Get job counts for each hour in the last 24 hours"""
        try:
            counts = []
            for i in range(24):
                hour_start = end_time - timedelta(hours=i+1)
                hour_end = end_time - timedelta(hours=i)
                
                count = db.query(JobExecution).filter(
                    and_(
                        JobExecution.created_at >= hour_start,
                        JobExecution.created_at < hour_end
                    )
                ).count()
                
                counts.append(count)
            
            return list(reversed(counts))  # Chronological order
            
        except Exception as e:
            logger.error(f"Error getting hourly job counts: {e}")
            return [0] * 24
    
    async def _get_hourly_success_rates(self, db: Session, end_time: datetime) -> List[float]:
        """Get success rates for each hour in the last 24 hours"""
        try:
            rates = []
            for i in range(24):
                hour_start = end_time - timedelta(hours=i+1)
                hour_end = end_time - timedelta(hours=i)
                
                total = db.query(JobExecution).filter(
                    and_(
                        JobExecution.created_at >= hour_start,
                        JobExecution.created_at < hour_end,
                        JobExecution.status.in_(['finished', 'failed', 'cancelled'])
                    )
                ).count()
                
                successful = db.query(JobExecution).filter(
                    and_(
                        JobExecution.created_at >= hour_start,
                        JobExecution.created_at < hour_end,
                        JobExecution.status == 'finished'
                    )
                ).count()
                
                rate = successful / total if total > 0 else 0.0
                rates.append(rate)
            
            return list(reversed(rates))  # Chronological order
            
        except Exception as e:
            logger.error(f"Error getting hourly success rates: {e}")
            return [0.0] * 24
    
    async def _get_node_performance(self) -> List[NodePerformance]:
        """Get performance metrics for all nodes"""
        try:
            node_healths = await cluster_monitor.get_all_node_healths()
            performance_list = []
            
            for url, health in node_healths.items():
                # Calculate additional metrics from job execution data
                daily_stats = await self._get_node_daily_stats(url)
                
                performance = NodePerformance(
                    node_url=url,
                    node_name=url.split('/')[-1],  # Extract node name from URL
                    is_online=health.is_online,
                    response_time_ms=health.response_time_ms,
                    running_jobs=health.running_jobs,
                    pending_jobs=health.pending_jobs,
                    completed_today=daily_stats.get('completed', 0),
                    failed_today=daily_stats.get('failed', 0),
                    cpu_usage=getattr(health, 'cpu_usage', 0.0),
                    memory_usage=getattr(health, 'memory_usage', 0.0),
                    disk_usage=getattr(health, 'disk_usage', 0.0),
                    average_job_duration=daily_stats.get('avg_duration', 0.0),
                    success_rate_24h=daily_stats.get('success_rate', 0.0),
                    pages_per_minute=daily_stats.get('pages_per_minute', 0.0),
                    health_score=self._calculate_node_health_score(health, daily_stats),
                    last_heartbeat=health.last_checked,
                    uptime_hours=0.0  # Would need to track uptime separately
                )
                
                performance_list.append(performance)
            
            return performance_list
            
        except Exception as e:
            logger.error(f"Error getting node performance: {e}")
            return []
    
    async def _get_node_daily_stats(self, node_url: str) -> Dict[str, Any]:
        """Get daily statistics for a specific node"""
        try:
            db = SessionLocal()
            try:
                today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                
                executions = db.query(JobExecution).filter(
                    and_(
                        JobExecution.node_url == node_url,
                        JobExecution.created_at >= today_start
                    )
                ).all()
                
                completed = len([e for e in executions if e.status == 'finished'])
                failed = len([e for e in executions if e.status in ['failed', 'cancelled']])
                total = completed + failed
                
                success_rate = completed / total if total > 0 else 0.0
                
                # Average duration for completed jobs
                finished_jobs = [e for e in executions if e.status == 'finished' and e.started_at and e.finished_at]
                avg_duration = 0.0
                if finished_jobs:
                    total_duration = sum((e.finished_at - e.started_at).total_seconds() for e in finished_jobs)
                    avg_duration = (total_duration / len(finished_jobs)) / 60  # Minutes
                
                # Pages per minute calculation
                pages_per_minute = 0.0
                if finished_jobs:
                    total_pages = sum(e.pages_scraped or 0 for e in finished_jobs)
                    total_minutes = sum((e.finished_at - e.started_at).total_seconds() / 60 for e in finished_jobs)
                    pages_per_minute = total_pages / total_minutes if total_minutes > 0 else 0.0
                
                return {
                    'completed': completed,
                    'failed': failed,
                    'success_rate': success_rate,
                    'avg_duration': avg_duration,
                    'pages_per_minute': pages_per_minute
                }
                
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Error getting node daily stats for {node_url}: {e}")
            return {}
    
    def _calculate_node_health_score(self, health, daily_stats: Dict[str, Any]) -> float:
        """Calculate overall health score for a node"""
        score = 100.0
        
        # Online status (40% weight)
        if not health.is_online:
            score = 0.0
            return score
        
        # Response time (20% weight)
        if health.response_time_ms > 5000:  # > 5 seconds is poor
            score -= 20.0
        elif health.response_time_ms > 2000:  # > 2 seconds is fair
            score -= 10.0
        
        # Success rate (30% weight)
        success_rate = daily_stats.get('success_rate', 1.0)
        score -= (1.0 - success_rate) * 30.0
        
        # Resource usage (10% weight)
        cpu_usage = getattr(health, 'cpu_usage', 0.0) / 100.0
        memory_usage = getattr(health, 'memory_usage', 0.0) / 100.0
        
        if cpu_usage > 0.9 or memory_usage > 0.9:  # > 90% usage
            score -= 10.0
        elif cpu_usage > 0.7 or memory_usage > 0.7:  # > 70% usage
            score -= 5.0
        
        return max(0.0, min(100.0, score))
    
    async def _get_running_executions(self, dashboard_filter: DashboardFilter) -> List[JobExecutionStatus]:
        """Get currently running job executions"""
        try:
            db = SessionLocal()
            try:
                executions = db.query(JobExecution).join(JobInstance).filter(
                    JobExecution.status == 'running'
                ).order_by(desc(JobExecution.started_at)).limit(50).all()
                
                running_list = []
                for execution in executions:
                    # Calculate progress and estimates
                    progress = await self._calculate_execution_progress(execution)
                    
                    status = JobExecutionStatus(
                        execution_id=execution.id,
                        job_id=execution.job_id,
                        spider_name=execution.job_instance.spider_name,
                        project_name=execution.job_instance.project.name,
                        status=execution.status,
                        progress_percentage=progress.get('percentage'),
                        started_at=execution.started_at,
                        estimated_completion=progress.get('estimated_completion'),
                        elapsed_time=progress.get('elapsed_time'),
                        remaining_time=progress.get('remaining_time'),
                        pages_scraped=execution.pages_scraped or 0,
                        items_parsed=execution.items_parsed or 0,
                        errors_count=len(execution.log_entries),
                        pages_per_minute=progress.get('pages_per_minute'),
                        items_per_minute=progress.get('items_per_minute'),
                        memory_usage_mb=execution.memory_usage_mb,
                        cpu_usage_percent=execution.cpu_usage_percent,
                        node_url=execution.node_url,
                        scrapyd_job_id=execution.scrapyd_job_id
                    )
                    
                    running_list.append(status)
                
                return running_list
                
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Error getting running executions: {e}")
            return []
    
    async def _get_recent_executions(self, dashboard_filter: DashboardFilter) -> List[JobExecutionStatus]:
        """Get recently completed job executions"""
        try:
            db = SessionLocal()
            try:
                # Get executions from the last hour
                recent_time = datetime.now() - timedelta(hours=1)
                
                executions = db.query(JobExecution).join(JobInstance).filter(
                    and_(
                        JobExecution.status.in_(['finished', 'failed', 'cancelled']),
                        JobExecution.updated_at >= recent_time
                    )
                ).order_by(desc(JobExecution.updated_at)).limit(20).all()
                
                recent_list = []
                for execution in executions:
                    # Calculate final metrics
                    elapsed_time = None
                    if execution.started_at and execution.finished_at:
                        elapsed_time = (execution.finished_at - execution.started_at).total_seconds()
                    
                    status = JobExecutionStatus(
                        execution_id=execution.id,
                        job_id=execution.job_id,
                        spider_name=execution.job_instance.spider_name,
                        project_name=execution.job_instance.project.name,
                        status=execution.status,
                        progress_percentage=100.0 if execution.status == 'finished' else 0.0,
                        started_at=execution.started_at,
                        elapsed_time=elapsed_time,
                        pages_scraped=execution.pages_scraped or 0,
                        items_parsed=execution.items_parsed or 0,
                        errors_count=len(execution.log_entries),
                        memory_usage_mb=execution.memory_usage_mb,
                        cpu_usage_percent=execution.cpu_usage_percent,
                        node_url=execution.node_url,
                        scrapyd_job_id=execution.scrapyd_job_id
                    )
                    
                    recent_list.append(status)
                
                return recent_list
                
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Error getting recent executions: {e}")
            return []
    
    async def _calculate_execution_progress(self, execution: JobExecution) -> Dict[str, Any]:
        """Calculate execution progress and time estimates"""
        progress = {
            'percentage': None,
            'estimated_completion': None,
            'elapsed_time': None,
            'remaining_time': None,
            'pages_per_minute': None,
            'items_per_minute': None
        }
        
        if not execution.started_at:
            return progress
        
        # Calculate elapsed time
        elapsed_seconds = (datetime.now() - execution.started_at).total_seconds()
        progress['elapsed_time'] = elapsed_seconds
        
        # Calculate rates if we have data
        if elapsed_seconds > 0:
            if execution.pages_scraped:
                progress['pages_per_minute'] = (execution.pages_scraped / elapsed_seconds) * 60
            if execution.items_parsed:
                progress['items_per_minute'] = (execution.items_parsed / elapsed_seconds) * 60
        
        # Estimate completion time based on historical data for this spider
        try:
            db = SessionLocal()
            try:
                # Get historical data for this spider
                historical = db.query(JobExecution).join(JobInstance).filter(
                    and_(
                        JobInstance.spider_name == execution.job_instance.spider_name,
                        JobExecution.status == 'finished',
                        JobExecution.started_at.isnot(None),
                        JobExecution.finished_at.isnot(None)
                    )
                ).order_by(desc(JobExecution.finished_at)).limit(10).all()
                
                if historical:
                    # Calculate average runtime
                    runtimes = [(e.finished_at - e.started_at).total_seconds() for e in historical]
                    avg_runtime = sum(runtimes) / len(runtimes)
                    
                    # Estimate progress based on elapsed time vs average
                    if avg_runtime > 0:
                        percentage = min(95.0, (elapsed_seconds / avg_runtime) * 100)
                        progress['percentage'] = percentage
                        
                        # Estimate remaining time
                        if percentage < 95:
                            remaining = avg_runtime - elapsed_seconds
                            if remaining > 0:
                                progress['remaining_time'] = remaining
                                progress['estimated_completion'] = datetime.now() + timedelta(seconds=remaining)
                
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Error calculating execution progress: {e}")
        
        return progress
    
    async def _generate_charts(self, dashboard_filter: DashboardFilter) -> List[ChartData]:
        """Generate chart data for the dashboard"""
        charts = []
        
        try:
            # Job execution trends chart
            job_trends_chart = await self._create_job_trends_chart(dashboard_filter)
            if job_trends_chart:
                charts.append(job_trends_chart)
            
            # Success rate over time chart
            success_rate_chart = await self._create_success_rate_chart(dashboard_filter)
            if success_rate_chart:
                charts.append(success_rate_chart)
            
            # Spider performance comparison chart
            spider_performance_chart = await self._create_spider_performance_chart(dashboard_filter)
            if spider_performance_chart:
                charts.append(spider_performance_chart)
            
            # Node resource utilization chart
            node_utilization_chart = await self._create_node_utilization_chart()
            if node_utilization_chart:
                charts.append(node_utilization_chart)
            
        except Exception as e:
            logger.error(f"Error generating charts: {e}")
        
        return charts
    
    async def _create_job_trends_chart(self, dashboard_filter: DashboardFilter) -> Optional[ChartData]:
        """Create job execution trends chart"""
        try:
            db = SessionLocal()
            try:
                end_time = datetime.now()
                start_time = self._get_start_time(dashboard_filter.time_range, end_time)
                
                # Get hourly job counts
                hourly_data = []
                labels = []
                
                hours_back = int((end_time - start_time).total_seconds() / 3600)
                for i in range(hours_back):
                    hour_start = end_time - timedelta(hours=i+1)
                    hour_end = end_time - timedelta(hours=i)
                    
                    count = db.query(JobExecution).filter(
                        and_(
                            JobExecution.created_at >= hour_start,
                            JobExecution.created_at < hour_end
                        )
                    ).count()
                    
                    hourly_data.append(count)
                    labels.append(hour_start.strftime('%H:%M'))
                
                # Reverse for chronological order
                hourly_data.reverse()
                labels.reverse()
                
                return ChartData(
                    chart_id="job_trends",
                    title="Job Execution Trends",
                    chart_type=ChartType.LINE,
                    datasets=[{
                        'label': 'Jobs Started',
                        'data': hourly_data,
                        'borderColor': '#3498db',
                        'backgroundColor': 'rgba(52, 152, 219, 0.1)',
                        'fill': True,
                        'tension': 0.4
                    }],
                    labels=labels,
                    options={
                        'responsive': True,
                        'plugins': {
                            'legend': {
                                'display': True,
                                'position': 'top'
                            }
                        },
                        'scales': {
                            'y': {
                                'beginAtZero': True
                            }
                        }
                    },
                    last_updated=datetime.now(),
                    update_interval=300  # 5 minutes
                )
                
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Error creating job trends chart: {e}")
            return None
    
    async def _create_success_rate_chart(self, dashboard_filter: DashboardFilter) -> Optional[ChartData]:
        """Create success rate over time chart"""
        try:
            # Use the cached hourly success rates
            live_metrics = await self._get_live_metrics(dashboard_filter)
            success_rates = [rate * 100 for rate in live_metrics.hourly_success_rates]  # Convert to percentage
            
            # Generate labels for last 24 hours
            labels = []
            now = datetime.now()
            for i in range(24):
                hour = now - timedelta(hours=23-i)
                labels.append(hour.strftime('%H:%M'))
            
            return ChartData(
                chart_id="success_rate",
                title="Success Rate Over Time",
                chart_type=ChartType.LINE,
                datasets=[{
                    'label': 'Success Rate (%)',
                    'data': success_rates,
                    'borderColor': '#27ae60',
                    'backgroundColor': 'rgba(39, 174, 96, 0.1)',
                    'fill': True,
                    'tension': 0.4
                }],
                labels=labels,
                options={
                    'responsive': True,
                    'plugins': {
                        'legend': {
                            'display': True
                        }
                    },
                    'scales': {
                        'y': {
                            'beginAtZero': True,
                            'max': 100,
                            'ticks': {
                                'callback': 'function(value) { return value + "%"; }'
                            }
                        }
                    }
                },
                last_updated=datetime.now(),
                update_interval=300
            )
            
        except Exception as e:
            logger.error(f"Error creating success rate chart: {e}")
            return None
    
    async def _create_spider_performance_chart(self, dashboard_filter: DashboardFilter) -> Optional[ChartData]:
        """Create spider performance comparison chart"""
        try:
            db = SessionLocal()
            try:
                # Get top 10 most active spiders
                spider_stats = db.query(
                    JobInstance.spider_name,
                    func.count(JobExecution.id).label('total_jobs'),
                    func.sum(func.case((JobExecution.status == 'finished', 1), else_=0)).label('successful_jobs')
                ).join(JobExecution).group_by(JobInstance.spider_name).order_by(
                    desc('total_jobs')
                ).limit(10).all()
                
                spider_names = []
                success_rates = []
                
                for spider_name, total_jobs, successful_jobs in spider_stats:
                    spider_names.append(spider_name)
                    success_rate = (successful_jobs / total_jobs * 100) if total_jobs > 0 else 0
                    success_rates.append(success_rate)
                
                return ChartData(
                    chart_id="spider_performance",
                    title="Spider Success Rates",
                    chart_type=ChartType.BAR,
                    datasets=[{
                        'label': 'Success Rate (%)',
                        'data': success_rates,
                        'backgroundColor': '#3498db',
                        'borderColor': '#2980b9',
                        'borderWidth': 1
                    }],
                    labels=spider_names,
                    options={
                        'responsive': True,
                        'plugins': {
                            'legend': {
                                'display': False
                            }
                        },
                        'scales': {
                            'y': {
                                'beginAtZero': True,
                                'max': 100
                            }
                        }
                    },
                    last_updated=datetime.now(),
                    update_interval=600  # 10 minutes
                )
                
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Error creating spider performance chart: {e}")
            return None
    
    async def _create_node_utilization_chart(self) -> Optional[ChartData]:
        """Create node resource utilization chart"""
        try:
            node_healths = await cluster_monitor.get_all_node_healths()
            
            node_names = []
            cpu_usage = []
            memory_usage = []
            
            for url, health in node_healths.items():
                if health.is_online:
                    node_names.append(url.split('/')[-1])
                    cpu_usage.append(getattr(health, 'cpu_usage', 0.0))
                    memory_usage.append(getattr(health, 'memory_usage', 0.0))
            
            return ChartData(
                chart_id="node_utilization",
                title="Node Resource Utilization",
                chart_type=ChartType.BAR,
                datasets=[
                    {
                        'label': 'CPU Usage (%)',
                        'data': cpu_usage,
                        'backgroundColor': '#e74c3c',
                        'borderColor': '#c0392b',
                        'borderWidth': 1
                    },
                    {
                        'label': 'Memory Usage (%)',
                        'data': memory_usage,
                        'backgroundColor': '#f39c12',
                        'borderColor': '#d68910',
                        'borderWidth': 1
                    }
                ],
                labels=node_names,
                options={
                    'responsive': True,
                    'plugins': {
                        'legend': {
                            'display': True
                        }
                    },
                    'scales': {
                        'y': {
                            'beginAtZero': True,
                            'max': 100
                        }
                    }
                },
                last_updated=datetime.now(),
                update_interval=60  # 1 minute
            )
            
        except Exception as e:
            logger.error(f"Error creating node utilization chart: {e}")
            return None
    
    async def _get_active_alerts(self) -> List[DashboardAlert]:
        """Get active dashboard alerts"""
        # Placeholder for alert system - would integrate with alerting service
        return []
    
    async def _get_recent_logs(self, dashboard_filter: DashboardFilter) -> List[ExecutionLog]:
        """Get recent execution logs"""
        try:
            db = SessionLocal()
            try:
                # Get recent log entries
                recent_time = datetime.now() - timedelta(hours=1)
                
                # This would need a proper log table - using a simplified approach
                executions = db.query(JobExecution).join(JobInstance).filter(
                    JobExecution.updated_at >= recent_time
                ).order_by(desc(JobExecution.updated_at)).limit(50).all()
                
                logs = []
                for execution in executions:
                    # Create log entry from execution data
                    log = ExecutionLog(
                        log_id=f"exec_{execution.id}",
                        execution_id=execution.id,
                        timestamp=execution.updated_at or execution.created_at,
                        level="INFO",
                        message=f"Job {execution.status}: {execution.job_id}",
                        spider_name=execution.job_instance.spider_name,
                        node_url=execution.node_url,
                        pages_scraped=execution.pages_scraped,
                        items_scraped=execution.items_parsed
                    )
                    logs.append(log)
                
                return logs[:20]  # Return latest 20 logs
                
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Error getting recent logs: {e}")
            return []
    
    def _get_start_time(self, time_range: TimeRange, end_time: datetime) -> datetime:
        """Calculate start time based on time range"""
        if time_range == TimeRange.LAST_HOUR:
            return end_time - timedelta(hours=1)
        elif time_range == TimeRange.LAST_6_HOURS:
            return end_time - timedelta(hours=6)
        elif time_range == TimeRange.LAST_24_HOURS:
            return end_time - timedelta(hours=24)
        elif time_range == TimeRange.LAST_7_DAYS:
            return end_time - timedelta(days=7)
        elif time_range == TimeRange.LAST_30_DAYS:
            return end_time - timedelta(days=30)
        else:
            return end_time - timedelta(hours=24)  # Default to 24 hours
    
    def _get_cache_key(self, dashboard_filter: DashboardFilter) -> str:
        """Generate cache key for dashboard filter"""
        return f"dashboard_{dashboard_filter.time_range}_{hash(str(dashboard_filter.dict()))}"
    
    def _get_from_cache(self, cache_key: str) -> Optional[DashboardData]:
        """Get data from cache if not expired"""
        if cache_key in self.cache:
            cached_data, timestamp = self.cache[cache_key]
            if (datetime.now() - timestamp).total_seconds() < self.cache_ttl:
                return cached_data
        return None
    
    def _set_cache(self, cache_key: str, data: DashboardData):
        """Set data in cache"""
        self.cache[cache_key] = (data, datetime.now())
        
        # Clean old cache entries
        if len(self.cache) > 100:  # Keep cache size reasonable
            oldest_key = min(self.cache.keys(), key=lambda k: self.cache[k][1])
            del self.cache[oldest_key]
    
    def _get_empty_dashboard_data(self) -> DashboardData:
        """Return empty dashboard data structure"""
        return DashboardData(
            dashboard_id="main",
            live_metrics=LiveJobMetrics(updated_at=datetime.now()),
            node_performance=[],
            running_executions=[],
            recent_executions=[],
            charts=[],
            active_alerts=[],
            recent_logs=[],
            generated_at=datetime.now()
        )
    
    async def broadcast_execution_update(self, execution: JobExecution):
        """Broadcast execution update via WebSocket"""
        if not self.websocket_manager:
            return
            
        try:
            # Create execution status update
            progress = await self._calculate_execution_progress(execution)
            
            update_data = {
                'type': 'execution_update',
                'data': {
                    'execution_id': execution.id,
                    'job_id': execution.job_id,
                    'spider_name': execution.job_instance.spider_name if execution.job_instance else 'unknown',
                    'status': execution.status,
                    'progress_percentage': progress.get('percentage'),
                    'pages_scraped': execution.pages_scraped or 0,
                    'items_parsed': execution.items_parsed or 0,
                    'elapsed_time': progress.get('elapsed_time'),
                    'updated_at': datetime.now().isoformat()
                }
            }
            
            # Broadcast to dashboard channel
            await self.websocket_manager.broadcast_to_channel(update_data, "dashboard")
            
        except Exception as e:
            logger.error(f"Error broadcasting execution update: {e}")


# Global dashboard manager instance
dashboard_manager = DashboardDataAggregator()
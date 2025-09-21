# coding: utf-8
"""
Comprehensive report generation service with template processing and data aggregation
"""

import json
import csv
from typing import List, Dict, Any, Optional, Union
from datetime import datetime, timedelta
from pathlib import Path
import tempfile
import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session
from fastapi import HTTPException

from ..database import get_db
from ..models_fastapi import JobExecution
# Note: Using mock data for now since Job model is dynamically created
# from ..models import Job, Task, TaskResult
from ..schemas.reporting import (
    ReportTemplate, ReportFilter,
    ReportType, ReportFormat, ReportStatus, ReportMetadata,
    PerformanceSummary, ErrorAnalysis, AnalyticsMetric,
    ReportVisualization, ReportSection
)


@dataclass
class DataPoint:
    """Data point for chart generation"""
    x: Union[str, float, datetime]
    y: Union[int, float]
    label: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class MockJobData:
    """Mock job data for demonstration"""
    def __init__(self, **kwargs):
        self.start_time = kwargs.get('start_time', datetime.now() - timedelta(hours=1))
        self.end_time = kwargs.get('end_time', datetime.now())
        self.status = kwargs.get('status', 'finished')
        self.spider = kwargs.get('spider', 'demo_spider')
        self.project = kwargs.get('project', 'demo_project')
        self.scraped_count = kwargs.get('scraped_count', 100)
        self.items_count = kwargs.get('items_count', 50)
        self.node_id = kwargs.get('node_id', 'node_1')


class ReportDataAggregator:
    """Advanced data aggregation for report generation"""
    
    def __init__(self, db_session: Session):
        self.db = db_session
        self.cache = {}
        self.cache_ttl = timedelta(minutes=5)
    
    def _generate_mock_data(self, filters: ReportFilter) -> List[MockJobData]:
        """Generate mock job data for demonstration"""
        mock_data = []
        
        # Generate data for the date range
        start_date = filters.start_date or (datetime.now().date() - timedelta(days=30))
        end_date = filters.end_date or datetime.now().date()
        
        spiders = ['product_spider', 'price_spider', 'review_spider', 'category_spider', 'news_spider']
        projects = ['ecommerce', 'news', 'research']
        statuses = ['finished', 'failed', 'running']
        nodes = ['node_1', 'node_2', 'node_3']
        
        # Generate jobs for each day in the range
        current_date = datetime.combine(start_date, datetime.min.time())
        end_datetime = datetime.combine(end_date, datetime.max.time())
        
        import random
        random.seed(42)  # For consistent mock data
        
        while current_date <= end_datetime:
            # Generate 3-15 jobs per day
            num_jobs = random.randint(3, 15)
            
            for _ in range(num_jobs):
                start_time = current_date + timedelta(
                    hours=random.randint(0, 23),
                    minutes=random.randint(0, 59)
                )
                
                # Job duration between 5 minutes and 4 hours
                duration = random.randint(5, 240)
                end_time = start_time + timedelta(minutes=duration)
                
                job = MockJobData(
                    start_time=start_time,
                    end_time=end_time,
                    status=random.choices(statuses, weights=[70, 20, 10])[0],  # More finished jobs
                    spider=random.choice(spiders),
                    project=random.choice(projects),
                    scraped_count=random.randint(50, 5000),
                    items_count=random.randint(10, 1000),
                    node_id=random.choice(nodes)
                )
                
                mock_data.append(job)
            
            current_date += timedelta(days=1)
        
        # Apply filters
        if filters.spider_names:
            mock_data = [j for j in mock_data if j.spider in filters.spider_names]
        
        return mock_data
    
    async def get_performance_summary(self, filters: ReportFilter) -> PerformanceSummary:
        """Generate performance summary data"""
        # Use mock data for demonstration
        executions = self._generate_mock_data(filters)
        
        if not executions:
            return self._empty_performance_summary()
        
        # Calculate metrics using mock data
        total_jobs = len(executions)
        successful_jobs = len([e for e in executions if e.status == 'finished'])
        failed_jobs = len([e for e in executions if e.status in ['failed', 'error']])
        
        # Overall metrics
        success_rate = successful_jobs / total_jobs if total_jobs > 0 else 0
        total_pages = sum(e.scraped_count or 0 for e in executions)
        total_items = sum(e.items_count or 0 for e in executions)
        
        # Performance calculations
        completed_jobs = [e for e in executions if e.end_time and e.start_time]
        durations = [(e.end_time - e.start_time).total_seconds() / 60 for e in completed_jobs]
        avg_duration = sum(durations) / len(durations) if durations else 0
        
        # Calculate pages and items per minute
        total_duration_minutes = sum(durations) if durations else 1
        avg_pages_per_minute = total_pages / total_duration_minutes if total_duration_minutes > 0 else 0
        avg_items_per_minute = total_items / total_duration_minutes if total_duration_minutes > 0 else 0
        
        # Top performers
        spider_stats = self._calculate_spider_performance(executions)
        project_stats = self._calculate_project_activity(executions)
        
        # Performance issues and recommendations
        issues, recommendations = self._analyze_performance_issues(executions, success_rate)
        
        return PerformanceSummary(
            summary_period=f"{filters.start_date} to {filters.end_date}",
            total_jobs_executed=total_jobs,
            overall_success_rate=success_rate,
            total_pages_scraped=total_pages,
            total_items_extracted=total_items,
            average_job_duration=avg_duration,
            average_pages_per_minute=avg_pages_per_minute,
            average_items_per_minute=avg_items_per_minute,
            average_cpu_utilization=75.0,  # Placeholder - would need system metrics
            average_memory_utilization=60.0,  # Placeholder
            peak_concurrent_jobs=self._calculate_peak_concurrency(executions),
            top_performing_spiders=spider_stats[:5],
            most_active_projects=project_stats[:5],
            performance_issues=issues,
            recommendations=recommendations
        )
    
    async def get_error_analysis(self, filters: ReportFilter) -> ErrorAnalysis:
        """Generate error analysis data"""
        # Use mock data for demonstration
        all_executions = self._generate_mock_data(filters)
        failed_executions = [e for e in all_executions if e.status in ['failed', 'error']]
        total_executions = len(all_executions)
        
        if not failed_executions:
            return self._empty_error_analysis()
        
        total_errors = len(failed_executions)
        error_rate = total_errors / total_executions if total_executions > 0 else 0
        
        # Analyze error patterns
        error_by_type = self._group_errors_by_type(failed_executions)
        error_by_spider = self._group_errors_by_spider(failed_executions)
        error_by_node = self._group_errors_by_node(failed_executions)
        
        # Trend analysis
        error_trend_hourly = self._calculate_error_trends(failed_executions, 'hourly')
        error_trend_daily = self._calculate_error_trends(failed_executions, 'daily')
        
        # Top errors and problematic spiders
        top_errors = self._get_top_error_messages(failed_executions)
        problematic_spiders = self._identify_problematic_spiders(failed_executions)
        
        # Pattern analysis
        patterns, suggestions = self._analyze_error_patterns(failed_executions)
        
        return ErrorAnalysis(
            analysis_period=f"{filters.start_date} to {filters.end_date}",
            total_errors=total_errors,
            error_rate=error_rate,
            unique_error_types=len(set(e.status for e in failed_executions)),
            error_by_type=error_by_type,
            error_by_spider=error_by_spider,
            error_by_node=error_by_node,
            error_trend_hourly=error_trend_hourly,
            error_trend_daily=error_trend_daily,
            top_error_messages=top_errors,
            problematic_spiders=problematic_spiders,
            error_patterns=patterns,
            resolution_suggestions=suggestions
        )
    
    async def get_analytics_metrics(self, filters: ReportFilter) -> List[AnalyticsMetric]:
        """Get comprehensive analytics metrics"""
        metrics = []
        
        # Job success rate metric
        success_rate = await self._calculate_success_rate_metric(filters)
        metrics.append(success_rate)
        
        # Average job duration metric
        avg_duration = await self._calculate_avg_duration_metric(filters)
        metrics.append(avg_duration)
        
        # Throughput metrics
        pages_per_hour = await self._calculate_pages_per_hour_metric(filters)
        metrics.append(pages_per_hour)
        
        items_per_hour = await self._calculate_items_per_hour_metric(filters)
        metrics.append(items_per_hour)
        
        # Error rate metric
        error_rate = await self._calculate_error_rate_metric(filters)
        metrics.append(error_rate)
        
        return metrics
    
    def _empty_performance_summary(self) -> PerformanceSummary:
        """Return empty performance summary"""
        return PerformanceSummary(
            summary_period="No data available",
            total_jobs_executed=0,
            overall_success_rate=0.0,
            total_pages_scraped=0,
            total_items_extracted=0,
            average_job_duration=0.0,
            average_pages_per_minute=0.0,
            average_items_per_minute=0.0,
            average_cpu_utilization=0.0,
            average_memory_utilization=0.0,
            peak_concurrent_jobs=0,
            top_performing_spiders=[],
            most_active_projects=[],
            performance_issues=[],
            recommendations=[]
        )
    
    def _empty_error_analysis(self) -> ErrorAnalysis:
        """Return empty error analysis"""
        return ErrorAnalysis(
            analysis_period="No data available",
            total_errors=0,
            error_rate=0.0,
            unique_error_types=0,
            error_by_type=[],
            error_by_spider=[],
            error_by_node=[],
            error_trend_hourly=[],
            error_trend_daily=[],
            top_error_messages=[],
            problematic_spiders=[],
            error_patterns=[],
            resolution_suggestions=[]
        )
    
    def _calculate_spider_performance(self, executions: List[MockJobData]) -> List[Dict[str, Any]]:
        """Calculate spider performance statistics"""
        spider_stats = {}
        
        for execution in executions:
            spider = execution.spider
            if spider not in spider_stats:
                spider_stats[spider] = {
                    'name': spider,
                    'total_jobs': 0,
                    'successful_jobs': 0,
                    'total_pages': 0,
                    'total_items': 0,
                    'total_duration': 0
                }
            
            stats = spider_stats[spider]
            stats['total_jobs'] += 1
            
            if execution.status == 'finished':
                stats['successful_jobs'] += 1
            
            if execution.scraped_count:
                stats['total_pages'] += execution.scraped_count
            
            if execution.items_count:
                stats['total_items'] += execution.items_count
            
            if execution.start_time and execution.end_time:
                duration = (execution.end_time - execution.start_time).total_seconds()
                stats['total_duration'] += duration
        
        # Calculate derived metrics
        result = []
        for spider, stats in spider_stats.items():
            success_rate = stats['successful_jobs'] / stats['total_jobs'] if stats['total_jobs'] > 0 else 0
            avg_duration = stats['total_duration'] / stats['total_jobs'] if stats['total_jobs'] > 0 else 0
            
            result.append({
                'spider_name': spider,
                'total_jobs': stats['total_jobs'],
                'success_rate': success_rate,
                'total_pages': stats['total_pages'],
                'total_items': stats['total_items'],
                'average_duration_minutes': avg_duration / 60
            })
        
        # Sort by success rate and total jobs
        return sorted(result, key=lambda x: (x['success_rate'], x['total_jobs']), reverse=True)
    
    def _calculate_project_activity(self, executions: List[MockJobData]) -> List[Dict[str, Any]]:
        """Calculate project activity statistics"""
        project_stats = {}
        
        for execution in executions:
            project = execution.project
            if project not in project_stats:
                project_stats[project] = {
                    'project_id': project,
                    'total_jobs': 0,
                    'unique_spiders': set(),
                    'total_pages': 0,
                    'total_items': 0
                }
            
            stats = project_stats[project]
            stats['total_jobs'] += 1
            stats['unique_spiders'].add(execution.spider)
            
            if execution.scraped_count:
                stats['total_pages'] += execution.scraped_count
            
            if execution.items_count:
                stats['total_items'] += execution.items_count
        
        # Convert to list format
        result = []
        for project_id, stats in project_stats.items():
            result.append({
                'project_id': project_id,
                'total_jobs': stats['total_jobs'],
                'unique_spiders': len(stats['unique_spiders']),
                'total_pages': stats['total_pages'],
                'total_items': stats['total_items']
            })
        
        return sorted(result, key=lambda x: x['total_jobs'], reverse=True)
    
    def _analyze_performance_issues(self, executions: List[MockJobData], success_rate: float) -> tuple:
        """Analyze performance issues and generate recommendations"""
        issues = []
        recommendations = []
        
        # Low success rate
        if success_rate < 0.8:
            issues.append(f"Low overall success rate: {success_rate:.1%}")
            recommendations.append("Review failed jobs and common error patterns")
        
        # Long-running jobs
        long_jobs = [e for e in executions if e.start_time and e.end_time and 
                    (e.end_time - e.start_time).total_seconds() > 3600]  # > 1 hour
        
        if len(long_jobs) > len(executions) * 0.1:  # > 10% are long-running
            issues.append(f"{len(long_jobs)} jobs took longer than 1 hour")
            recommendations.append("Consider optimizing spider logic or adding timeout settings")
        
        # High error concentration
        spider_error_rates = {}
        for execution in executions:
            spider = execution.spider or 'unknown'
            if spider not in spider_error_rates:
                spider_error_rates[spider] = {'total': 0, 'errors': 0}
            
            spider_error_rates[spider]['total'] += 1
            if execution.status in ['failed', 'error']:
                spider_error_rates[spider]['errors'] += 1
        
        problematic_spiders = []
        for spider, stats in spider_error_rates.items():
            error_rate = stats['errors'] / stats['total']
            if error_rate > 0.3 and stats['total'] >= 5:  # > 30% error rate with at least 5 jobs
                problematic_spiders.append(spider)
        
        if problematic_spiders:
            issues.append(f"High error rate spiders: {', '.join(problematic_spiders)}")
            recommendations.append("Focus debugging efforts on high-error-rate spiders")
        
        return issues, recommendations
    
    def _calculate_peak_concurrency(self, executions: List[MockJobData]) -> int:
        """Calculate peak concurrent jobs"""
        # Create timeline of start/end events
        events = []
        for execution in executions:
            start_time = execution.start_time
            end_time = execution.end_time
            if start_time:
                events.append((start_time, 'start'))
            if end_time:
                events.append((end_time, 'end'))
        
        # Sort events by timestamp
        events.sort(key=lambda x: x[0])
        
        # Calculate peak concurrency
        current_count = 0
        peak_count = 0
        
        for timestamp, event_type in events:
            if event_type == 'start':
                current_count += 1
                peak_count = max(peak_count, current_count)
            else:
                current_count -= 1
        
        return peak_count
    
    def _group_errors_by_type(self, failed_executions: List[MockJobData]) -> List[Dict[str, Any]]:
        """Group errors by type"""
        error_types = {}
        
        for execution in failed_executions:
            error_type = execution.status or 'unknown'
            if error_type not in error_types:
                error_types[error_type] = 0
            error_types[error_type] += 1
        
        return [
            {'error_type': error_type, 'count': count, 'percentage': count / len(failed_executions)}
            for error_type, count in sorted(error_types.items(), key=lambda x: x[1], reverse=True)
        ]
    
    def _group_errors_by_spider(self, failed_executions: List[MockJobData]) -> List[Dict[str, Any]]:
        """Group errors by spider"""
        spider_errors = {}
        
        for execution in failed_executions:
            spider = execution.spider or 'unknown'
            if spider not in spider_errors:
                spider_errors[spider] = 0
            spider_errors[spider] += 1
        
        return [
            {'spider_name': spider, 'error_count': count}
            for spider, count in sorted(spider_errors.items(), key=lambda x: x[1], reverse=True)
        ]
    
    def _group_errors_by_node(self, failed_executions: List[MockJobData]) -> List[Dict[str, Any]]:
        """Group errors by node"""
        node_errors = {}
        
        for execution in failed_executions:
            node_id = execution.node_id or 'unknown'
            if node_id not in node_errors:
                node_errors[node_id] = 0
            node_errors[node_id] += 1
        
        return [
            {'node_id': node_id, 'error_count': count}
            for node_id, count in sorted(node_errors.items(), key=lambda x: x[1], reverse=True)
        ]
    
    def _calculate_error_trends(self, failed_executions: List[MockJobData], granularity: str) -> List[Dict[str, Any]]:
        """Calculate error trends by hour or day"""
        trends = {}
        
        for execution in failed_executions:
            start_time = execution.start_time
            if not start_time:
                continue
            
            if granularity == 'hourly':
                key = start_time.strftime('%Y-%m-%d %H:00')
            else:  # daily
                key = start_time.strftime('%Y-%m-%d')
            
            if key not in trends:
                trends[key] = 0
            trends[key] += 1
        
        return [
            {'period': period, 'error_count': count}
            for period, count in sorted(trends.items())
        ]
    
    def _get_top_error_messages(self, failed_executions: List[MockJobData]) -> List[Dict[str, Any]]:
        """Get top error messages"""
        # For now, return placeholder data since we don't store detailed error messages
        # In a real implementation, you'd parse log files or store error details
        return [
            {'error_message': 'Connection timeout', 'count': 15, 'affected_spiders': ['spider1', 'spider2']},
            {'error_message': 'HTTP 404 Not Found', 'count': 12, 'affected_spiders': ['spider3']},
            {'error_message': 'Memory limit exceeded', 'count': 8, 'affected_spiders': ['spider4']},
        ]
    
    def _identify_problematic_spiders(self, failed_executions: List[MockJobData]) -> List[Dict[str, Any]]:
        """Identify spiders with highest error rates"""
        spider_stats = {}
        
        # Also need to get total executions per spider for error rate calculation
        for execution in failed_executions:
            spider = execution.spider or 'unknown'
            if spider not in spider_stats:
                spider_stats[spider] = {'errors': 0, 'total': 0}
            spider_stats[spider]['errors'] += 1
        
        # Get total job counts (this is simplified - in real implementation, query all executions)
        for spider in spider_stats:
            spider_stats[spider]['total'] = spider_stats[spider]['errors'] * 2  # Placeholder assumption
        
        result = []
        for spider, stats in spider_stats.items():
            error_rate = stats['errors'] / stats['total'] if stats['total'] > 0 else 0
            result.append({
                'spider_name': spider,
                'total_jobs': stats['total'],
                'error_count': stats['errors'],
                'error_rate': error_rate
            })
        
        return sorted(result, key=lambda x: x['error_rate'], reverse=True)[:10]
    
    def _analyze_error_patterns(self, failed_executions: List[MockJobData]) -> tuple:
        """Analyze error patterns and generate resolution suggestions"""
        patterns = []
        suggestions = []
        
        # Time-based patterns
        hour_counts = {}
        for execution in failed_executions:
            start_time = execution.start_time
            if start_time:
                hour = start_time.hour
                hour_counts[hour] = hour_counts.get(hour, 0) + 1
        
        if hour_counts:
            peak_hour = max(hour_counts, key=hour_counts.get)
            if hour_counts[peak_hour] > len(failed_executions) * 0.2:  # > 20% in one hour
                patterns.append(f"High error concentration at {peak_hour}:00 hour")
                suggestions.append("Investigate system load or external service availability during peak error times")
        
        # Node-based patterns
        node_counts = {}
        for execution in failed_executions:
            node_id = execution.node_id or 'unknown'
            node_counts[node_id] = node_counts.get(node_id, 0) + 1
        
        if len(node_counts) > 1:
            max_node_errors = max(node_counts.values())
            if max_node_errors > len(failed_executions) * 0.5:  # One node has > 50% of errors
                patterns.append("Error concentration on specific nodes")
                suggestions.append("Check node health and resource availability")
        
        return patterns, suggestions
    
    async def _calculate_success_rate_metric(self, filters: ReportFilter) -> AnalyticsMetric:
        """Calculate success rate metric with trend"""
        # Current period success rate
        current_summary = await self.get_performance_summary(filters)
        current_value = current_summary.overall_success_rate
        
        # Previous period for comparison
        if filters.start_date and filters.end_date:
            period_length = filters.end_date - filters.start_date
            prev_filters = ReportFilter(
                start_date=filters.start_date - period_length,
                end_date=filters.start_date,
                project_ids=filters.project_ids,
                spider_names=filters.spider_names
            )
            prev_summary = await self.get_performance_summary(prev_filters)
            previous_value = prev_summary.overall_success_rate
            
            # Calculate trend
            if previous_value > 0:
                change = (current_value - previous_value) / previous_value
                trend = "up" if change > 0.05 else "down" if change < -0.05 else "stable"
            else:
                trend = "up" if current_value > 0 else "stable"
        else:
            previous_value = None
            trend = None
        
        return AnalyticsMetric(
            metric_id="success_rate",
            name="Job Success Rate",
            description="Percentage of jobs that completed successfully",
            calculation_method="successful_jobs / total_jobs",
            data_source="job_executions",
            aggregation_function="percentage",
            unit="%",
            format_as_percentage=True,
            warning_threshold=0.8,
            critical_threshold=0.6,
            current_value=current_value,
            previous_value=previous_value,
            trend=trend
        )
    
    async def _calculate_avg_duration_metric(self, filters: ReportFilter) -> AnalyticsMetric:
        """Calculate average job duration metric"""
        summary = await self.get_performance_summary(filters)
        
        return AnalyticsMetric(
            metric_id="avg_duration",
            name="Average Job Duration",
            description="Average time taken for job completion",
            calculation_method="sum(job_durations) / count(completed_jobs)",
            data_source="job_executions",
            aggregation_function="average",
            unit="minutes",
            decimal_places=1,
            warning_threshold=60.0,  # 1 hour
            critical_threshold=180.0,  # 3 hours
            current_value=summary.average_job_duration
        )
    
    async def _calculate_pages_per_hour_metric(self, filters: ReportFilter) -> AnalyticsMetric:
        """Calculate pages scraped per hour metric"""
        summary = await self.get_performance_summary(filters)
        
        return AnalyticsMetric(
            metric_id="pages_per_hour",
            name="Pages Per Hour",
            description="Average pages scraped per hour",
            calculation_method="total_pages / total_hours",
            data_source="job_executions",
            aggregation_function="rate",
            unit="pages/hour",
            decimal_places=0,
            current_value=summary.average_pages_per_minute * 60
        )
    
    async def _calculate_items_per_hour_metric(self, filters: ReportFilter) -> AnalyticsMetric:
        """Calculate items extracted per hour metric"""
        summary = await self.get_performance_summary(filters)
        
        return AnalyticsMetric(
            metric_id="items_per_hour",
            name="Items Per Hour",
            description="Average items extracted per hour",
            calculation_method="total_items / total_hours",
            data_source="job_executions",
            aggregation_function="rate",
            unit="items/hour",
            decimal_places=0,
            current_value=summary.average_items_per_minute * 60
        )
    
    async def _calculate_error_rate_metric(self, filters: ReportFilter) -> AnalyticsMetric:
        """Calculate error rate metric"""
        error_analysis = await self.get_error_analysis(filters)
        
        return AnalyticsMetric(
            metric_id="error_rate",
            name="Error Rate",
            description="Percentage of jobs that failed",
            calculation_method="failed_jobs / total_jobs",
            data_source="job_executions",
            aggregation_function="percentage",
            unit="%",
            format_as_percentage=True,
            warning_threshold=0.1,  # 10%
            critical_threshold=0.25,  # 25%
            current_value=error_analysis.error_rate
        )


class ChartGenerator:
    """Generate charts and visualizations for reports"""
    
    def __init__(self, data_aggregator: ReportDataAggregator):
        self.aggregator = data_aggregator
    
    async def generate_job_trend_chart(self, filters: ReportFilter) -> Dict[str, Any]:
        """Generate job execution trend chart"""
        # Use mock data for demonstration
        executions = self.aggregator._generate_mock_data(filters)
        
        # Group by day
        daily_counts = {}
        daily_success = {}
        
        for execution in executions:
            start_time = execution.start_time
            if not start_time:
                continue
            
            day_key = start_time.strftime('%Y-%m-%d')
            if day_key not in daily_counts:
                daily_counts[day_key] = 0
                daily_success[day_key] = 0
            
            daily_counts[day_key] += 1
            if execution.status == 'finished':
                daily_success[day_key] += 1
        
        # Prepare chart data
        labels = sorted(daily_counts.keys())
        job_counts = [daily_counts[day] for day in labels]
        success_rates = [
            (daily_success[day] / daily_counts[day] * 100) if daily_counts[day] > 0 else 0
            for day in labels
        ]
        
        return {
            'type': 'line',
            'data': {
                'labels': labels,
                'datasets': [
                    {
                        'label': 'Total Jobs',
                        'data': job_counts,
                        'borderColor': 'rgb(75, 192, 192)',
                        'backgroundColor': 'rgba(75, 192, 192, 0.2)',
                        'yAxisID': 'y'
                    },
                    {
                        'label': 'Success Rate (%)',
                        'data': success_rates,
                        'borderColor': 'rgb(255, 99, 132)',
                        'backgroundColor': 'rgba(255, 99, 132, 0.2)',
                        'yAxisID': 'y1'
                    }
                ]
            },
            'options': {
                'responsive': True,
                'plugins': {
                    'title': {
                        'display': True,
                        'text': 'Job Execution Trends'
                    }
                },
                'scales': {
                    'y': {
                        'type': 'linear',
                        'display': True,
                        'position': 'left',
                    },
                    'y1': {
                        'type': 'linear',
                        'display': True,
                        'position': 'right',
                        'grid': {
                            'drawOnChartArea': False,
                        },
                    }
                }
            }
        }
    
    async def generate_spider_performance_chart(self, filters: ReportFilter) -> Dict[str, Any]:
        """Generate spider performance comparison chart"""
        summary = await self.aggregator.get_performance_summary(filters)
        
        # Get top 10 spiders
        top_spiders = summary.top_performing_spiders[:10]
        
        labels = [spider['spider_name'] for spider in top_spiders]
        success_rates = [spider['success_rate'] * 100 for spider in top_spiders]
        job_counts = [spider['total_jobs'] for spider in top_spiders]
        
        return {
            'type': 'bar',
            'data': {
                'labels': labels,
                'datasets': [
                    {
                        'label': 'Success Rate (%)',
                        'data': success_rates,
                        'backgroundColor': 'rgba(54, 162, 235, 0.5)',
                        'borderColor': 'rgba(54, 162, 235, 1)',
                        'borderWidth': 1,
                        'yAxisID': 'y'
                    },
                    {
                        'label': 'Total Jobs',
                        'data': job_counts,
                        'backgroundColor': 'rgba(255, 206, 86, 0.5)',
                        'borderColor': 'rgba(255, 206, 86, 1)',
                        'borderWidth': 1,
                        'yAxisID': 'y1'
                    }
                ]
            },
            'options': {
                'responsive': True,
                'plugins': {
                    'title': {
                        'display': True,
                        'text': 'Spider Performance Comparison'
                    }
                },
                'scales': {
                    'y': {
                        'beginAtZero': True,
                        'max': 100,
                        'position': 'left',
                    },
                    'y1': {
                        'beginAtZero': True,
                        'position': 'right',
                        'grid': {
                            'drawOnChartArea': False,
                        },
                    }
                }
            }
        }
    
    async def generate_error_distribution_chart(self, filters: ReportFilter) -> Dict[str, Any]:
        """Generate error distribution pie chart"""
        error_analysis = await self.aggregator.get_error_analysis(filters)
        
        error_types = error_analysis.error_by_type[:10]  # Top 10 error types
        
        labels = [error['error_type'] for error in error_types]
        data = [error['count'] for error in error_types]
        
        # Generate colors
        colors = [
            '#FF6384', '#36A2EB', '#FFCE56', '#4BC0C0', '#9966FF',
            '#FF9F40', '#FF6384', '#C9CBCF', '#4BC0C0', '#FF6384'
        ]
        
        return {
            'type': 'pie',
            'data': {
                'labels': labels,
                'datasets': [{
                    'data': data,
                    'backgroundColor': colors[:len(data)],
                    'borderWidth': 1
                }]
            },
            'options': {
                'responsive': True,
                'plugins': {
                    'title': {
                        'display': True,
                        'text': 'Error Distribution by Type'
                    },
                    'legend': {
                        'position': 'bottom'
                    }
                }
            }
        }


class ReportTemplateProcessor:
    """Process and render report templates"""
    
    def __init__(self, data_aggregator: ReportDataAggregator, chart_generator: ChartGenerator):
        self.aggregator = data_aggregator
        self.chart_generator = chart_generator
    
    async def process_template(self, template: ReportTemplate, filters: ReportFilter) -> Dict[str, Any]:
        """Process a report template with the given filters"""
        report_data = {
            'template': template.dict(),
            'metadata': await self._generate_metadata(filters),
            'sections': []
        }
        
        for section in template.sections:
            section_data = await self._process_section(section, filters)
            report_data['sections'].append(section_data)
        
        return report_data
    
    async def _process_section(self, section: ReportSection, filters: ReportFilter) -> Dict[str, Any]:
        """Process an individual report section"""
        section_data = section.dict()
        section_data['processed_visualizations'] = []
        
        for viz in section.visualizations:
            viz_data = await self._process_visualization(viz, filters)
            section_data['processed_visualizations'].append(viz_data)
        
        return section_data
    
    async def _process_visualization(self, viz: ReportVisualization, filters: ReportFilter) -> Dict[str, Any]:
        """Process a visualization configuration and generate chart data"""
        viz_data = viz.dict()
        
        # Generate chart based on data source
        if viz.data_source == 'job_trends':
            chart_data = await self.chart_generator.generate_job_trend_chart(filters)
        elif viz.data_source == 'spider_performance':
            chart_data = await self.chart_generator.generate_spider_performance_chart(filters)
        elif viz.data_source == 'error_distribution':
            chart_data = await self.chart_generator.generate_error_distribution_chart(filters)
        else:
            # Default empty chart
            chart_data = {
                'type': 'bar',
                'data': {'labels': [], 'datasets': []},
                'options': {}
            }
        
        viz_data['chart_data'] = chart_data
        return viz_data
    
    async def _generate_metadata(self, filters: ReportFilter) -> ReportMetadata:
        """Generate report metadata"""
        # Calculate data quality metrics
        query = self.aggregator.db.query(JobExecution)
        if filters.start_date:
            query = query.filter(JobExecution.start_time >= filters.start_date)
        if filters.end_date:
            query = query.filter(JobExecution.start_time <= filters.end_date)
        
        total_records = query.count()
        
        # Simple data completeness check
        complete_records = query.filter(
            JobExecution.start_time.isnot(None),
            JobExecution.spider_name.isnot(None),
            JobExecution.status.isnot(None)
        ).count()
        
        completeness = complete_records / total_records if total_records > 0 else 1.0
        
        return ReportMetadata(
            total_records=total_records,
            date_range={
                'start': filters.start_date.isoformat() if filters.start_date else '',
                'end': filters.end_date.isoformat() if filters.end_date else ''
            },
            generation_timestamp=datetime.now(),
            data_completeness=completeness,
            missing_data_fields=[],
            query_execution_time=0.1,  # Placeholder
            report_generation_time=0.5,  # Placeholder
            filters_summary=filters.dict()
        )


class ReportExporter:
    """Export reports in various formats"""
    
    def __init__(self):
        self.temp_dir = Path(tempfile.gettempdir()) / 'scrapydash_reports'
        self.temp_dir.mkdir(exist_ok=True)
    
    async def export_html(self, report_data: Dict[str, Any], filename: Optional[str] = None) -> str:
        """Export report as HTML"""
        if not filename:
            filename = f"report_{uuid.uuid4().hex[:8]}.html"
        
        file_path = self.temp_dir / filename
        
        # Generate HTML content
        html_content = self._generate_html(report_data)
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        return str(file_path)
    
    async def export_json(self, report_data: Dict[str, Any], filename: Optional[str] = None) -> str:
        """Export report as JSON"""
        if not filename:
            filename = f"report_{uuid.uuid4().hex[:8]}.json"
        
        file_path = self.temp_dir / filename
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(report_data, f, indent=2, default=str)
        
        return str(file_path)
    
    async def export_csv(self, report_data: Dict[str, Any], filename: Optional[str] = None) -> str:
        """Export report data as CSV"""
        if not filename:
            filename = f"report_{uuid.uuid4().hex[:8]}.csv"
        
        file_path = self.temp_dir / filename
        
        # Extract tabular data from report
        csv_data = self._extract_csv_data(report_data)
        
        with open(file_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            for row in csv_data:
                writer.writerow(row)
        
        return str(file_path)
    
    def _generate_html(self, report_data: Dict[str, Any]) -> str:
        """Generate HTML content for report"""
        template = report_data['template']
        metadata = report_data['metadata']
        sections = report_data['sections']
        
        html_parts = [
            '<!DOCTYPE html>',
            '<html lang="en">',
            '<head>',
            '<meta charset="UTF-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1.0">',
            f'<title>{template["name"]}</title>',
            '<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>',
            '<style>',
            self._get_html_styles(),
            '</style>',
            '</head>',
            '<body>',
            '<div class="container">',
            '<header>',
            f'<h1>{template["name"]}</h1>',
            f'<p class="description">{template.get("description", "")}</p>',
            f'<p class="metadata">Generated: {metadata["generation_timestamp"]} | Records: {metadata["total_records"]}</p>',
            '</header>',
            '<main>'
        ]
        
        # Add sections
        for section in sections:
            html_parts.extend(self._generate_section_html(section))
        
        html_parts.extend([
            '</main>',
            '</div>',
            '<script>',
            self._generate_chart_scripts(sections),
            '</script>',
            '</body>',
            '</html>'
        ])
        
        return '\n'.join(html_parts)
    
    def _get_html_styles(self) -> str:
        """Get CSS styles for HTML reports"""
        return """
        body { 
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; 
            line-height: 1.6; 
            color: #333; 
            margin: 0; 
            padding: 20px;
            background: #f5f5f5;
        }
        .container { 
            max-width: 1200px; 
            margin: 0 auto; 
            background: white;
            border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            padding: 30px;
        }
        header { 
            border-bottom: 2px solid #e0e0e0; 
            padding-bottom: 20px; 
            margin-bottom: 30px; 
        }
        h1 { 
            color: #2c3e50; 
            margin: 0 0 10px 0; 
            font-size: 2.5em;
            font-weight: 300;
        }
        .description { 
            color: #7f8c8d; 
            font-size: 1.1em; 
            margin: 0;
        }
        .metadata { 
            color: #95a5a6; 
            font-size: 0.9em; 
            margin: 10px 0 0 0;
        }
        .section { 
            margin-bottom: 40px; 
            padding: 20px;
            border-left: 4px solid #3498db;
            background: #f8f9fa;
        }
        .section h2 { 
            color: #2c3e50; 
            margin-top: 0; 
            font-size: 1.8em;
            font-weight: 400;
        }
        .visualization { 
            margin: 20px 0; 
            padding: 20px;
            background: white;
            border-radius: 6px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        }
        .chart-container { 
            position: relative; 
            height: 400px; 
            margin: 20px 0; 
        }
        .metric-card {
            display: inline-block;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
            margin: 10px;
            border-radius: 8px;
            text-align: center;
            min-width: 150px;
        }
        .metric-value {
            font-size: 2.5em;
            font-weight: bold;
            margin-bottom: 5px;
        }
        .metric-label {
            font-size: 0.9em;
            opacity: 0.9;
        }
        """
    
    def _generate_section_html(self, section: Dict[str, Any]) -> List[str]:
        """Generate HTML for a report section"""
        html_parts = [
            '<section class="section">',
            f'<h2>{section["title"]}</h2>'
        ]
        
        if section.get('description'):
            html_parts.append(f'<p>{section["description"]}</p>')
        
        # Add text content if present
        if section.get('text_content'):
            html_parts.append(f'<div class="text-content">{section["text_content"]}</div>')
        
        # Add visualizations
        for viz in section.get('processed_visualizations', []):
            html_parts.extend(self._generate_visualization_html(viz))
        
        html_parts.append('</section>')
        return html_parts
    
    def _generate_visualization_html(self, viz: Dict[str, Any]) -> List[str]:
        """Generate HTML for a visualization"""
        chart_id = f"chart_{viz['visualization_id']}"
        
        html_parts = [
            '<div class="visualization">',
            f'<h3>{viz["title"]}</h3>'
        ]
        
        if viz.get('description'):
            html_parts.append(f'<p>{viz["description"]}</p>')
        
        if viz['chart_type'] == 'metric_card':
            # Special handling for metric cards
            html_parts.append('<div class="metric-cards">')
            # Placeholder for metric cards
            html_parts.append('</div>')
        else:
            # Chart visualization
            html_parts.extend([
                '<div class="chart-container">',
                f'<canvas id="{chart_id}"></canvas>',
                '</div>'
            ])
        
        html_parts.append('</div>')
        return html_parts
    
    def _generate_chart_scripts(self, sections: List[Dict[str, Any]]) -> str:
        """Generate JavaScript for chart rendering"""
        scripts = []
        
        for section in sections:
            for viz in section.get('processed_visualizations', []):
                if viz['chart_type'] != 'metric_card':
                    chart_id = f"chart_{viz['visualization_id']}"
                    chart_data = viz.get('chart_data', {})
                    
                    script = f"""
                    var ctx_{viz['visualization_id']} = document.getElementById('{chart_id}').getContext('2d');
                    var chart_{viz['visualization_id']} = new Chart(ctx_{viz['visualization_id']}, {json.dumps(chart_data)});
                    """
                    scripts.append(script)
        
        return '\n'.join(scripts)
    
    def _extract_csv_data(self, report_data: Dict[str, Any]) -> List[List[str]]:
        """Extract tabular data from report for CSV export"""
        csv_rows = []
        
        # Add header
        csv_rows.append(['Report', 'Section', 'Metric', 'Value', 'Description'])
        
        template_name = report_data['template']['name']
        
        # Extract data from sections
        for section in report_data['sections']:
            section_name = section['title']
            
            for viz in section.get('processed_visualizations', []):
                viz_title = viz['title']
                
                # Extract chart data if available
                chart_data = viz.get('chart_data', {})
                if chart_data and 'data' in chart_data:
                    data = chart_data['data']
                    labels = data.get('labels', [])
                    
                    for dataset in data.get('datasets', []):
                        dataset_label = dataset.get('label', 'Data')
                        values = dataset.get('data', [])
                        
                        for i, value in enumerate(values):
                            label = labels[i] if i < len(labels) else f'Item {i+1}'
                            csv_rows.append([
                                template_name,
                                section_name,
                                f'{viz_title} - {dataset_label}',
                                str(value),
                                label
                            ])
        
        return csv_rows


class ReportGeneratorService:
    """Main service for report generation and management"""
    
    def __init__(self):
        self.templates_cache = {}
        self.execution_cache = {}
        self.cache_ttl = timedelta(hours=1)
    
    async def generate_report(
        self, 
        template_id: str, 
        filters: ReportFilter, 
        output_format: ReportFormat = ReportFormat.HTML,
        execution_id: Optional[str] = None
    ) -> str:
        """Generate a report from template"""
        
        # Create execution record if not provided
        if not execution_id:
            execution_id = f"exec_{uuid.uuid4().hex[:12]}"
        
        try:
            # Update execution status
            await self._update_execution_status(
                execution_id, ReportStatus.GENERATING, 
                {"message": "Starting report generation"}
            )
            
            # Get template
            template = await self._get_template(template_id)
            if not template:
                raise HTTPException(status_code=404, detail=f"Template '{template_id}' not found")
            
            # Initialize services
            db_session = next(get_db())
            try:
                data_aggregator = ReportDataAggregator(db_session)
                chart_generator = ChartGenerator(data_aggregator)
                template_processor = ReportTemplateProcessor(data_aggregator, chart_generator)
                exporter = ReportExporter()
                
                # Process template
                await self._update_execution_status(
                    execution_id, ReportStatus.GENERATING,
                    {"message": "Processing template and generating visualizations"}
                )
                
                report_data = await template_processor.process_template(template, filters)
                
                # Export report
                await self._update_execution_status(
                    execution_id, ReportStatus.GENERATING,
                    {"message": f"Exporting report in {output_format.value} format"}
                )
                
                if output_format == ReportFormat.HTML:
                    file_path = await exporter.export_html(report_data)
                elif output_format == ReportFormat.JSON:
                    file_path = await exporter.export_json(report_data)
                elif output_format == ReportFormat.CSV:
                    file_path = await exporter.export_csv(report_data)
                else:
                    raise HTTPException(status_code=400, detail=f"Unsupported format: {output_format}")
                
                # Update execution as completed
                await self._update_execution_status(
                    execution_id, ReportStatus.COMPLETED,
                    {"file_path": file_path, "message": "Report generation completed successfully"}
                )
                
                return file_path
                
            finally:
                db_session.close()
                
        except Exception as e:
            # Update execution as failed
            await self._update_execution_status(
                execution_id, ReportStatus.FAILED,
                {"error": str(e), "message": f"Report generation failed: {str(e)}"}
            )
            raise
    
    async def get_available_templates(self) -> List[ReportTemplate]:
        """Get list of available report templates"""
        # For now, return predefined templates
        # In a full implementation, these would be stored in database
        
        return [
            await self._get_performance_summary_template(),
            await self._get_spider_analysis_template(),
            await self._get_error_analysis_template(),
            await self._get_trend_analysis_template()
        ]
    
    async def _get_template(self, template_id: str) -> Optional[ReportTemplate]:
        """Get report template by ID"""
        templates = await self.get_available_templates()
        return next((t for t in templates if t.template_id == template_id), None)
    
    async def _get_performance_summary_template(self) -> ReportTemplate:
        """Get performance summary report template"""
        from ..schemas.reporting import ReportSection, ReportVisualization, VisualizationType
        
        return ReportTemplate(
            template_id="performance_summary",
            name="Performance Summary Report",
            description="Comprehensive overview of spider performance and execution metrics",
            report_type=ReportType.PERFORMANCE_SUMMARY,
            sections=[
                ReportSection(
                    section_id="overview",
                    title="Executive Summary",
                    description="High-level performance metrics and key insights",
                    order=1,
                    visualizations=[
                        ReportVisualization(
                            visualization_id="key_metrics",
                            title="Key Performance Metrics",
                            chart_type=VisualizationType.METRIC_CARD,
                            data_source="performance_summary",
                            position={"x": 0, "y": 0, "width": 12, "height": 3}
                        )
                    ]
                ),
                ReportSection(
                    section_id="trends",
                    title="Execution Trends",
                    description="Job execution patterns over time",
                    order=2,
                    visualizations=[
                        ReportVisualization(
                            visualization_id="job_trends",
                            title="Daily Job Execution Trends",
                            chart_type=VisualizationType.LINE_CHART,
                            data_source="job_trends",
                            position={"x": 0, "y": 0, "width": 12, "height": 6}
                        )
                    ]
                ),
                ReportSection(
                    section_id="spider_performance",
                    title="Spider Performance Analysis",
                    description="Detailed performance breakdown by spider",
                    order=3,
                    visualizations=[
                        ReportVisualization(
                            visualization_id="spider_comparison",
                            title="Spider Performance Comparison",
                            chart_type=VisualizationType.BAR_CHART,
                            data_source="spider_performance",
                            position={"x": 0, "y": 0, "width": 12, "height": 6}
                        )
                    ]
                )
            ],
            author="ScrapyDash",
            version="1.0"
        )
    
    async def _get_spider_analysis_template(self) -> ReportTemplate:
        """Get spider analysis report template"""
        from ..schemas.reporting import ReportSection, ReportVisualization, VisualizationType
        
        return ReportTemplate(
            template_id="spider_analysis",
            name="Spider Analysis Report",
            description="Detailed analysis of individual spider performance and behavior",
            report_type=ReportType.SPIDER_ANALYSIS,
            sections=[
                ReportSection(
                    section_id="spider_overview",
                    title="Spider Overview",
                    description="Summary of all spiders and their activity levels",
                    order=1,
                    visualizations=[
                        ReportVisualization(
                            visualization_id="spider_activity",
                            title="Spider Activity Distribution",
                            chart_type=VisualizationType.PIE_CHART,
                            data_source="spider_activity",
                            position={"x": 0, "y": 0, "width": 6, "height": 6}
                        ),
                        ReportVisualization(
                            visualization_id="spider_success_rates",
                            title="Spider Success Rates",
                            chart_type=VisualizationType.BAR_CHART,
                            data_source="spider_performance",
                            position={"x": 6, "y": 0, "width": 6, "height": 6}
                        )
                    ]
                )
            ],
            author="ScrapyDash",
            version="1.0"
        )
    
    async def _get_error_analysis_template(self) -> ReportTemplate:
        """Get error analysis report template"""
        from ..schemas.reporting import ReportSection, ReportVisualization, VisualizationType
        
        return ReportTemplate(
            template_id="error_analysis",
            name="Error Analysis Report",
            description="Comprehensive analysis of errors and failure patterns",
            report_type=ReportType.ERROR_ANALYSIS,
            sections=[
                ReportSection(
                    section_id="error_overview",
                    title="Error Overview",
                    description="Summary of errors and failure rates",
                    order=1,
                    visualizations=[
                        ReportVisualization(
                            visualization_id="error_distribution",
                            title="Error Type Distribution",
                            chart_type=VisualizationType.PIE_CHART,
                            data_source="error_distribution",
                            position={"x": 0, "y": 0, "width": 6, "height": 6}
                        ),
                        ReportVisualization(
                            visualization_id="error_trends",
                            title="Error Trends Over Time",
                            chart_type=VisualizationType.LINE_CHART,
                            data_source="error_trends",
                            position={"x": 6, "y": 0, "width": 6, "height": 6}
                        )
                    ]
                )
            ],
            author="ScrapyDash",
            version="1.0"
        )
    
    async def _get_trend_analysis_template(self) -> ReportTemplate:
        """Get trend analysis report template"""
        from ..schemas.reporting import ReportSection, ReportVisualization, VisualizationType
        
        return ReportTemplate(
            template_id="trend_analysis",
            name="Trend Analysis Report",
            description="Long-term trends and patterns in scraping operations",
            report_type=ReportType.TREND_ANALYSIS,
            sections=[
                ReportSection(
                    section_id="long_term_trends",
                    title="Long-term Trends",
                    description="Multi-week and monthly trend analysis",
                    order=1,
                    visualizations=[
                        ReportVisualization(
                            visualization_id="monthly_trends",
                            title="Monthly Execution Trends",
                            chart_type=VisualizationType.AREA_CHART,
                            data_source="monthly_trends",
                            position={"x": 0, "y": 0, "width": 12, "height": 6}
                        )
                    ]
                )
            ],
            author="ScrapyDash",
            version="1.0"
        )
    
    async def _update_execution_status(
        self, 
        execution_id: str, 
        status: ReportStatus, 
        metadata: Dict[str, Any]
    ):
        """Update report execution status"""
        execution_data = {
            "execution_id": execution_id,
            "status": status,
            "updated_at": datetime.now(),
            **metadata
        }
        
        self.execution_cache[execution_id] = execution_data
    
    async def get_execution_status(self, execution_id: str) -> Optional[Dict[str, Any]]:
        """Get report execution status"""
        return self.execution_cache.get(execution_id)


# Global service instance
report_generator = ReportGeneratorService()
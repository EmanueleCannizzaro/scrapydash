# coding: utf-8
"""
Enhanced Performance Monitoring Service (Phase 4 B2)

This module provides comprehensive performance monitoring capabilities including:
- Real-time resource consumption tracking
- Performance bottleneck detection
- Automated optimization recommendations
- Historical performance trending and forecasting
- Multi-dimensional performance analysis
"""

import asyncio
import psutil
import time
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from collections import defaultdict, deque
from enum import Enum
import logging

try:
    import logfire
    logger = logfire.get_logger(__name__)
    LOGFIRE_ENABLED = True
except Exception:
    import logging
    logger = logging.getLogger(__name__)
    LOGFIRE_ENABLED = False


class PerformanceLevel(Enum):
    """Performance level classifications"""
    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"
    CRITICAL = "critical"


class BottleneckType(Enum):
    """Types of performance bottlenecks"""
    CPU_BOUND = "cpu_bound"
    MEMORY_BOUND = "memory_bound"
    IO_BOUND = "io_bound"
    NETWORK_BOUND = "network_bound"
    DISK_BOUND = "disk_bound"
    CONCURRENCY_BOUND = "concurrency_bound"


@dataclass
class ResourceMetrics:
    """Resource consumption metrics"""
    timestamp: datetime
    cpu_percent: float
    memory_percent: float
    memory_mb: float
    disk_io_read_mb: float
    disk_io_write_mb: float
    network_io_sent_mb: float
    network_io_recv_mb: float
    active_connections: int
    process_count: int
    load_average: Tuple[float, float, float]  # 1min, 5min, 15min


@dataclass
class PerformanceBottleneck:
    """Performance bottleneck detection result"""
    type: BottleneckType
    severity: float  # 0.0 to 1.0
    description: str
    recommendations: List[str]
    affected_metrics: List[str]
    timestamp: datetime
    duration_seconds: Optional[float] = None


@dataclass
class OptimizationRecommendation:
    """Automated optimization recommendation"""
    category: str
    priority: int  # 1=highest, 5=lowest
    title: str
    description: str
    estimated_impact: str
    implementation_effort: str
    technical_details: Dict[str, Any]
    confidence_score: float  # 0.0 to 1.0


@dataclass
class PerformanceForecast:
    """Performance forecasting result"""
    metric_name: str
    current_value: float
    predicted_values: List[float]
    timestamps: List[datetime]
    trend_direction: str  # "increasing", "decreasing", "stable"
    confidence_interval: Tuple[float, float]
    seasonality_detected: bool


class PerformanceMonitor:
    """
    Enhanced Performance Monitoring Service

    Provides real-time performance monitoring, bottleneck detection,
    and automated optimization recommendations for ScrapyDash clusters.
    """

    def __init__(self,
                 sampling_interval: int = 10,
                 history_duration_hours: int = 168,  # 1 week
                 bottleneck_threshold: float = 0.8):
        """
        Initialize performance monitor

        Args:
            sampling_interval: Data collection interval in seconds
            history_duration_hours: How long to keep historical data
            bottleneck_threshold: Threshold for bottleneck detection (0.8 = 80%)
        """
        self.sampling_interval = sampling_interval
        self.history_duration = timedelta(hours=history_duration_hours)
        self.bottleneck_threshold = bottleneck_threshold

        # Historical data storage
        self.metrics_history: deque = deque(maxlen=int(history_duration_hours * 3600 / sampling_interval))
        self.bottleneck_history: List[PerformanceBottleneck] = []
        self.recommendation_cache: Dict[str, OptimizationRecommendation] = {}

        # Performance tracking
        self.current_metrics: Optional[ResourceMetrics] = None
        self.baseline_metrics: Optional[ResourceMetrics] = None
        self.performance_trends: Dict[str, List[float]] = defaultdict(list)

        # Monitoring state
        self.is_monitoring = False
        self.monitoring_task: Optional[asyncio.Task] = None

        # Bottleneck detection state
        self.bottleneck_detectors = {
            BottleneckType.CPU_BOUND: self._detect_cpu_bottleneck,
            BottleneckType.MEMORY_BOUND: self._detect_memory_bottleneck,
            BottleneckType.IO_BOUND: self._detect_io_bottleneck,
            BottleneckType.NETWORK_BOUND: self._detect_network_bottleneck,
            BottleneckType.DISK_BOUND: self._detect_disk_bottleneck,
            BottleneckType.CONCURRENCY_BOUND: self._detect_concurrency_bottleneck
        }

    async def start_monitoring(self) -> None:
        """Start the performance monitoring service"""
        if self.is_monitoring:
            logger.warning("Performance monitoring is already running")
            return

        self.is_monitoring = True
        self.monitoring_task = asyncio.create_task(self._monitoring_loop())

        if LOGFIRE_ENABLED:
            logfire.info("Performance monitoring started",
                        sampling_interval=self.sampling_interval)
        else:
            logger.info(f"Performance monitoring started with {self.sampling_interval}s interval")

    async def stop_monitoring(self) -> None:
        """Stop the performance monitoring service"""
        if not self.is_monitoring:
            return

        self.is_monitoring = False
        if self.monitoring_task:
            self.monitoring_task.cancel()
            try:
                await self.monitoring_task
            except asyncio.CancelledError:
                pass

        if LOGFIRE_ENABLED:
            logfire.info("Performance monitoring stopped")
        else:
            logger.info("Performance monitoring stopped")

    async def _monitoring_loop(self) -> None:
        """Main monitoring loop"""
        try:
            while self.is_monitoring:
                start_time = time.time()

                # Collect current metrics
                metrics = await self._collect_resource_metrics()
                self.current_metrics = metrics
                self.metrics_history.append(metrics)

                # Set baseline if not established
                if self.baseline_metrics is None and len(self.metrics_history) >= 10:
                    self.baseline_metrics = await self._calculate_baseline()

                # Detect bottlenecks
                bottlenecks = await self._detect_bottlenecks(metrics)
                self.bottleneck_history.extend(bottlenecks)

                # Update performance trends
                await self._update_performance_trends(metrics)

                # Clean old data
                await self._cleanup_old_data()

                # Wait for next sampling interval
                elapsed = time.time() - start_time
                sleep_time = max(0, self.sampling_interval - elapsed)
                await asyncio.sleep(sleep_time)

        except asyncio.CancelledError:
            raise
        except Exception as e:
            if LOGFIRE_ENABLED:
                logfire.error("Error in performance monitoring loop", error=str(e))
            else:
                logger.error(f"Error in performance monitoring loop: {e}")

    async def _collect_resource_metrics(self) -> ResourceMetrics:
        """Collect current system resource metrics"""
        try:
            # CPU metrics
            cpu_percent = psutil.cpu_percent(interval=1)

            # Memory metrics
            memory = psutil.virtual_memory()
            memory_percent = memory.percent
            memory_mb = memory.used / (1024 * 1024)

            # Disk I/O metrics
            disk_io = psutil.disk_io_counters()
            disk_read_mb = disk_io.read_bytes / (1024 * 1024) if disk_io else 0.0
            disk_write_mb = disk_io.write_bytes / (1024 * 1024) if disk_io else 0.0

            # Network I/O metrics
            network_io = psutil.net_io_counters()
            network_sent_mb = network_io.bytes_sent / (1024 * 1024) if network_io else 0.0
            network_recv_mb = network_io.bytes_recv / (1024 * 1024) if network_io else 0.0

            # Connection and process metrics
            active_connections = len(psutil.net_connections())
            process_count = len(psutil.pids())

            # Load average (Unix-like systems)
            try:
                load_avg = psutil.getloadavg()
            except (AttributeError, OSError):
                load_avg = (0.0, 0.0, 0.0)  # Windows fallback

            return ResourceMetrics(
                timestamp=datetime.utcnow(),
                cpu_percent=cpu_percent,
                memory_percent=memory_percent,
                memory_mb=memory_mb,
                disk_io_read_mb=disk_read_mb,
                disk_io_write_mb=disk_write_mb,
                network_io_sent_mb=network_sent_mb,
                network_io_recv_mb=network_recv_mb,
                active_connections=active_connections,
                process_count=process_count,
                load_average=load_avg
            )

        except Exception as e:
            if LOGFIRE_ENABLED:
                logfire.error("Failed to collect resource metrics", error=str(e))
            else:
                logger.error(f"Failed to collect resource metrics: {e}")

            # Return safe defaults
            return ResourceMetrics(
                timestamp=datetime.utcnow(),
                cpu_percent=0.0,
                memory_percent=0.0,
                memory_mb=0.0,
                disk_io_read_mb=0.0,
                disk_io_write_mb=0.0,
                network_io_sent_mb=0.0,
                network_io_recv_mb=0.0,
                active_connections=0,
                process_count=0,
                load_average=(0.0, 0.0, 0.0)
            )

    async def _calculate_baseline(self) -> ResourceMetrics:
        """Calculate baseline performance metrics from recent history"""
        if len(self.metrics_history) < 10:
            return self.metrics_history[-1] if self.metrics_history else None

        recent_metrics = list(self.metrics_history)[-60:]  # Last 60 samples

        # Calculate averages for baseline
        cpu_avg = np.mean([m.cpu_percent for m in recent_metrics])
        memory_avg = np.mean([m.memory_percent for m in recent_metrics])
        memory_mb_avg = np.mean([m.memory_mb for m in recent_metrics])
        disk_read_avg = np.mean([m.disk_io_read_mb for m in recent_metrics])
        disk_write_avg = np.mean([m.disk_io_write_mb for m in recent_metrics])
        network_sent_avg = np.mean([m.network_io_sent_mb for m in recent_metrics])
        network_recv_avg = np.mean([m.network_io_recv_mb for m in recent_metrics])
        connections_avg = np.mean([m.active_connections for m in recent_metrics])
        process_avg = np.mean([m.process_count for m in recent_metrics])
        load_avg = tuple(np.mean([m.load_average[i] for m in recent_metrics]) for i in range(3))

        return ResourceMetrics(
            timestamp=datetime.utcnow(),
            cpu_percent=cpu_avg,
            memory_percent=memory_avg,
            memory_mb=memory_mb_avg,
            disk_io_read_mb=disk_read_avg,
            disk_io_write_mb=disk_write_avg,
            network_io_sent_mb=network_sent_avg,
            network_io_recv_mb=network_recv_avg,
            active_connections=int(connections_avg),
            process_count=int(process_avg),
            load_average=load_avg
        )

    async def _detect_bottlenecks(self, metrics: ResourceMetrics) -> List[PerformanceBottleneck]:
        """Detect performance bottlenecks in current metrics"""
        bottlenecks = []

        for bottleneck_type, detector in self.bottleneck_detectors.items():
            try:
                bottleneck = await detector(metrics)
                if bottleneck:
                    bottlenecks.append(bottleneck)
            except Exception as e:
                if LOGFIRE_ENABLED:
                    logfire.error(f"Error detecting {bottleneck_type} bottleneck", error=str(e))
                else:
                    logger.error(f"Error detecting {bottleneck_type} bottleneck: {e}")

        return bottlenecks

    async def _detect_cpu_bottleneck(self, metrics: ResourceMetrics) -> Optional[PerformanceBottleneck]:
        """Detect CPU-bound bottlenecks"""
        if metrics.cpu_percent > self.bottleneck_threshold * 100:
            severity = min(1.0, metrics.cpu_percent / 100.0)

            recommendations = [
                "Consider reducing concurrent spider execution",
                "Optimize CPU-intensive parsing operations",
                "Review and optimize middleware processing",
                "Consider distributing load across more nodes"
            ]

            if severity > 0.95:
                recommendations.insert(0, "URGENT: CPU usage critical - consider immediate load reduction")

            return PerformanceBottleneck(
                type=BottleneckType.CPU_BOUND,
                severity=severity,
                description=f"High CPU usage detected: {metrics.cpu_percent:.1f}%",
                recommendations=recommendations,
                affected_metrics=["cpu_percent", "load_average"],
                timestamp=metrics.timestamp
            )
        return None

    async def _detect_memory_bottleneck(self, metrics: ResourceMetrics) -> Optional[PerformanceBottleneck]:
        """Detect memory-bound bottlenecks"""
        if metrics.memory_percent > self.bottleneck_threshold * 100:
            severity = min(1.0, metrics.memory_percent / 100.0)

            recommendations = [
                "Review memory usage in spider code",
                "Implement item pipeline memory optimization",
                "Consider reducing concurrent requests",
                "Check for memory leaks in custom components"
            ]

            if severity > 0.95:
                recommendations.insert(0, "CRITICAL: Memory usage near limit - risk of OOM crashes")

            return PerformanceBottleneck(
                type=BottleneckType.MEMORY_BOUND,
                severity=severity,
                description=f"High memory usage detected: {metrics.memory_percent:.1f}%",
                recommendations=recommendations,
                affected_metrics=["memory_percent", "memory_mb"],
                timestamp=metrics.timestamp
            )
        return None

    async def _detect_io_bottleneck(self, metrics: ResourceMetrics) -> Optional[PerformanceBottleneck]:
        """Detect I/O-bound bottlenecks"""
        # Calculate I/O rate if we have baseline
        if self.baseline_metrics:
            io_rate = (metrics.disk_io_read_mb + metrics.disk_io_write_mb) / self.sampling_interval
            baseline_io = (self.baseline_metrics.disk_io_read_mb + self.baseline_metrics.disk_io_write_mb) / self.sampling_interval

            if baseline_io > 0 and io_rate > baseline_io * 3:  # 3x baseline
                severity = min(1.0, io_rate / (baseline_io * 5))

                return PerformanceBottleneck(
                    type=BottleneckType.IO_BOUND,
                    severity=severity,
                    description=f"High disk I/O activity: {io_rate:.1f} MB/s",
                    recommendations=[
                        "Optimize data storage and retrieval patterns",
                        "Consider using faster storage (SSD)",
                        "Implement efficient item pipelines",
                        "Review file logging configuration"
                    ],
                    affected_metrics=["disk_io_read_mb", "disk_io_write_mb"],
                    timestamp=metrics.timestamp
                )
        return None

    async def _detect_network_bottleneck(self, metrics: ResourceMetrics) -> Optional[PerformanceBottleneck]:
        """Detect network-bound bottlenecks"""
        # Check network I/O patterns
        network_total = metrics.network_io_sent_mb + metrics.network_io_recv_mb

        if self.baseline_metrics:
            baseline_network = self.baseline_metrics.network_io_sent_mb + self.baseline_metrics.network_io_recv_mb
            network_rate = network_total / self.sampling_interval
            baseline_rate = baseline_network / self.sampling_interval if baseline_network > 0 else 1.0

            if network_rate > baseline_rate * 4:  # 4x baseline
                severity = min(1.0, network_rate / (baseline_rate * 6))

                return PerformanceBottleneck(
                    type=BottleneckType.NETWORK_BOUND,
                    severity=severity,
                    description=f"High network activity: {network_rate:.1f} MB/s",
                    recommendations=[
                        "Review download delay settings",
                        "Optimize request/response sizes",
                        "Consider request compression",
                        "Check for network connectivity issues"
                    ],
                    affected_metrics=["network_io_sent_mb", "network_io_recv_mb"],
                    timestamp=metrics.timestamp
                )
        return None

    async def _detect_disk_bottleneck(self, metrics: ResourceMetrics) -> Optional[PerformanceBottleneck]:
        """Detect disk-bound bottlenecks"""
        # This is similar to I/O bottleneck but focuses on disk-specific issues
        disk_write_rate = metrics.disk_io_write_mb / self.sampling_interval

        if disk_write_rate > 50:  # >50 MB/s write rate
            severity = min(1.0, disk_write_rate / 100)

            return PerformanceBottleneck(
                type=BottleneckType.DISK_BOUND,
                severity=severity,
                description=f"High disk write activity: {disk_write_rate:.1f} MB/s",
                recommendations=[
                    "Optimize logging output frequency",
                    "Review item storage patterns",
                    "Consider log rotation settings",
                    "Check disk space availability"
                ],
                affected_metrics=["disk_io_write_mb"],
                timestamp=metrics.timestamp
            )
        return None

    async def _detect_concurrency_bottleneck(self, metrics: ResourceMetrics) -> Optional[PerformanceBottleneck]:
        """Detect concurrency-related bottlenecks"""
        if metrics.active_connections > 1000:  # High connection count
            severity = min(1.0, metrics.active_connections / 2000)

            return PerformanceBottleneck(
                type=BottleneckType.CONCURRENCY_BOUND,
                severity=severity,
                description=f"High connection count: {metrics.active_connections}",
                recommendations=[
                    "Review CONCURRENT_REQUESTS settings",
                    "Optimize connection pooling",
                    "Check for connection leaks",
                    "Consider request throttling"
                ],
                affected_metrics=["active_connections"],
                timestamp=metrics.timestamp
            )
        return None

    async def _update_performance_trends(self, metrics: ResourceMetrics) -> None:
        """Update performance trend data"""
        trend_metrics = {
            'cpu_percent': metrics.cpu_percent,
            'memory_percent': metrics.memory_percent,
            'disk_io_total': metrics.disk_io_read_mb + metrics.disk_io_write_mb,
            'network_io_total': metrics.network_io_sent_mb + metrics.network_io_recv_mb,
            'active_connections': metrics.active_connections,
            'load_average_1m': metrics.load_average[0]
        }

        for metric_name, value in trend_metrics.items():
            self.performance_trends[metric_name].append(value)

            # Keep only recent data for trending (last 1000 points)
            if len(self.performance_trends[metric_name]) > 1000:
                self.performance_trends[metric_name] = self.performance_trends[metric_name][-1000:]

    async def _cleanup_old_data(self) -> None:
        """Clean up old performance data"""
        cutoff_time = datetime.utcnow() - self.history_duration

        # Clean bottleneck history
        self.bottleneck_history = [
            b for b in self.bottleneck_history
            if b.timestamp > cutoff_time
        ]

    async def get_current_performance_status(self) -> Dict[str, Any]:
        """Get current performance status summary"""
        if not self.current_metrics:
            return {"status": "no_data", "message": "Performance monitoring not started"}

        # Determine overall performance level
        performance_level = self._calculate_performance_level(self.current_metrics)

        # Get active bottlenecks
        active_bottlenecks = [
            b for b in self.bottleneck_history
            if b.timestamp > datetime.utcnow() - timedelta(minutes=5)
        ]

        return {
            "status": "active",
            "performance_level": performance_level.value,
            "current_metrics": {
                "cpu_percent": self.current_metrics.cpu_percent,
                "memory_percent": self.current_metrics.memory_percent,
                "memory_mb": self.current_metrics.memory_mb,
                "active_connections": self.current_metrics.active_connections,
                "load_average": self.current_metrics.load_average,
                "timestamp": self.current_metrics.timestamp.isoformat()
            },
            "active_bottlenecks": len(active_bottlenecks),
            "bottleneck_types": list(set(b.type.value for b in active_bottlenecks)),
            "monitoring_duration": len(self.metrics_history) * self.sampling_interval,
            "baseline_established": self.baseline_metrics is not None
        }

    def _calculate_performance_level(self, metrics: ResourceMetrics) -> PerformanceLevel:
        """Calculate overall performance level based on metrics"""
        # Weight different metrics for overall score
        cpu_score = max(0, 100 - metrics.cpu_percent) / 100
        memory_score = max(0, 100 - metrics.memory_percent) / 100
        load_score = max(0, 1 - metrics.load_average[0] / 4) if metrics.load_average[0] > 0 else 1.0

        # Weighted average
        overall_score = (cpu_score * 0.4 + memory_score * 0.4 + load_score * 0.2)

        if overall_score >= 0.9:
            return PerformanceLevel.EXCELLENT
        elif overall_score >= 0.7:
            return PerformanceLevel.GOOD
        elif overall_score >= 0.5:
            return PerformanceLevel.FAIR
        elif overall_score >= 0.3:
            return PerformanceLevel.POOR
        else:
            return PerformanceLevel.CRITICAL

    async def generate_optimization_recommendations(self) -> List[OptimizationRecommendation]:
        """Generate automated optimization recommendations"""
        recommendations = []

        # Analyze recent bottlenecks
        recent_bottlenecks = [
            b for b in self.bottleneck_history
            if b.timestamp > datetime.utcnow() - timedelta(hours=1)
        ]

        if not recent_bottlenecks:
            return recommendations

        # Group bottlenecks by type
        bottleneck_counts = defaultdict(int)
        for bottleneck in recent_bottlenecks:
            bottleneck_counts[bottleneck.type] += 1

        # Generate recommendations based on most frequent bottlenecks
        for bottleneck_type, count in sorted(bottleneck_counts.items(), key=lambda x: x[1], reverse=True):
            if bottleneck_type == BottleneckType.CPU_BOUND:
                recommendations.append(OptimizationRecommendation(
                    category="CPU Optimization",
                    priority=1,
                    title="Optimize CPU-intensive operations",
                    description="CPU bottlenecks detected multiple times in the last hour",
                    estimated_impact="15-30% performance improvement",
                    implementation_effort="Medium",
                    technical_details={
                        "concurrent_requests": "Reduce CONCURRENT_REQUESTS setting",
                        "middleware": "Review middleware processing overhead",
                        "parsing": "Optimize data parsing operations"
                    },
                    confidence_score=0.85
                ))

            elif bottleneck_type == BottleneckType.MEMORY_BOUND:
                recommendations.append(OptimizationRecommendation(
                    category="Memory Optimization",
                    priority=1,
                    title="Reduce memory consumption",
                    description="Memory bottlenecks detected - risk of crashes",
                    estimated_impact="20-40% memory reduction",
                    implementation_effort="High",
                    technical_details={
                        "item_pipelines": "Implement streaming item pipelines",
                        "request_queue": "Optimize request queue size",
                        "memory_leaks": "Check for memory leaks in custom code"
                    },
                    confidence_score=0.90
                ))

        return recommendations[:5]  # Return top 5 recommendations

    async def get_performance_forecast(self, metric_name: str, hours_ahead: int = 24) -> Optional[PerformanceForecast]:
        """Generate performance forecast for a specific metric"""
        if metric_name not in self.performance_trends:
            return None

        values = self.performance_trends[metric_name]
        if len(values) < 20:  # Need minimum data for forecasting
            return None

        try:
            # Simple linear trend forecasting
            x = np.arange(len(values))
            y = np.array(values)

            # Fit linear trend
            z = np.polyfit(x, y, 1)
            trend_slope = z[0]

            # Generate forecast
            forecast_points = int(hours_ahead * 3600 / self.sampling_interval)
            future_x = np.arange(len(values), len(values) + forecast_points)
            predicted_values = np.polyval(z, future_x)

            # Generate timestamps
            base_time = datetime.utcnow()
            timestamps = [
                base_time + timedelta(seconds=i * self.sampling_interval)
                for i in range(forecast_points)
            ]

            # Determine trend direction
            if abs(trend_slope) < 0.01:
                trend_direction = "stable"
            elif trend_slope > 0:
                trend_direction = "increasing"
            else:
                trend_direction = "decreasing"

            # Calculate confidence interval (simple approach)
            std_dev = np.std(y)
            confidence_lower = predicted_values - 1.96 * std_dev
            confidence_upper = predicted_values + 1.96 * std_dev

            return PerformanceForecast(
                metric_name=metric_name,
                current_value=values[-1],
                predicted_values=predicted_values.tolist(),
                timestamps=timestamps,
                trend_direction=trend_direction,
                confidence_interval=(confidence_lower.mean(), confidence_upper.mean()),
                seasonality_detected=False  # Simple implementation
            )

        except Exception as e:
            if LOGFIRE_ENABLED:
                logfire.error(f"Error generating forecast for {metric_name}", error=str(e))
            else:
                logger.error(f"Error generating forecast for {metric_name}: {e}")
            return None

    async def get_performance_summary(self) -> Dict[str, Any]:
        """Get comprehensive performance summary"""
        current_status = await self.get_current_performance_status()
        recommendations = await self.generate_optimization_recommendations()

        # Get recent bottleneck summary
        recent_bottlenecks = [
            b for b in self.bottleneck_history
            if b.timestamp > datetime.utcnow() - timedelta(hours=24)
        ]

        bottleneck_summary = {
            "total_bottlenecks_24h": len(recent_bottlenecks),
            "bottleneck_types": {},
            "most_severe": None
        }

        for bottleneck in recent_bottlenecks:
            bottleneck_summary["bottleneck_types"][bottleneck.type.value] = bottleneck_summary["bottleneck_types"].get(bottleneck.type.value, 0) + 1

        if recent_bottlenecks:
            most_severe = max(recent_bottlenecks, key=lambda b: b.severity)
            bottleneck_summary["most_severe"] = {
                "type": most_severe.type.value,
                "severity": most_severe.severity,
                "description": most_severe.description
            }

        return {
            "current_status": current_status,
            "recommendations": [
                {
                    "category": r.category,
                    "priority": r.priority,
                    "title": r.title,
                    "description": r.description,
                    "estimated_impact": r.estimated_impact,
                    "confidence_score": r.confidence_score
                }
                for r in recommendations
            ],
            "bottleneck_summary": bottleneck_summary,
            "monitoring_info": {
                "sampling_interval": self.sampling_interval,
                "history_size": len(self.metrics_history),
                "baseline_established": self.baseline_metrics is not None,
                "monitoring_active": self.is_monitoring
            }
        }


# Global performance monitor instance
performance_monitor = PerformanceMonitor(
    sampling_interval=10,  # 10 seconds
    history_duration_hours=168,  # 1 week
    bottleneck_threshold=0.8  # 80%
)
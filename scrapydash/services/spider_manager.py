# coding: utf-8
"""
Advanced spider management service for discovery, analysis, and operations
"""

import asyncio
import logging
import os
import ast
import inspect
import importlib.util
import hashlib
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timedelta
from pathlib import Path
import aiofiles
import aiohttp
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, func, desc, asc

from ..database import SessionLocal
from ..models_fastapi import Project, JobInstance, JobExecution, SpiderInstance
from ..default_settings import SCRAPY_PROJECTS_DIR, SCRAPYD_SERVERS
from ..schemas.spider_management import (
    SpiderProfile, SpiderMetrics, SpiderConfiguration, SpiderTemplate,
    SpiderSearchFilter, SpiderSearchResult, SpiderBatchOperation, SpiderBatchResult,
    SpiderDeployment, SpiderComparisonReport, SpiderStatus, SpiderCategory, SpiderComplexity
)

logger = logging.getLogger(__name__)


class SpiderDiscoveryEngine:
    """Engine for discovering and analyzing spiders from project directories"""
    
    def __init__(self, projects_dir: str = None):
        self.projects_dir = projects_dir or SCRAPY_PROJECTS_DIR
        self.spider_cache = {}
        self.last_scan = None
        
    async def discover_all_spiders(self, force_refresh: bool = False) -> List[SpiderProfile]:
        """Discover all spiders across all projects"""
        if not force_refresh and self.last_scan and (datetime.now() - self.last_scan).seconds < 300:
            return list(self.spider_cache.values())
        
        logger.info("Starting comprehensive spider discovery scan")
        discovered_spiders = []
        
        try:
            projects_path = Path(self.projects_dir)
            if not projects_path.exists():
                logger.warning(f"Projects directory does not exist: {self.projects_dir}")
                return []
            
            # Scan each project directory
            for project_dir in projects_path.iterdir():
                if not project_dir.is_dir() or project_dir.name.startswith('.'):
                    continue
                
                project_spiders = await self._discover_project_spiders(project_dir)
                discovered_spiders.extend(project_spiders)
            
            # Update cache
            self.spider_cache = {spider.spider_name: spider for spider in discovered_spiders}
            self.last_scan = datetime.now()
            
            logger.info(f"Discovered {len(discovered_spiders)} spiders across {len(list(projects_path.iterdir()))} projects")
            return discovered_spiders
            
        except Exception as e:
            logger.error(f"Error during spider discovery: {e}")
            return []
    
    async def _discover_project_spiders(self, project_dir: Path) -> List[SpiderProfile]:
        """Discover spiders within a specific project directory"""
        spiders = []
        project_name = project_dir.name
        
        # Look for spiders directory
        spiders_dir = project_dir / "spiders" / project_name / "spiders"
        if not spiders_dir.exists():
            spiders_dir = project_dir / "spiders"
        
        if not spiders_dir.exists():
            logger.debug(f"No spiders directory found in {project_dir}")
            return []
        
        # Scan spider files
        for spider_file in spiders_dir.glob("*.py"):
            if spider_file.name.startswith("__"):
                continue
            
            try:
                spider_profile = await self._analyze_spider_file(spider_file, project_name)
                if spider_profile:
                    spiders.append(spider_profile)
            except Exception as e:
                logger.warning(f"Error analyzing spider file {spider_file}: {e}")
        
        return spiders
    
    async def _analyze_spider_file(self, spider_file: Path, project_name: str) -> Optional[SpiderProfile]:
        """Analyze a spider file and extract spider information"""
        try:
            async with aiofiles.open(spider_file, 'r', encoding='utf-8') as f:
                content = await f.read()
            
            # Parse AST to extract spider information
            tree = ast.parse(content)
            spider_info = self._extract_spider_info(tree, content)
            
            if not spider_info:
                return None
            
            # Get file metadata
            stat = spider_file.stat()
            
            # Create spider profile
            spider_profile = SpiderProfile(
                spider_name=spider_info.get('name', spider_file.stem),
                project_name=project_name,
                project_id=await self._get_project_id(project_name),
                description=spider_info.get('description'),
                author=spider_info.get('author'),
                version=spider_info.get('version', '1.0'),
                tags=spider_info.get('tags', []),
                category=self._classify_spider(spider_info, content),
                complexity=self._assess_complexity(content, spider_info),
                file_path=str(spider_file),
                file_size=stat.st_size,
                last_modified=datetime.fromtimestamp(stat.st_mtime),
                dependencies=spider_info.get('dependencies', []),
                configuration=await self._extract_configuration(spider_info, content)
            )
            
            return spider_profile
            
        except Exception as e:
            logger.error(f"Error analyzing spider file {spider_file}: {e}")
            return None
    
    def _extract_spider_info(self, tree: ast.AST, content: str) -> Dict[str, Any]:
        """Extract spider information from AST"""
        spider_info = {}
        
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                # Check if this is a spider class
                for base in node.bases:
                    if isinstance(base, ast.Name) and 'spider' in base.id.lower():
                        spider_info['name'] = self._get_spider_name(node)
                        spider_info['description'] = ast.get_docstring(node)
                        
                        # Extract class attributes
                        for child in node.body:
                            if isinstance(child, ast.Assign):
                                for target in child.targets:
                                    if isinstance(target, ast.Name):
                                        attr_name = target.id
                                        if attr_name in ['allowed_domains', 'start_urls']:
                                            spider_info[attr_name] = self._extract_list_value(child.value)
                                        elif attr_name == 'custom_settings':
                                            spider_info[attr_name] = self._extract_dict_value(child.value)
                        break
        
        # Extract additional metadata from comments and docstrings
        spider_info.update(self._extract_metadata_from_content(content))
        
        return spider_info
    
    def _get_spider_name(self, class_node: ast.ClassDef) -> str:
        """Extract spider name from class definition"""
        for node in class_node.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == 'name':
                        if isinstance(node.value, ast.Constant):
                            return node.value.value
        
        # Fallback to class name
        return class_node.name.lower().replace('spider', '')
    
    def _extract_list_value(self, node: ast.AST) -> List[str]:
        """Extract list values from AST node"""
        if isinstance(node, ast.List):
            values = []
            for elt in node.elts:
                if isinstance(elt, ast.Constant):
                    values.append(str(elt.value))
            return values
        return []
    
    def _extract_dict_value(self, node: ast.AST) -> Dict[str, Any]:
        """Extract dictionary values from AST node"""
        if isinstance(node, ast.Dict):
            result = {}
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and isinstance(value, ast.Constant):
                    result[str(key.value)] = value.value
            return result
        return {}
    
    def _extract_metadata_from_content(self, content: str) -> Dict[str, Any]:
        """Extract metadata from comments and docstrings"""
        metadata = {}
        lines = content.split('\n')
        
        for line in lines:
            line = line.strip()
            if line.startswith('#'):
                # Extract author information
                if '@author:' in line.lower():
                    metadata['author'] = line.split(':', 1)[1].strip()
                elif '@version:' in line.lower():
                    metadata['version'] = line.split(':', 1)[1].strip()
                elif '@tags:' in line.lower():
                    tags = line.split(':', 1)[1].strip()
                    metadata['tags'] = [tag.strip() for tag in tags.split(',')]
        
        return metadata
    
    def _classify_spider(self, spider_info: Dict[str, Any], content: str) -> Optional[SpiderCategory]:
        """Classify spider based on content analysis"""
        content_lower = content.lower()
        
        # Classification patterns
        if any(term in content_lower for term in ['product', 'price', 'shop', 'cart', 'buy']):
            return SpiderCategory.E_COMMERCE
        elif any(term in content_lower for term in ['article', 'news', 'headline', 'journalist']):
            return SpiderCategory.NEWS
        elif any(term in content_lower for term in ['job', 'career', 'salary', 'position']):
            return SpiderCategory.JOB_LISTINGS
        elif any(term in content_lower for term in ['house', 'property', 'rent', 'real estate']):
            return SpiderCategory.REAL_ESTATE
        elif any(term in content_lower for term in ['api', 'json', 'rest']):
            return SpiderCategory.API_SCRAPER
        elif any(term in content_lower for term in ['monitor', 'check', 'status']):
            return SpiderCategory.MONITORING
        else:
            return SpiderCategory.OTHER
    
    def _assess_complexity(self, content: str, spider_info: Dict[str, Any]) -> SpiderComplexity:
        """Assess spider complexity based on code analysis"""
        lines = len(content.split('\n'))
        
        # Count complex patterns
        complexity_indicators = 0
        if 'FormRequest' in content:
            complexity_indicators += 1
        if 'splash' in content.lower():
            complexity_indicators += 1
        if 'selenium' in content.lower():
            complexity_indicators += 1
        if 'middleware' in content.lower():
            complexity_indicators += 1
        if 'pipeline' in content.lower():
            complexity_indicators += 1
        if len(spider_info.get('custom_settings', {})) > 5:
            complexity_indicators += 1
        
        if lines > 500 or complexity_indicators > 3:
            return SpiderComplexity.ENTERPRISE
        elif lines > 200 or complexity_indicators > 2:
            return SpiderComplexity.COMPLEX
        elif lines > 100 or complexity_indicators > 1:
            return SpiderComplexity.MODERATE
        else:
            return SpiderComplexity.SIMPLE
    
    async def _extract_configuration(self, spider_info: Dict[str, Any], content: str) -> SpiderConfiguration:
        """Extract spider configuration from spider info"""
        return SpiderConfiguration(
            spider_name=spider_info.get('name', ''),
            project_id=await self._get_project_id(spider_info.get('project_name', '')),
            allowed_domains=spider_info.get('allowed_domains', []),
            start_urls=spider_info.get('start_urls', []),
            custom_settings=spider_info.get('custom_settings', {})
        )
    
    async def _get_project_id(self, project_name: str) -> int:
        """Get project ID from database"""
        try:
            db = SessionLocal()
            try:
                project = db.query(Project).filter(Project.name == project_name).first()
                if project:
                    return project.id
                else:
                    # Create new project if not exists
                    new_project = Project(name=project_name, description=f"Auto-discovered project: {project_name}")
                    db.add(new_project)
                    db.commit()
                    return new_project.id
            finally:
                db.close()
        except Exception as e:
            logger.error(f"Error getting project ID for {project_name}: {e}")
            return 1  # Default project ID


class SpiderMetricsCalculator:
    """Service for calculating spider performance metrics"""
    
    async def calculate_spider_metrics(self, spider_name: str, project_id: int, 
                                     period_days: int = 30) -> SpiderMetrics:
        """Calculate comprehensive spider metrics"""
        try:
            db = SessionLocal()
            try:
                # Get spider instance
                spider_instance = db.query(SpiderInstance).filter(
                    and_(
                        SpiderInstance.spider_name == spider_name,
                        SpiderInstance.project_id == project_id
                    )
                ).first()
                
                if not spider_instance:
                    return self._create_empty_metrics(spider_name, project_id)
                
                # Calculate metrics from job executions
                cutoff_date = datetime.now() - timedelta(days=period_days)
                
                executions = db.query(JobExecution).join(JobInstance).filter(
                    and_(
                        JobInstance.spider_instance_id == spider_instance.id,
                        JobExecution.created_at >= cutoff_date
                    )
                ).all()
                
                return await self._calculate_metrics_from_executions(
                    executions, spider_name, project_id
                )
                
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Error calculating metrics for spider {spider_name}: {e}")
            return self._create_empty_metrics(spider_name, project_id)
    
    async def _calculate_metrics_from_executions(self, executions: List[JobExecution], 
                                               spider_name: str, project_id: int) -> SpiderMetrics:
        """Calculate metrics from job execution data"""
        if not executions:
            return self._create_empty_metrics(spider_name, project_id)
        
        total_runs = len(executions)
        successful_runs = len([e for e in executions if e.status == 'finished'])
        failed_runs = total_runs - successful_runs
        
        # Calculate averages
        runtimes = []
        memory_usage = []
        cpu_usage = []
        pages_per_minute = []
        items_per_minute = []
        
        for execution in executions:
            if execution.finished_at and execution.started_at:
                runtime = (execution.finished_at - execution.started_at).total_seconds()
                runtimes.append(runtime)
                
                # Calculate rates
                if runtime > 0:
                    if execution.pages_scraped:
                        pages_per_minute.append((execution.pages_scraped / runtime) * 60)
                    if execution.items_parsed:
                        items_per_minute.append((execution.items_parsed / runtime) * 60)
            
            if execution.memory_usage_mb:
                memory_usage.append(execution.memory_usage_mb)
            if execution.cpu_usage_percent:
                cpu_usage.append(execution.cpu_usage_percent)
        
        # Performance trend analysis
        recent_executions = executions[-10:] if len(executions) >= 10 else executions
        trend = self._analyze_performance_trend(recent_executions)
        
        # Health score calculation
        health_score = self._calculate_health_score(executions, successful_runs, total_runs)
        
        # Last run information
        last_execution = max(executions, key=lambda e: e.created_at)
        
        return SpiderMetrics(
            spider_name=spider_name,
            project_id=project_id,
            total_runs=total_runs,
            successful_runs=successful_runs,
            failed_runs=failed_runs,
            avg_runtime_seconds=sum(runtimes) / len(runtimes) if runtimes else 0.0,
            avg_pages_per_minute=sum(pages_per_minute) / len(pages_per_minute) if pages_per_minute else 0.0,
            avg_items_per_minute=sum(items_per_minute) / len(items_per_minute) if items_per_minute else 0.0,
            avg_memory_usage_mb=sum(memory_usage) / len(memory_usage) if memory_usage else 0.0,
            avg_cpu_usage_percent=sum(cpu_usage) / len(cpu_usage) if cpu_usage else 0.0,
            success_rate=successful_runs / total_runs if total_runs > 0 else 0.0,
            error_rate=failed_runs / total_runs if total_runs > 0 else 0.0,
            data_quality_score=self._calculate_data_quality_score(executions),
            last_run_at=last_execution.created_at,
            last_run_duration=((last_execution.finished_at - last_execution.started_at).total_seconds() 
                             if last_execution.finished_at and last_execution.started_at else None),
            last_run_items=last_execution.items_parsed,
            performance_trend=trend,
            health_score=health_score,
            issues=self._identify_issues(executions, health_score)
        )
    
    def _create_empty_metrics(self, spider_name: str, project_id: int) -> SpiderMetrics:
        """Create empty metrics for spiders with no execution data"""
        return SpiderMetrics(
            spider_name=spider_name,
            project_id=project_id,
            health_score=100.0,
            performance_trend="stable"
        )
    
    def _analyze_performance_trend(self, recent_executions: List[JobExecution]) -> str:
        """Analyze performance trend from recent executions"""
        if len(recent_executions) < 3:
            return "stable"
        
        # Calculate success rate trend
        mid_point = len(recent_executions) // 2
        earlier_success = len([e for e in recent_executions[:mid_point] if e.status == 'finished'])
        later_success = len([e for e in recent_executions[mid_point:] if e.status == 'finished'])
        
        earlier_rate = earlier_success / mid_point
        later_rate = later_success / (len(recent_executions) - mid_point)
        
        if later_rate > earlier_rate + 0.1:
            return "improving"
        elif later_rate < earlier_rate - 0.1:
            return "declining"
        else:
            return "stable"
    
    def _calculate_health_score(self, executions: List[JobExecution], 
                              successful_runs: int, total_runs: int) -> float:
        """Calculate overall health score"""
        if total_runs == 0:
            return 100.0
        
        base_score = 100.0
        
        # Success rate component (40% weight)
        success_rate = successful_runs / total_runs
        base_score = base_score * (0.6 + 0.4 * success_rate)
        
        # Recent performance component (30% weight)
        recent_executions = executions[-5:] if len(executions) >= 5 else executions
        recent_success = len([e for e in recent_executions if e.status == 'finished'])
        recent_rate = recent_success / len(recent_executions) if recent_executions else 1.0
        base_score = base_score * (0.7 + 0.3 * recent_rate)
        
        # Error frequency component (30% weight)
        error_frequency = self._calculate_error_frequency(executions)
        base_score = base_score * (1.0 - error_frequency * 0.3)
        
        return max(0.0, min(100.0, base_score))
    
    def _calculate_data_quality_score(self, executions: List[JobExecution]) -> float:
        """Calculate data quality score based on execution results"""
        if not executions:
            return 0.0
        
        total_score = 0.0
        scored_executions = 0
        
        for execution in executions:
            if execution.items_parsed is not None and execution.pages_scraped is not None:
                if execution.pages_scraped > 0:
                    extraction_rate = execution.items_parsed / execution.pages_scraped
                    # Score based on extraction efficiency (items per page)
                    score = min(100.0, extraction_rate * 50)  # Assume 2 items per page is good
                    total_score += score
                    scored_executions += 1
        
        return total_score / scored_executions if scored_executions > 0 else 50.0
    
    def _calculate_error_frequency(self, executions: List[JobExecution]) -> float:
        """Calculate error frequency (0.0 to 1.0)"""
        if not executions:
            return 0.0
        
        # Count executions with significant errors
        error_count = 0
        for execution in executions:
            if execution.status in ['failed', 'cancelled'] or execution.log_entries:
                # Check for critical errors in logs
                if execution.log_entries:
                    for log_entry in execution.log_entries:
                        if log_entry.level in ['ERROR', 'CRITICAL']:
                            error_count += 1
                            break
                elif execution.status in ['failed', 'cancelled']:
                    error_count += 1
        
        return error_count / len(executions)
    
    def _identify_issues(self, executions: List[JobExecution], health_score: float) -> List[str]:
        """Identify specific issues with the spider"""
        issues = []
        
        if health_score < 70:
            issues.append("Low health score indicates performance problems")
        
        if executions:
            recent_failures = len([e for e in executions[-5:] if e.status == 'failed'])
            if recent_failures > 2:
                issues.append("Multiple recent failures detected")
            
            # Check for long runtimes
            avg_runtime = sum((e.finished_at - e.started_at).total_seconds() 
                            for e in executions 
                            if e.finished_at and e.started_at) / len(executions)
            
            if avg_runtime > 3600:  # More than 1 hour
                issues.append("Long average runtime may indicate inefficiency")
            
            # Check for low data extraction
            avg_items = sum(e.items_parsed or 0 for e in executions) / len(executions)
            if avg_items < 10:
                issues.append("Low item extraction rate")
        
        return issues


class SpiderManagementService:
    """Main service for advanced spider management operations"""
    
    def __init__(self):
        self.discovery_engine = SpiderDiscoveryEngine()
        self.metrics_calculator = SpiderMetricsCalculator()
        self.spider_templates = {}
    
    async def search_spiders(self, search_filter: SpiderSearchFilter) -> SpiderSearchResult:
        """Advanced spider search with filtering"""
        import time
        start_time = time.time()
        
        try:
            # Get all spiders (with caching)
            all_spiders = await self.discovery_engine.discover_all_spiders()
            
            # Apply filters
            filtered_spiders = await self._apply_search_filters(all_spiders, search_filter)
            
            # Apply sorting
            sorted_spiders = self._apply_sorting(filtered_spiders, search_filter.sort_by, search_filter.sort_order)
            
            # Apply pagination
            total = len(sorted_spiders)
            start_idx = (search_filter.page - 1) * search_filter.page_size
            end_idx = start_idx + search_filter.page_size
            paginated_spiders = sorted_spiders[start_idx:end_idx]
            
            # Enrich with metrics
            for spider in paginated_spiders:
                spider.metrics = await self.metrics_calculator.calculate_spider_metrics(
                    spider.spider_name, spider.project_id
                )
            
            search_duration = (time.time() - start_time) * 1000
            
            return SpiderSearchResult(
                spiders=paginated_spiders,
                total=total,
                page=search_filter.page,
                page_size=search_filter.page_size,
                total_pages=(total + search_filter.page_size - 1) // search_filter.page_size,
                search_duration_ms=search_duration,
                filters_applied=search_filter.dict(exclude_none=True)
            )
            
        except Exception as e:
            logger.error(f"Error in spider search: {e}")
            return SpiderSearchResult(
                spiders=[],
                total=0,
                page=search_filter.page,
                page_size=search_filter.page_size,
                total_pages=0,
                search_duration_ms=0,
                filters_applied={}
            )
    
    async def _apply_search_filters(self, spiders: List[SpiderProfile], 
                                  search_filter: SpiderSearchFilter) -> List[SpiderProfile]:
        """Apply search filters to spider list"""
        filtered = spiders
        
        # Text search
        if search_filter.search_query:
            query_lower = search_filter.search_query.lower()
            filtered = [
                spider for spider in filtered
                if any(
                    query_lower in str(getattr(spider, field, '')).lower()
                    for field in search_filter.search_fields
                )
            ]
        
        # Project filter
        if search_filter.project_ids:
            filtered = [spider for spider in filtered if spider.project_id in search_filter.project_ids]
        
        # Status filter
        if search_filter.statuses:
            filtered = [spider for spider in filtered if spider.status in search_filter.statuses]
        
        # Category filter
        if search_filter.categories:
            filtered = [spider for spider in filtered if spider.category in search_filter.categories]
        
        # Complexity filter
        if search_filter.complexity_levels:
            filtered = [spider for spider in filtered if spider.complexity in search_filter.complexity_levels]
        
        # Tags filter
        if search_filter.tags:
            filtered = [
                spider for spider in filtered
                if any(tag in spider.tags for tag in search_filter.tags)
            ]
        
        # Author filter
        if search_filter.authors:
            filtered = [spider for spider in filtered if spider.author in search_filter.authors]
        
        # Date filters
        if search_filter.created_after:
            filtered = [spider for spider in filtered 
                       if spider.last_modified and spider.last_modified >= search_filter.created_after]
        
        if search_filter.created_before:
            filtered = [spider for spider in filtered 
                       if spider.last_modified and spider.last_modified <= search_filter.created_before]
        
        # Deployment filter
        if search_filter.is_deployed is not None:
            filtered = [spider for spider in filtered if spider.is_deployed == search_filter.is_deployed]
        
        return filtered
    
    def _apply_sorting(self, spiders: List[SpiderProfile], sort_by: str, sort_order: str) -> List[SpiderProfile]:
        """Apply sorting to spider list"""
        reverse = sort_order.lower() == 'desc'
        
        try:
            if sort_by == 'name':
                return sorted(spiders, key=lambda s: s.spider_name.lower(), reverse=reverse)
            elif sort_by == 'project':
                return sorted(spiders, key=lambda s: s.project_name.lower(), reverse=reverse)
            elif sort_by == 'last_modified':
                return sorted(spiders, key=lambda s: s.last_modified or datetime.min, reverse=reverse)
            elif sort_by == 'complexity':
                complexity_order = {
                    SpiderComplexity.SIMPLE: 1,
                    SpiderComplexity.MODERATE: 2,
                    SpiderComplexity.COMPLEX: 3,
                    SpiderComplexity.ENTERPRISE: 4
                }
                return sorted(spiders, key=lambda s: complexity_order.get(s.complexity, 0), reverse=reverse)
            else:
                return spiders
        except Exception as e:
            logger.warning(f"Error sorting spiders: {e}")
            return spiders
    
    async def get_spider_profile(self, spider_name: str, project_id: int) -> Optional[SpiderProfile]:
        """Get detailed spider profile with metrics"""
        try:
            # Get spider from discovery cache
            all_spiders = await self.discovery_engine.discover_all_spiders()
            spider = next((s for s in all_spiders 
                          if s.spider_name == spider_name and s.project_id == project_id), None)
            
            if spider:
                # Enrich with detailed metrics
                spider.metrics = await self.metrics_calculator.calculate_spider_metrics(
                    spider_name, project_id
                )
                
                # Check deployment status
                spider.is_deployed = await self._check_deployment_status(spider_name, project_id)
                if spider.is_deployed:
                    spider.deployment_nodes = await self._get_deployment_nodes(spider_name)
            
            return spider
            
        except Exception as e:
            logger.error(f"Error getting spider profile for {spider_name}: {e}")
            return None
    
    async def _check_deployment_status(self, spider_name: str, project_id: int) -> bool:
        """Check if spider is deployed to any Scrapyd nodes"""
        try:
            # Get project name
            db = SessionLocal()
            try:
                project = db.query(Project).filter(Project.id == project_id).first()
                if not project:
                    return False
                project_name = project.name
            finally:
                db.close()
            
            # Check each Scrapyd server
            scrapyd_servers = SCRAPYD_SERVERS if isinstance(SCRAPYD_SERVERS, list) else ["127.0.0.1:6800"]
            
            for server in scrapyd_servers:
                try:
                    async with aiohttp.ClientSession() as session:
                        url = f"http://{server}/listspiders.json?project={project_name}"
                        async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as response:
                            if response.status == 200:
                                data = await response.json()
                                if spider_name in data.get('spiders', []):
                                    return True
                except Exception:
                    continue
            
            return False
            
        except Exception as e:
            logger.error(f"Error checking deployment status for {spider_name}: {e}")
            return False
    
    async def _get_deployment_nodes(self, spider_name: str) -> List[str]:
        """Get list of nodes where spider is deployed"""
        deployed_nodes = []
        scrapyd_servers = SCRAPYD_SERVERS if isinstance(SCRAPYD_SERVERS, list) else ["127.0.0.1:6800"]
        
        for server in scrapyd_servers:
            try:
                async with aiohttp.ClientSession() as session:
                    url = f"http://{server}/listspiders.json"
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as response:
                        if response.status == 200:
                            data = await response.json()
                            if spider_name in data.get('spiders', []):
                                deployed_nodes.append(f"http://{server}")
            except Exception:
                continue
        
        return deployed_nodes


# Global spider management service instance
spider_manager = SpiderManagementService()
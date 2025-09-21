# coding: utf-8
"""
FastAPI SQLAlchemy models for ScrapyDash
Enhanced with ScrapeOps-inspired metrics and job scheduling capabilities
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean, Float, BigInteger
from sqlalchemy.orm import relationship
from datetime import datetime

from .database import Base

class Metadata(Base):
    __tablename__ = 'metadata'
    
    id = Column(Integer, primary_key=True, index=True)
    version = Column(String(50), nullable=False, unique=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<Metadata {self.version}>'

class Task(Base):
    __tablename__ = 'task'
    
    id = Column(Integer, primary_key=True, index=True)
    node = Column(Integer, nullable=False)
    project = Column(String(200), nullable=False)
    version = Column(String(200))
    spider = Column(String(200), nullable=False)
    jobid = Column(String(200))
    settings = Column(Text)
    selected_nodes = Column(Text)
    create_time = Column(DateTime, default=datetime.utcnow)
    update_time = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    results = relationship("TaskResult", back_populates="task")
    job_results = relationship("TaskJobResult", back_populates="task")
    
    def __repr__(self):
        return f'<Task {self.id}: {self.project}/{self.spider}>'

class TaskResult(Base):
    __tablename__ = 'taskresult'
    
    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey('task.id'), nullable=False)
    node = Column(Integer, nullable=False)
    status = Column(String(50))
    result = Column(Text)
    create_time = Column(DateTime, default=datetime.utcnow)
    update_time = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    task = relationship("Task", back_populates="results")
    
    def __repr__(self):
        return f'<TaskResult {self.id}: task={self.task_id}, node={self.node}>'

class TaskJobResult(Base):
    __tablename__ = 'taskjobresult'
    
    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey('task.id'), nullable=False)
    node = Column(Integer, nullable=False)
    jobid = Column(String(200))
    status = Column(String(50))
    result = Column(Text)
    create_time = Column(DateTime, default=datetime.utcnow)
    update_time = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    task = relationship("Task", back_populates="job_results")
    
    def __repr__(self):
        return f'<TaskJobResult {self.id}: task={self.task_id}, jobid={self.jobid}>'

# Dynamic Job table creation function
class Project(Base):
    """Project management with enhanced metadata"""
    __tablename__ = 'project'
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, unique=True)
    description = Column(String(255))
    
    # Project configuration
    configuration = Column(Text)  # JSON configuration
    configurable = Column(Boolean, default=False)  # Visual configuration support
    
    # Build information
    egg_path = Column(String(255))
    built_at = Column(DateTime)
    generated_at = Column(DateTime)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    job_instances = relationship("JobInstance", back_populates="project")
    spider_instances = relationship("SpiderInstance", back_populates="project")
    
    def __repr__(self):
        return f'<Project {self.name}>'

class JobInstance(Base):
    """Enhanced job scheduling with cron support"""
    __tablename__ = 'job_instance'
    
    id = Column(Integer, primary_key=True, index=True)
    spider_name = Column(String(100), nullable=False, index=True)
    project_id = Column(Integer, ForeignKey('project.id'), nullable=False)
    
    # Cron scheduling fields
    cron_minutes = Column(String(20), default="0")
    cron_hour = Column(String(20), default="*") 
    cron_day_of_month = Column(String(20), default="*")
    cron_day_of_week = Column(String(20), default="*")
    cron_month = Column(String(20), default="*")
    
    # Job configuration
    spider_arguments = Column(Text)  # JSON string
    priority = Column(Integer, default=0)  # -1=LOW, 0=NORMAL, 1=HIGH, 2=HIGHEST
    enabled = Column(Boolean, default=True)
    run_type = Column(String(20), default="onetime")  # "onetime" | "periodic"
    
    # Metadata
    description = Column(Text)
    tags = Column(Text)  # Comma-separated
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    project = relationship("Project", back_populates="job_instances")
    executions = relationship("JobExecution", back_populates="job_instance")
    
    def __repr__(self):
        return f'<JobInstance {self.id}: {self.spider_name}>'

class JobExecution(Base):
    """Job execution tracking and analytics with ScrapeOps-inspired metrics"""
    __tablename__ = 'job_execution'
    
    id = Column(Integer, primary_key=True, index=True)
    job_instance_id = Column(Integer, ForeignKey('job_instance.id'), nullable=False)
    project_id = Column(Integer, nullable=False, index=True)
    spider_name = Column(String(100), nullable=True, index=True)  # For easier querying
    
    # Scrapyd integration
    service_job_execution_id = Column(String(50), nullable=False, index=True)
    running_on = Column(Text)  # Node information
    
    # Timing and status
    status = Column(Integer, default=0)  # 0=PENDING, 1=RUNNING, 2=FINISHED, 3=CANCELED
    create_time = Column(DateTime, default=datetime.utcnow)
    start_time = Column(DateTime)
    end_time = Column(DateTime)
    
    # ScrapeOps-inspired essential metrics
    pages_scraped = Column(Integer, default=0)
    pages_missed = Column(Integer, default=0) 
    items_parsed = Column(Integer, default=0)
    items_dropped = Column(Integer, default=0)
    errors_count = Column(Integer, default=0)
    warnings_count = Column(Integer, default=0)
    bandwidth_used = Column(BigInteger, default=0)  # bytes
    memory_peak = Column(Float)  # MB
    cpu_usage_avg = Column(Float)  # percentage
    
    # Log parsing results
    log_errors = Column(Text)  # JSON array of error messages
    log_warnings = Column(Text)  # JSON array of warning messages
    performance_score = Column(Float)  # calculated performance rating 0-100
    
    # Relationships
    job_instance = relationship("JobInstance", back_populates="executions")
    
    def __repr__(self):
        return f'<JobExecution {self.id}: job={self.job_instance_id}, status={self.status}>'

class SpiderInstance(Base):
    """Spider metadata and statistics"""
    __tablename__ = 'spider_instance'
    
    id = Column(Integer, primary_key=True, index=True)
    spider_name = Column(String(100), nullable=False)
    project_id = Column(Integer, ForeignKey('project.id'), nullable=False)
    
    # Statistics (calculated fields)
    last_run_time = Column(DateTime)
    avg_runtime_seconds = Column(Float)
    success_rate = Column(Float, default=0.0)  # 0.0 to 1.0
    total_runs = Column(Integer, default=0)
    
    # ScrapeOps-inspired efficiency metrics
    pages_per_minute_avg = Column(Float, default=0.0)
    items_per_minute_avg = Column(Float, default=0.0)
    bandwidth_efficiency = Column(Float, default=0.0)  # items per MB
    error_rate = Column(Float, default=0.0)  # 0.0 to 1.0
    performance_trend = Column(String(20), default="stable")  # improving/stable/declining
    
    # Relationships
    project = relationship("Project", back_populates="spider_instances")
    
    def __repr__(self):
        return f'<SpiderInstance {self.spider_name}: project={self.project_id}>'

def create_job_table(node_id: int):
    """Create a dynamic Job table for a specific node"""
    from sqlalchemy import Table
    
    table_name = f'job_{node_id}'
    
    job_table = Table(
        table_name, Base.metadata,
        Column('id', Integer, primary_key=True, index=True),
        Column('project', String(200), nullable=False),
        Column('spider', String(200), nullable=False),
        Column('jobid', String(200), nullable=False, unique=True),
        Column('start_time', DateTime),
        Column('end_time', DateTime),
        Column('status', String(50)),
        Column('log_url', String(500)),
        Column('items_url', String(500)),
        Column('create_time', DateTime, default=datetime.utcnow),
        Column('update_time', DateTime, default=datetime.utcnow, onupdate=datetime.utcnow),
        extend_existing=True
    )
    
    return job_table

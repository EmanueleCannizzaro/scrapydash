# coding: utf-8
import argparse
import asyncio
import logfire
import os
import uvicorn
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from .routers import api, system, i18n
from .routers import enhanced_jobs, analytics, health, websocket, cluster_health, spider_management, dashboard, reporting, user_management, deploy, advanced_jobs, advanced_settings, enhanced_logs, performance_monitoring, data_pipeline, code_editor, git_integration
from .auth import get_current_user_optional
from .scheduler import scheduler_manager
from .database import get_db, init_db
from .__version__ import __description__, __version__



@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI lifespan context manager"""
    # Startup
    print(f"Starting ScrapyDash FastAPI v{__version__}")

    # Initialize database
    try:
        init_db()
        print("Database initialized successfully")
    except Exception as e:
        print(f"Warning: Could not initialize database: {e}")

    try:
        scheduler_manager.start()
        print("Scheduler started successfully")
    except Exception as e:
        print(f"Warning: Could not start scheduler: {e}")
    
    # Start WebSocket background tasks
    background_tasks = []
    try:
        from .routers.websocket import manager, start_background_data_broadcaster
        task = asyncio.create_task(start_background_data_broadcaster(manager))
        background_tasks.append(task)
        print("WebSocket background broadcaster started")
    except Exception as e:
        print(f"Warning: Could not start WebSocket broadcaster: {e}")

    # Initialize and start advanced analytics pipeline (Phase 4 B1)
    try:
        from .services.realtime_analytics_pipeline import analytics_pipeline
        from .services.metrics_collector import metrics_collector

        # Start the analytics pipeline
        await analytics_pipeline.start()
        print("Real-time analytics pipeline started successfully")

        # Connect metrics collector to pipeline
        analytics_pipeline.metrics_collector = metrics_collector

    except Exception as e:
        print(f"Warning: Could not start analytics pipeline: {e}")

    # Initialize and start performance monitoring (Phase 4 B2)
    try:
        from .services.performance_monitor import performance_monitor
        await performance_monitor.start_monitoring()
        print("Enhanced performance monitoring started successfully")

    except Exception as e:
        print(f"Warning: Could not start performance monitoring: {e}")

    # Initialize and start data processing pipeline (Phase 4 B3)
    try:
        from .services.data_pipeline import data_pipeline_processor
        await data_pipeline_processor.start_processing()
        print("Advanced data processing pipeline started successfully")

    except Exception as e:
        print(f"Warning: Could not start data processing pipeline: {e}")

    # Initialize code manager for Spider Code Editor
    try:
        from .routers.code_editor import initialize_code_manager
        import os

        # Get code editor configuration from environment or defaults
        editor_config = {
            'storage_backend': os.getenv('CODE_EDITOR_STORAGE_BACKEND', 'local'),
            'local_path': os.getenv('CODE_EDITOR_LOCAL_PATH', './projects'),
            's3_endpoint_url': os.getenv('CODE_EDITOR_S3_ENDPOINT_URL', None),
            's3_bucket_name': os.getenv('CODE_EDITOR_S3_BUCKET_NAME', None),
            's3_access_key': os.getenv('CODE_EDITOR_S3_ACCESS_KEY', None),
            's3_secret_key': os.getenv('CODE_EDITOR_S3_SECRET_KEY', None),
            's3_region': os.getenv('CODE_EDITOR_S3_REGION', 'us-east-1'),
        }

        await initialize_code_manager(editor_config)
        print("Spider Code Editor initialized successfully")

    except Exception as e:
        print(f"Warning: Could not initialize code editor: {e}")

    # Initialize and start cluster monitoring
    try:
        from .routers.cluster_health import init_cluster_monitor

        # Get Scrapyd servers from config (mock for now)
        scrapyd_servers = [
            "127.0.0.1:6800",
            "127.0.0.1:6801",
            "127.0.0.1:6802"
        ]

        # Monitor configuration
        monitor_config = {
            "check_interval": 30,  # seconds
            "timeout": 10,  # seconds
            "cpu_warning_threshold": 70.0,
            "memory_warning_threshold": 80.0,
            "response_time_warning": 2000.0  # ms
        }

        init_cluster_monitor(scrapyd_servers, monitor_config)
        print(f"Cluster monitoring initialized for {len(scrapyd_servers)} nodes")

        # Start monitoring and recovery automatically
        from .routers.cluster_health import cluster_monitor, error_recovery_system
        if cluster_monitor:
            await cluster_monitor.start_monitoring()
            print("Cluster monitoring started successfully")

        if error_recovery_system:
            await error_recovery_system.start_recovery_monitoring()
            print("Error recovery system started successfully")

    except Exception as e:
        print(f"Warning: Could not initialize cluster monitoring: {e}")

    yield
    
    # Shutdown
    try:
        # Stop data processing pipeline
        from .services.data_pipeline import data_pipeline_processor
        if data_pipeline_processor.is_running:
            await data_pipeline_processor.stop_processing()
            print("Data processing pipeline stopped")

        # Stop performance monitoring
        from .services.performance_monitor import performance_monitor
        if performance_monitor.is_monitoring:
            await performance_monitor.stop_monitoring()
            print("Performance monitoring stopped")

        # Stop cluster monitoring and recovery
        from .routers.cluster_health import cluster_monitor, error_recovery_system
        if error_recovery_system:
            await error_recovery_system.stop_recovery_monitoring()
            print("Error recovery system stopped")

        if cluster_monitor and cluster_monitor.is_monitoring_active():
            await cluster_monitor.stop_monitoring()
            print("Cluster monitoring stopped")

        # Cancel background tasks
        for task in background_tasks:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        print("Background tasks stopped")

        scheduler_manager.shutdown()
        print("Scheduler stopped")
    except Exception as e:
        print(f"Warning: Error during shutdown: {e}")


def create_app(test_config=None):
    """Create and configure FastAPI application"""
    
    app = FastAPI(
        title="ScrapyDash",
        description="Web UI for Scrapyd cluster management",
        version=__version__,
        lifespan=lifespan
    )
    
    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Setup templates
    template_path = os.path.join(os.path.dirname(__file__), "templates")
    templates = Jinja2Templates(directory=template_path)
    
    # Flask 'g' compatibility class
    class FlaskG:
        """Flask 'g' object compatibility class that supports attribute access"""
        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)
    
    # Add Flask compatibility functions to Jinja2 environment
    def get_flashed_messages(with_categories=False, category_filter=[]):
        """Flask compatibility - return empty list for now"""
        if with_categories:
            return []  # Should return list of (category, message) tuples
        return []  # Should return list of messages
    
    def url_for(endpoint, **values):
        """Flask compatibility - basic URL generation"""
        # Basic URL mapping for common endpoints
        url_map = {
            'static': '/static',
            'index': '/1/',
            'servers': '/1/servers/',
            'jobs': '/1/jobs/',
            'schedule': '/1/schedule/',
            'deploy': '/1/deploy/',
        }
        base_url = url_map.get(endpoint, f'/{endpoint}/')
        if values:
            # Simple query string handling
            query = '&'.join(f'{k}={v}' for k, v in values.items())
            return f'{base_url}?{query}' if query else base_url
        return base_url
    
    # Setup internationalization
    from .i18n import setup_i18n, get_i18n, get_locale_from_request, translate

    i18n_service = setup_i18n(app)

    # Add i18n functions to Jinja2 globals
    def get_current_locale(request: Request = None):
        """Get current locale for templates"""
        if request:
            return get_locale_from_request(request)
        return "en"

    def _(message: str, request: Request = None):
        """Translation function for templates"""
        locale = get_current_locale(request) if request else "en"
        return translate(message, locale)

    # Add functions to Jinja2 globals
    templates.env.globals['get_flashed_messages'] = get_flashed_messages
    templates.env.globals['url_for'] = url_for
    templates.env.globals['_'] = _
    templates.env.globals['get_current_locale'] = get_current_locale
    templates.env.globals['get_supported_languages'] = i18n_service.get_language_choices
    
    # Setup static files
    static_path = os.path.join(os.path.dirname(__file__), "static")
    if os.path.exists(static_path):
        app.mount("/static", StaticFiles(directory=static_path), name="static")
    
    # Setup app state for system router compatibility
    app.state.templates = templates
    app.state.config = {
        'SCRAPYDASH_BIND': '0.0.0.0',
        'SCRAPYDASH_PORT': 5000,
        'ENABLE_AUTH': False,
        'USERNAME': '',
        'PASSWORD': '',
        'ENABLE_HTTPS': False,
        'SCRAPY_PROJECTS_DIR': '/path/to/projects',
        'SCRAPYD_LOGS_DIR': '/path/to/logs',
        'SCRAPYD_ITEMS_DIR': '/path/to/items',
        'SCRAPYD_SERVERS': ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
        'SCRAPYD_SERVERS_GROUPS': ["Group 1"],
        'SCRAPYD_SERVERS_AUTHS': [None, None, None],
        'CHECK_SCRAPYD_SERVERS': True,
        'ENABLE_LOGPARSER': False,
        'JOBS_TO_KEEP': 100,
        'LOGS_TO_KEEP': 100,
        'SHOW_SCRAPYD_ITEMS': True,
        'SHOW_JOBS_JOB_COLUMN': True,
        'JOBS_PER_PAGE': 100,
        'DEBUG': False,
        'VERBOSE': False,
        'DATA_PATH': '',
        'DATABASE_URL': 'sqlite:///dtabases/scrapydash.db',
    }
    
    def get_template_context():
        """Template context factory for system router"""
        return {
            "GITHUB_URL": "https://github.com/EmanueleCannizzaro/scrapydash",
            "SCRAPYDASH_VERSION": __version__,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "SCRAPYD_SERVERS_AMOUNT": 3,
            "SCRAPYD_SERVERS": ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
            "SCRAPYD_SERVERS_PUBLIC_URLS": ["", "", ""],
            "python_version": "3.8+",
            "scrapydash_version": __version__,
            "scrapy_version": "2.5+",
            "scrapyd_version": "1.2+",
        }
    
    app.state.template_context = get_template_context
    
    # Include routers
    app.include_router(api.router, prefix="/api")
    app.include_router(system.router, prefix="/system")
    app.include_router(i18n.router)
    app.include_router(enhanced_jobs.router)
    app.include_router(analytics.router)
    app.include_router(health.router)
    app.include_router(websocket.router)
    app.include_router(cluster_health.router)
    app.include_router(spider_management.router)
    app.include_router(dashboard.router)
    app.include_router(reporting.router)
    app.include_router(user_management.router)
    app.include_router(deploy.router)
    app.include_router(advanced_jobs.router)
    app.include_router(advanced_settings.router)
    app.include_router(enhanced_logs.router)
    app.include_router(performance_monitoring.router)
    app.include_router(data_pipeline.router)
    app.include_router(code_editor.router)
    app.include_router(git_integration.router)

    # Root route
    @app.get("/", response_class=HTMLResponse)
    async def root(request: Request):
        """Root endpoint - redirect to main page"""
        return RedirectResponse(url="/1/")
    
    @app.get("/1/", response_class=HTMLResponse)
    async def main_page(request: Request, user=get_current_user_optional):
        """Main ScrapyDash page"""
        # Create Flask 'g' compatibility context
        g_context = FlaskG(
            IS_MOBILE=False,  # Default to desktop
            url_jobs_list=[f"/{i}/jobs/" for i in range(1, 6)],  # Default job URLs
            url_menu_servers="/1/servers/",
            url_menu_tasks="/1/tasks/",
            url_menu_jobs="/1/jobs/",
            url_menu_nodereports="/1/reports/",
            url_menu_clusterreports="/1/cluster/reports/",
            url_menu_deploy="/1/deploy/",
            url_menu_schedule="/1/schedule/",
            url_menu_projects="/1/projects/",
            url_menu_logs="/1/logs/",
            url_menu_items="/1/items/",
            url_menu_sendtext="/1/sendtext/",
            url_menu_parse="/1/parse/",
            url_menu_settings="/system/settings/",
            url_menu_mobileui="/1/mobileui/",
            # Phase 2 menu links
            url_menu_dashboard="/1/dashboard/",
            url_menu_spiders="/1/spiders/",
            url_menu_reports="/1/reports/",
            url_menu_users="/1/users/",
            url_daemonstatus="/api/daemonstatus/",
            scheduler_state_paused=False,
            scheduler_state_running=True,
        )
        
        # Static file URLs (placeholder values)
        static_context = {
            "static_css_style": "/static/v160/style.css",
            "static_js_icons_menu": "/static/v160/js/icons_menu.js",
            "static_css_icon_upload_icon_right": "/static/v160/css/icon_upload_icon_right.css",
            "static_css_dropdown_mobileui": "/static/v160/css/dropdown_mobileui.css",
            "static_css_dropdown": "/static/v160/css/dropdown.css",
            "static_css_element_ui_index": "/static/v160/css/element_ui_index.css",
            "static_js_github_buttons": "/static/v160/js/github_buttons.js",
            "static_icon": "/static/v160/favicon.ico",
            "static_icon_shortcut": "/static/v160/favicon.ico",
            "static_icon_apple_touch": "/static/v160/apple-touch-icon.png",
        }
        
        # Global template variables
        global_context = {
            "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash",
            "SCRAPYD_SERVERS_GROUPS": ["Group 1"],
            "SCRAPYD_SERVERS_AMOUNT": 1,
            "SCRAPYD_SERVERS": ["127.0.0.1:6800"],
            "SCRAPYD_SERVERS_PUBLIC_URLS": [""],
            "SHOW_SCRAPYD_ITEMS": True,
            "ENABLE_AUTH": False,
            "SCRAPYDASH_VERSION": __version__,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "node": 1,
        }
        
        return templates.TemplateResponse("index.html", {
            "request": request,
            "version": __version__,
            "user": user,
            "g": g_context,
            **static_context,
            **global_context
        })
    
    @app.get("/1/servers/", response_class=HTMLResponse)
    async def servers_page(request: Request, user=get_current_user_optional):
        """Servers management page"""
        g_context = FlaskG(
            IS_MOBILE=False,
            url_menu_servers="/1/servers/",
            url_menu_jobs="/1/jobs/",
            url_menu_deploy="/1/deploy/",
            url_menu_schedule="/1/schedule/",
            url_menu_logs="/1/logs/",
            url_menu_settings="/system/settings/",
            # Phase 2 menu links
            url_menu_dashboard="/1/dashboard/",
            url_menu_spiders="/1/spiders/",
            url_menu_reports="/1/reports/",
            url_menu_users="/1/users/",
            url_jobs_list=["/1/jobs/", "/1/jobs/", "/1/jobs/"],  # Jobs URLs for each server
            url_servers_list=["/1/servers/", "/1/servers/", "/1/servers/"],  # Server URLs
        )
        
        global_context = {
            "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash",
            "SCRAPYD_SERVERS_GROUPS": ["Group 1"],
            "SCRAPYD_SERVERS_AMOUNT": 3,
            "SCRAPYD_SERVERS": ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
            "SCRAPYD_SERVERS_PUBLIC_URLS": ["", "", ""],
            "ENABLE_AUTH": False,
            "SCRAPYDASH_VERSION": __version__,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "node": 1,
        }
        
        return templates.TemplateResponse("servers.html", {
            "request": request,
            "user": user,
            "g": g_context,
            **global_context
        })
    
    @app.get("/1/jobs/", response_class=HTMLResponse)
    async def jobs_page(
        request: Request,
        user=get_current_user_optional,
        project: str = None,
        status: str = None,
        spider: str = None,
        server: str = None,
        page: int = 1,
        sort_by: str = None,
        sort_order: str = None,
        db: Session = Depends(get_db)
    ):
        """Jobs management page with database persistence"""
        from .services.job_service import JobService

        # Initialize job service
        job_service = JobService(db)

        # Create sample jobs if none exist (development only)
        job_service.create_sample_jobs()

        # Get job statistics
        job_stats = job_service.get_job_statistics()

        # Get filters from query parameters
        project_filter = request.query_params.get('project')
        status_filter = request.query_params.get('status')
        spider_filter = request.query_params.get('spider')
        server_filter = request.query_params.get('server')
        page_num = int(request.query_params.get('page', 1))
        sort_by_param = request.query_params.get('sort_by')
        sort_order_param = request.query_params.get('sort_order', 'desc')

        # Calculate pagination
        limit = 20
        offset = (page_num - 1) * limit

        # Get jobs with filters and sorting
        jobs_list, total_count = job_service.get_jobs_with_filters(
            project_filter=project_filter,
            status_filter=status_filter,
            spider_filter=spider_filter,
            server_filter=server_filter,
            sort_by=sort_by_param,
            sort_order=sort_order_param,
            limit=limit,
            offset=offset
        )

        # Get available options for filters
        available_projects = job_service.get_available_projects()
        available_spiders = job_service.get_available_spiders()

        # Calculate pagination info
        total_pages = (total_count + limit - 1) // limit
        has_prev = page_num > 1
        has_next = page_num < total_pages

        g_context = FlaskG(
            IS_MOBILE=False,
            url_menu_servers="/1/servers/",
            url_menu_jobs="/1/jobs/",
            url_menu_deploy="/1/deploy/",
            url_menu_schedule="/1/schedule/",
            url_menu_logs="/1/logs/",
            url_menu_settings="/system/settings/",
            # Phase 2 menu links
            url_menu_dashboard="/1/dashboard/",
            url_menu_spiders="/1/spiders/",
            url_menu_reports="/1/reports/",
            url_menu_users="/1/users/",
            url_jobs_list=["/1/jobs/", "/1/jobs/", "/1/jobs/"],  # Jobs URLs for each server
            url_servers_list=["/1/servers/", "/1/servers/", "/1/servers/"],  # Server URLs
        )

        global_context = {
            "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash",
            "SCRAPYD_SERVERS_GROUPS": ["Group 1"],
            "SCRAPYD_SERVERS_AMOUNT": 3,
            "SCRAPYD_SERVERS": ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
            "SCRAPYD_SERVERS_PUBLIC_URLS": ["", "", ""],
            "ENABLE_AUTH": False,
            "SCRAPYDASH_VERSION": __version__,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "node": 1,
            # Jobs data
            "jobs": jobs_list,
            "job_stats": job_stats,
            "available_projects": available_projects,
            "available_spiders": available_spiders,
            # Pagination
            "total_count": total_count,
            "page": page_num,
            "total_pages": total_pages,
            "has_prev": has_prev,
            "has_next": has_next,
            # Current filters
            "current_project": project_filter,
            "current_status": status_filter,
            "current_spider": spider_filter,
            "current_server": server_filter,
            # Current sorting
            "current_sort_by": sort_by_param,
            "current_sort_order": sort_order_param,
        }

        return templates.TemplateResponse("jobs.html", {
            "request": request,
            "user": user,
            "g": g_context,
            **global_context
        })
    
    @app.get("/1/schedule/", response_class=HTMLResponse)
    async def schedule_page(request: Request, user=get_current_user_optional):
        """Schedule spider page"""
        g_context = FlaskG(
            IS_MOBILE=False,
            url_menu_servers="/1/servers/",
            url_menu_jobs="/1/jobs/",
            url_menu_deploy="/1/deploy/",
            url_menu_schedule="/1/schedule/",
            url_menu_logs="/1/logs/",
            url_menu_settings="/system/settings/",
            # Phase 2 menu links
            url_menu_dashboard="/1/dashboard/",
            url_menu_spiders="/1/spiders/",
            url_menu_reports="/1/reports/",
            url_menu_users="/1/users/",
            url_jobs_list=["/1/jobs/", "/1/jobs/", "/1/jobs/"],  # Jobs URLs for each server
            url_servers_list=["/1/servers/", "/1/servers/", "/1/servers/"],  # Server URLs
        )
        
        global_context = {
            "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash",
            "SCRAPYD_SERVERS_GROUPS": ["Group 1"],
            "SCRAPYD_SERVERS_AMOUNT": 3,
            "SCRAPYD_SERVERS": ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
            "SCRAPYD_SERVERS_PUBLIC_URLS": ["", "", ""],
            "ENABLE_AUTH": False,
            "SCRAPYDASH_VERSION": __version__,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "node": 1,
            "projects": ["project1", "project2", "project3"],
            "spiders": {"project1": ["spider1", "spider2"], "project2": ["spider3"], "project3": ["spider4", "spider5"]},
        }
        
        return templates.TemplateResponse("schedule.html", {
            "request": request,
            "user": user,
            "g": g_context,
            **global_context
        })
    
    @app.get("/1/deploy/", response_class=HTMLResponse)
    async def deploy_page(request: Request, user=get_current_user_optional):
        """Deploy project page"""
        g_context = FlaskG(
            IS_MOBILE=False,
            url_menu_servers="/1/servers/",
            url_menu_jobs="/1/jobs/",
            url_menu_deploy="/1/deploy/",
            url_menu_schedule="/1/schedule/",
            url_menu_logs="/1/logs/",
            url_menu_settings="/system/settings/",
            # Phase 2 menu links
            url_menu_dashboard="/1/dashboard/",
            url_menu_spiders="/1/spiders/",
            url_menu_reports="/1/reports/",
            url_menu_users="/1/users/",
            url_jobs_list=["/1/jobs/", "/1/jobs/", "/1/jobs/"],  # Jobs URLs for each server
            url_servers_list=["/1/servers/", "/1/servers/", "/1/servers/"],  # Server URLs
        )
        
        global_context = {
            "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash",
            "SCRAPYD_SERVERS_GROUPS": ["Group 1", "Group 1", "Group 1"],  # Match servers array length
            "SCRAPYD_SERVERS_AMOUNT": 3,
            "SCRAPYD_SERVERS": ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
            "SCRAPYD_SERVERS_PUBLIC_URLS": ["", "", ""],
            "ENABLE_AUTH": False,
            "SCRAPYDASH_VERSION": __version__,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "node": 1,
            "SCRAPY_PROJECTS_DIR": "/path/to/projects",
            "folders": ["project1", "project2", "project3"],
            "projects": ["project1", "project2", "project3"],
            "modification_times": ["2024-01-01_12-00-00", "2024-01-02_13-00-00", "2024-01-03_14-00-00"],
            "latest_folder": "project1",
            "url": "https://scrapyd.readthedocs.io/en/stable/api.html#addversion-json",
            "url_projects": "/1/projects/",
            "url_deploy_upload": "/1/deploy/upload/",
            "url_servers": "/1/servers/",  # Add missing URL for MultiNode template
            "selected_nodes": [],
        }
        
        # Complete static context for deploy page
        static_context = {
            "static_css_style": "/static/v160/css/style.css",
            "static_js_icons_menu": "/static/v160/js/icons_menu.js",
            "static_css_icon_upload_icon_right": "/static/v160/css/icon_upload_icon_right.css",
            "static_css_dropdown_mobileui": "/static/v160/css/dropdown_mobileui.css",
            "static_css_dropdown": "/static/v160/css/dropdown.css",
            "static_css_element_ui_index": "/static/v160/element-ui@2.4.6/lib/theme-chalk/index.css",
            "static_js_github_buttons": "/static/v160/js/github_buttons.js",
            "static_icon": "/static/v160/icon/fav.ico",
            "static_icon_shortcut": "/static/v160/icon/fav.ico",
            "static_icon_apple_touch": "/static/v160/icon/spiderman.png",
            "static_js_jquery_min": "/static/v160/js/jquery.min.js",
            "static_js_common": "/static/v160/js/common.js",
            "static_js_vue_min": "/static/v160/js/vue.min.js",
            "static_js_element_ui_index": "/static/v160/element-ui@2.4.6/lib/index.js",
            "static_js_multinode": "/static/v160/js/multinode.js",
        }
        
        return templates.TemplateResponse("deploy.html", {
            "request": request,
            "user": user,
            "g": g_context,
            **global_context,
            **static_context
        })
    
    @app.post("/1/deploy/upload/")
    async def deploy_upload(request: Request, user=get_current_user_optional):
        """Deploy project upload endpoint"""
        try:
            form_data = await request.form()
            
            # Extract form data
            project_file = form_data.get("project")
            project_name = form_data.get("project_name", "")
            version = form_data.get("version", "")
            selected_nodes = form_data.getlist("selected_nodes[]")
            
            # Basic validation
            if not project_file or not hasattr(project_file, 'filename'):
                return templates.TemplateResponse("deploy_results.html", {
                    "request": request,
                    "user": user,
                    "status": "error",
                    "message": "No project file uploaded",
                    "results": []
                })
            
            if not project_name:
                project_name = project_file.filename.replace('.tar.gz', '').replace('.zip', '')
            
            if not version:
                from datetime import datetime
                version = datetime.now().strftime("%Y%m%d_%H%M%S")
            
            # Simulate deployment to selected nodes (mock implementation)
            results = []
            config = request.app.state.config
            servers = config.get('SCRAPYD_SERVERS', ["127.0.0.1:6800"])
            
            if not selected_nodes:
                selected_nodes = ["1"]  # Default to first server
            
            for node_idx in selected_nodes:
                try:
                    node_num = int(node_idx)
                    if 1 <= node_num <= len(servers):
                        server = servers[node_num - 1]
                        # Mock successful deployment
                        results.append({
                            "node": node_num,
                            "server": server,
                            "status": "ok",
                            "message": f"Successfully deployed {project_name} version {version}",
                            "project": project_name,
                            "version": version
                        })
                    else:
                        results.append({
                            "node": node_num,
                            "server": f"Unknown server {node_num}",
                            "status": "error", 
                            "message": f"Invalid server node: {node_num}",
                            "project": project_name,
                            "version": version
                        })
                except ValueError:
                    results.append({
                        "node": node_idx,
                        "server": "Invalid",
                        "status": "error",
                        "message": f"Invalid node index: {node_idx}",
                        "project": project_name,
                        "version": version
                    })
            
            overall_status = "ok" if all(r["status"] == "ok" for r in results) else "error"
            
            return templates.TemplateResponse("deploy_results.html", {
                "request": request,
                "user": user,
                "status": overall_status,
                "message": f"Deployment completed for {len(results)} node(s)",
                "results": results,
                "project": project_name,
                "version": version,
                "SCRAPYDASH_VERSION": __version__,
                "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash"
            })
            
        except Exception as e:
            return templates.TemplateResponse("deploy_results.html", {
                "request": request,
                "user": user,
                "status": "error",
                "message": f"Deployment failed: {str(e)}",
                "results": [],
                "SCRAPYDASH_VERSION": __version__,
                "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash"
            })
    
    @app.get("/1/logs/", response_class=HTMLResponse)
    async def logs_page(request: Request, user=get_current_user_optional):
        """Logs page"""
        g_context = FlaskG(
            IS_MOBILE=False,
            url_menu_servers="/1/servers/",
            url_menu_jobs="/1/jobs/",
            url_menu_deploy="/1/deploy/",
            url_menu_schedule="/1/schedule/",
            url_menu_logs="/1/logs/",
            url_menu_settings="/system/settings/",
            # Phase 2 menu links
            url_menu_dashboard="/1/dashboard/",
            url_menu_spiders="/1/spiders/",
            url_menu_reports="/1/reports/",
            url_menu_users="/1/users/",
            url_jobs_list=["/1/jobs/", "/1/jobs/", "/1/jobs/"],  # Jobs URLs for each server
            url_servers_list=["/1/servers/", "/1/servers/", "/1/servers/"],  # Server URLs
        )
        
        global_context = {
            "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash",
            "SCRAPYD_SERVERS_GROUPS": ["Group 1"],
            "SCRAPYD_SERVERS_AMOUNT": 3,
            "SCRAPYD_SERVERS": ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
            "SCRAPYD_SERVERS_PUBLIC_URLS": ["", "", ""],
            "ENABLE_AUTH": False,
            "SCRAPYDASH_VERSION": __version__,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "node": 1,
            # Logs page specific context
            "title": "logs",
            "url": "http://127.0.0.1:6800/logs/",
            "project": "",
            "spider": "",
            "rows": [],  # Empty logs list - would be populated by fetching from Scrapyd
            "url_schedule": "/1/schedule/",
            "url_multinode_run": "/1/multinode/run/",
        }
        
        return templates.TemplateResponse("logs_items.html", {
            "request": request,
            "user": user,
            "g": g_context,
            **global_context
        })
    
    @app.get("/1/settings/", response_class=HTMLResponse)
    async def settings_page(request: Request, user=get_current_user_optional):
        """Settings page - redirect to system settings"""
        return RedirectResponse(url="/system/settings/")
    
    @app.get("/1/spiders/", response_class=HTMLResponse)
    async def spider_management_page(request: Request, user=get_current_user_optional):
        """Advanced spider management page"""
        # Flask compatibility context
        g_context = FlaskG(
            IS_MOBILE=False,
            url_menu_servers="/1/servers/",
            url_menu_jobs="/1/jobs/",
            url_menu_deploy="/1/deploy/",
            url_menu_schedule="/1/schedule/",
            url_menu_logs="/1/logs/",
            url_menu_settings="/system/settings/",
            url_menu_spiders="/1/spiders/",
            url_jobs_list=["/1/jobs/", "/1/jobs/", "/1/jobs/"],
            url_servers_list=["/1/servers/", "/1/servers/", "/1/servers/"],
        )
        
        # Global context for spider management
        global_context = {
            "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash",
            "SCRAPYD_SERVERS_GROUPS": ["Group 1", "Group 1", "Group 1"],
            "SCRAPYD_SERVERS_AMOUNT": 3,
            "SCRAPYD_SERVERS": ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
            "SCRAPYD_SERVERS_PUBLIC_URLS": ["", "", ""],
            "ENABLE_AUTH": False,
            "SCRAPYDASH_VERSION": __version__,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "node": 1,
            "title": "Advanced Spider Management",
            "api_base_url": "/api/v2",
        }
        
        return templates.TemplateResponse("spider_management.html", {
            "request": request,
            "user": user,
            "g": g_context,
            **global_context
        })
    
    @app.get("/1/dashboard/", response_class=HTMLResponse)
    async def job_dashboard_page(request: Request, user=get_current_user_optional):
        """Job execution dashboard page"""
        # Flask compatibility context
        g_context = FlaskG(
            IS_MOBILE=False,
            url_menu_servers="/1/servers/",
            url_menu_jobs="/1/jobs/",
            url_menu_deploy="/1/deploy/",
            url_menu_schedule="/1/schedule/",
            url_menu_logs="/1/logs/",
            url_menu_settings="/system/settings/",
            url_menu_dashboard="/1/dashboard/",
            url_jobs_list=["/1/jobs/", "/1/jobs/", "/1/jobs/"],
            url_servers_list=["/1/servers/", "/1/servers/", "/1/servers/"],
        )
        
        # Global context for dashboard
        global_context = {
            "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash",
            "SCRAPYD_SERVERS_GROUPS": ["Group 1", "Group 1", "Group 1"],
            "SCRAPYD_SERVERS_AMOUNT": 3,
            "SCRAPYD_SERVERS": ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
            "SCRAPYD_SERVERS_PUBLIC_URLS": ["", "", ""],
            "ENABLE_AUTH": False,
            "SCRAPYDASH_VERSION": __version__,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "node": 1,
            "title": "Job Execution Dashboard",
            "api_base_url": "/api/v2",
            "websocket_url": "/ws/dashboard",
        }
        
        return templates.TemplateResponse("job_dashboard.html", {
            "request": request,
            "user": user,
            "g": g_context,
            **global_context
        })
    
    @app.get("/1/reports/", response_class=HTMLResponse)
    async def reporting_page(request: Request, user=get_current_user_optional):
        """Comprehensive reporting page"""
        # Flask compatibility context
        g_context = FlaskG(
            IS_MOBILE=False,
            url_menu_servers="/1/servers/",
            url_menu_jobs="/1/jobs/",
            url_menu_deploy="/1/deploy/",
            url_menu_schedule="/1/schedule/",
            url_menu_logs="/1/logs/",
            url_menu_settings="/system/settings/",
            url_menu_reports="/1/reports/",
            url_jobs_list=["/1/jobs/", "/1/jobs/", "/1/jobs/"],
            url_servers_list=["/1/servers/", "/1/servers/", "/1/servers/"],
        )
        
        # Global context for reporting
        global_context = {
            "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash",
            "SCRAPYD_SERVERS_GROUPS": ["Group 1", "Group 1", "Group 1"],
            "SCRAPYD_SERVERS_AMOUNT": 3,
            "SCRAPYD_SERVERS": ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
            "SCRAPYD_SERVERS_PUBLIC_URLS": ["", "", ""],
            "ENABLE_AUTH": False,
            "SCRAPYDASH_VERSION": __version__,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "node": 1,
            "title": "Comprehensive Reporting",
            "api_base_url": "/api/v2",
            "report_templates": ["executive_summary", "performance_analysis", "error_analysis", "resource_utilization"],
        }
        
        return templates.TemplateResponse("reporting.html", {
            "request": request,
            "user": user,
            "g": g_context,
            **global_context
        })
    
    @app.get("/1/users/", response_class=HTMLResponse)
    async def user_management_page(request: Request, user=get_current_user_optional):
        """User management page"""
        # Flask compatibility context
        g_context = FlaskG(
            IS_MOBILE=False,
            url_menu_servers="/1/servers/",
            url_menu_jobs="/1/jobs/",
            url_menu_deploy="/1/deploy/",
            url_menu_schedule="/1/schedule/",
            url_menu_logs="/1/logs/",
            url_menu_settings="/system/settings/",
            url_menu_users="/1/users/",
            url_jobs_list=["/1/jobs/", "/1/jobs/", "/1/jobs/"],
            url_servers_list=["/1/servers/", "/1/servers/", "/1/servers/"],
        )
        
        # Global context for user management
        global_context = {
            "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash",
            "SCRAPYD_SERVERS_GROUPS": ["Group 1", "Group 1", "Group 1"],
            "SCRAPYD_SERVERS_AMOUNT": 3,
            "SCRAPYD_SERVERS": ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
            "SCRAPYD_SERVERS_PUBLIC_URLS": ["", "", ""],
            "ENABLE_AUTH": False,
            "SCRAPYDASH_VERSION": __version__,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "node": 1,
            "title": "User Management",
            "api_base_url": "/api/v2",
            "user_roles": ["super_admin", "admin", "manager", "operator", "viewer", "guest"],
        }
        
        return templates.TemplateResponse("user_management.html", {
            "request": request,
            "user": user,
            "g": g_context,
            **global_context
        })

    @app.get("/1/editor/", response_class=HTMLResponse)
    async def code_editor_page(request: Request, user=get_current_user_optional):
        """Spider Code Editor page"""
        # Flask compatibility context
        g_context = FlaskG(
            IS_MOBILE=False,
            url_menu_servers="/1/servers/",
            url_menu_jobs="/1/jobs/",
            url_menu_deploy="/1/deploy/",
            url_menu_schedule="/1/schedule/",
            url_menu_logs="/1/logs/",
            url_menu_settings="/system/settings/",
            url_menu_users="/1/users/",
            url_menu_editor="/1/editor/",
            url_jobs_list=["/1/jobs/", "/1/jobs/", "/1/jobs/"],
            url_servers_list=["/1/servers/", "/1/servers/", "/1/servers/"],
        )

        # Global context for code editor
        global_context = {
            "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash",
            "SCRAPYD_SERVERS_GROUPS": ["Group 1", "Group 1", "Group 1"],
            "SCRAPYD_SERVERS_AMOUNT": 3,
            "SCRAPYD_SERVERS": ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
            "SCRAPYD_SERVERS_PUBLIC_URLS": ["", "", ""],
            "ENABLE_AUTH": False,
            "SCRAPYDASH_VERSION": __version__,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "node": 1,
            "title": "Spider Code Editor",
            "api_base_url": "/api/v2",
            "editor_settings": {
                "theme": "vs-dark",
                "fontSize": 14,
                "tabSize": 4,
                "autoSave": True,
                "wordWrap": True
            }
        }

        return templates.TemplateResponse("code_editor.html", {
            "request": request,
            "user": user,
            "g": g_context,
            **global_context
        })

    @app.get("/1/analytics/", response_class=HTMLResponse)
    async def analytics_page(request: Request, user=get_current_user_optional):
        """Advanced Analytics Engine interface"""
        # Create Flask 'g' compatibility context with Phase 2 context
        g_context = FlaskG(
            IS_MOBILE=False,
            url_jobs_list=[f"/{i}/jobs/" for i in range(1, 6)],
            url_menu_servers="/1/servers/",
            url_menu_tasks="/1/tasks/",
            url_menu_jobs="/1/jobs/",
            url_menu_nodereports="/1/reports/",
            url_menu_clusterreports="/1/cluster/reports/",
            url_menu_deploy="/1/deploy/",
            url_menu_schedule="/1/schedule/",
            url_menu_projects="/1/projects/",
            url_menu_logs="/1/logs/",
            url_menu_items="/1/items/",
            url_menu_sendtext="/1/sendtext/",
            url_menu_parse="/1/parse/",
            url_menu_settings="/system/settings/",
            url_menu_mobileui="/1/mobileui/",
            # Phase 2 & Phase 4 menu links
            url_menu_dashboard="/1/dashboard/",
            url_menu_spiders="/1/spiders/",
            url_menu_reports="/1/reports/",
            url_menu_users="/1/users/",
            url_menu_analytics="/1/analytics/",  # Phase 4 analytics
            url_daemonstatus="/api/daemonstatus/",
            scheduler_state_paused=False,
            scheduler_state_running=True,
        )

        # Global template context
        global_context = {
            **app.state.template_context(),
            "SCRAPYD_SERVERS_PUBLIC_URLS": ["", "", ""],
            "url": "analytics",
            "title": "Advanced Analytics Engine | ScrapyDash",
            "api_base_url": "/api/v2",
            "websocket_url": f"ws://127.0.0.1:5000/ws",
            "ENABLE_AUTH": False,
            "static_css_style": "/static/v160/style.css",
            "static_css_stacktable": "/static/v160/stacktable.css",
            "static_js_multinode": "/static/v160/multinode.js",
            "static_js_common": "/static/v160/common.js"
        }

        return templates.TemplateResponse("analytics.html", {
            "request": request,
            "user": user,
            "g": g_context,
            **global_context
        })

    @app.get("/1/git/", response_class=HTMLResponse)
    async def git_integration_page(request: Request, user=get_current_user_optional):
        """Git Integration interface for CI/CD workflows"""
        # Create Flask 'g' compatibility context
        g_context = FlaskG(
            IS_MOBILE=False,
            url_jobs_list=[f"/{i}/jobs/" for i in range(1, 6)],
            url_menu_servers="/1/servers/",
            url_menu_tasks="/1/tasks/",
            url_menu_jobs="/1/jobs/",
            url_menu_nodereports="/1/reports/",
            url_menu_clusterreports="/1/cluster/reports/",
            url_menu_deploy="/1/deploy/",
            url_menu_schedule="/1/schedule/",
            url_menu_projects="/1/projects/",
            url_menu_logs="/1/logs/",
            url_menu_items="/1/items/",
            url_menu_sendtext="/1/sendtext/",
            url_menu_parse="/1/parse/",
            url_menu_settings="/system/settings/",
            url_menu_mobileui="/1/mobileui/",
            # Phase 2, 4 & 5 menu links
            url_menu_dashboard="/1/dashboard/",
            url_menu_spiders="/1/spiders/",
            url_menu_reports="/1/reports/",
            url_menu_users="/1/users/",
            url_menu_analytics="/1/analytics/",
            url_menu_git="/1/git/",  # Phase 5 Git integration
            url_daemonstatus="/api/daemonstatus/",
            scheduler_state_paused=False,
            scheduler_state_running=True,
        )

        global_context = {
            "GITHUB_URL": "https://github.com/EmanueleCannizzaro0/scrapydash",
            "SCRAPYD_SERVERS_GROUPS": ["Group 1"],
            "SCRAPYD_SERVERS_AMOUNT": 3,
            "SCRAPYD_SERVERS": ["127.0.0.1:6800", "127.0.0.1:6801", "127.0.0.1:6802"],
            "SCRAPYD_SERVERS_PUBLIC_URLS": ["", "", ""],
            "ENABLE_AUTH": False,
            "SCRAPYDASH_VERSION": __version__,
            "DAEMONSTATUS_REFRESH_INTERVAL": 10,
            "api_base_url": "/api/v2",
            "git_providers": ["github", "gitlab", "bitbucket"],
            "webhook_base_url": "http://localhost:8000/api/v2/git/webhooks",
            "static_css_multinode": "/static/v160/multinode.css",
            "static_css_style": "/static/v160/style.css",
            "static_js_multinode": "/static/v160/multinode.js",
            "static_js_common": "/static/v160/common.js"
        }

        return templates.TemplateResponse("git_integration.html", {
            "request": request,
            "user": user,
            "g": g_context,
            **global_context
        })

    # Health check
    @app.get("/health")
    async def health_check():
        """Health check endpoint"""
        return {"status": "ok", "version": __version__}
    
    # Global exception handler
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        """Enhanced global exception handler with JSON/HTML support"""
        logfire.error(f"Unhandled exception: {exc}", exc_info=True)
        
        # Check if request expects JSON response (API endpoints)
        accept_header = request.headers.get("accept", "")
        is_api_request = (
            request.url.path.startswith("/api/") or 
            request.url.path.startswith("/ws/") or
            "application/json" in accept_header
        )
        
        if is_api_request:
            from fastapi.responses import JSONResponse
            return JSONResponse(
                status_code=500,
                content={
                    "status": "error",
                    "message": "Internal server error",
                    "detail": str(exc) if app.debug else "An unexpected error occurred",
                    "type": exc.__class__.__name__
                }
            )
        else:
            # Return HTML response for web pages
            return HTMLResponse(
                content=f"""
                <html>
                    <head><title>Server Error</title></head>
                    <body>
                        <h1>Internal Server Error</h1>
                        <p>An unexpected error occurred while processing your request.</p>
                        <p><strong>Error:</strong> {str(exc) if app.debug else 'Please contact support if this persists.'}</p>
                        <a href="/">Return to Home</a>
                    </body>
                </html>
                """,
                status_code=500
            )
    
    return app


# Create app instance for direct uvicorn access
app = create_app()


def main():
    """Main entry point for FastAPI version"""
    parser = argparse.ArgumentParser(description=__description__)
    parser.add_argument('--host', default='0.0.0.0', help='Host to bind to')
    parser.add_argument('--port', type=int, default=5000, help='Port to bind to')
    parser.add_argument('--reload', action='store_true', help='Enable auto-reload')
    parser.add_argument('--debug', action='store_true', help='Enable debug mode')
    parser.add_argument('--version', action='version', version=__version__)
    
    args = parser.parse_args()
        
    logfire.info(f"Starting ScrapyDash FastAPI v{__version__}")
    logfire.info(f"Server will be available at http://{args.host}:{args.port}")
    logfire.info(f"API documentation available at http://{args.host}:{args.port}/docs")
    
    # Create FastAPI app
    app = create_app()
    
    # Run with uvicorn
    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="debug" if args.debug else "info"
    )


if __name__ == "__main__":
    main()

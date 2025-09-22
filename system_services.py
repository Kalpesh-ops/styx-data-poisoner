"""
system_services.py
Integrated system control for Styx feature-space poisoning.
Manages proxy launcher, feature extraction, and response poisoning.
"""

import asyncio
import threading
import logging
import psutil
from typing import Dict, Optional, Callable
from datetime import datetime

# Import our refactored modules
from proxy_launcher import ProxyLauncher
from modules.feature_extractor import FeatureExtractor
from modules.request_generator import ResponsePoisoner

class SystemServices:
    """
    Centralized control for all Styx system components.
    Integrates proxy, feature extraction, and response poisoning.
    """
    
    def __init__(self, log_callback: Optional[Callable] = None):
        self.log_callback = log_callback
        self.logger = logging.getLogger(__name__)
        # Some code used a non-standard `logger.success` level. Provide
        # a lightweight shim that maps `success` calls to `info` so
        # existing code calling `log_action(..., 'success')` continues to work
        # without raising AttributeError on the Logger object.
        if not hasattr(self.logger, 'success'):
            def _success(msg, *args, **kwargs):
                return self.logger.info(msg, *args, **kwargs)
            setattr(self.logger, 'success', _success)
        
        # Component instances
        self.proxy_launcher = None
        self.feature_extractor = FeatureExtractor()
        self.response_poisoner = None
        
        # System state
        self.state = {
            'system_tunnel_active': False,
            'protected_browser_active': False,
            'poisoning_campaign_active': False,
            'feature_extraction_active': False,
            'proxy_port': 8080
        }
        
        # Background tasks
        self.background_tasks = {}
        self.event_loop = None
        self.loop_thread = None
    
    def log_action(self, message: str, level: str = 'info'):
        """Log action and send to frontend if callback provided."""
        # Safely call the requested log level; fall back to info if missing
        log_fn = getattr(self.logger, level, None)
        if callable(log_fn):
            log_fn(message)
        else:
            # Unknown level -> use info
            self.logger.info(message)
        if self.log_callback:
            self.log_callback(message, level)
    
    def ensure_event_loop(self):
        """Ensure we have a running event loop for async operations."""
        if self.event_loop is None or self.event_loop.is_closed():
            def run_loop():
                self.event_loop = asyncio.new_event_loop()
                asyncio.set_event_loop(self.event_loop)
                self.event_loop.run_forever()
            
            self.loop_thread = threading.Thread(target=run_loop, daemon=True)
            self.loop_thread.start()
            
            # Wait for loop to be ready
            import time
            time.sleep(0.1)
    
    # === System-Wide Tunnel Control ===
    
    def start_system_wide_tunnel(self) -> Dict:
        """Start system-wide proxy tunnel for comprehensive traffic capture."""
        try:
            if self.state['system_tunnel_active']:
                return {'status': 'warning', 'message': 'System tunnel already active'}
            
            self.log_action("[SystemServices] Starting system-wide tunnel...")
            
            # Initialize proxy launcher
            self.proxy_launcher = ProxyLauncher(port=self.state['proxy_port'])
            
            # Ensure event loop is running
            self.ensure_event_loop()
            
            # Start proxy in system-wide mode
            future = asyncio.run_coroutine_threadsafe(
                self.proxy_launcher.run(mode="system"), 
                self.event_loop
            )
            
            # Store the task
            self.background_tasks['system_tunnel'] = future
            self.state['system_tunnel_active'] = True
            self.state['feature_extraction_active'] = True
            
            self.log_action("[SystemServices] System-wide tunnel started successfully", 'success')
            return {'status': 'success', 'message': 'System-wide tunnel activated'}
            
        except Exception as e:
            self.log_action(f"[SystemServices] Error starting system tunnel: {e}", 'error')
            return {'status': 'error', 'message': f'Failed to start system tunnel: {str(e)}'}
    
    def stop_system_wide_tunnel(self) -> Dict:
        """Stop system-wide proxy tunnel."""
        try:
            if not self.state['system_tunnel_active']:
                return {'status': 'warning', 'message': 'System tunnel not active'}
            
            self.log_action("[SystemServices] Stopping system-wide tunnel...")
            
            # Cancel background task
            if 'system_tunnel' in self.background_tasks:
                task = self.background_tasks['system_tunnel']
                task.cancel()
                del self.background_tasks['system_tunnel']
            
            # Cleanup proxy launcher
            if self.proxy_launcher:
                future = asyncio.run_coroutine_threadsafe(
                    self.proxy_launcher.cleanup(),
                    self.event_loop
                )
                future.result(timeout=5.0)  # Wait up to 5 seconds
                self.proxy_launcher = None
            
            self.state['system_tunnel_active'] = False
            self.state['feature_extraction_active'] = False
            
            self.log_action("[SystemServices] System-wide tunnel stopped", 'success')
            return {'status': 'success', 'message': 'System-wide tunnel deactivated'}
            
        except Exception as e:
            self.log_action(f"[SystemServices] Error stopping system tunnel: {e}", 'error')
            return {'status': 'error', 'message': f'Failed to stop system tunnel: {str(e)}'}
    
    # === Protected Browser Control ===
    
    def launch_protected_browser(self, browser_type: str = 'chromium') -> Dict:
        """Launch protected browser instance."""
        try:
            if self.state['protected_browser_active']:
                return {'status': 'warning', 'message': 'Protected browser already running'}
            
            self.log_action(f"[SystemServices] Launching {browser_type} protected browser...")
            
            # Initialize proxy launcher if not already running
            if not self.proxy_launcher:
                self.proxy_launcher = ProxyLauncher(port=self.state['proxy_port'])
            
            # Ensure event loop is running
            self.ensure_event_loop()
            
            # Start proxy in browser mode
            future = asyncio.run_coroutine_threadsafe(
                self.proxy_launcher.run(mode="browser"),
                self.event_loop
            )
            
            # Store the task
            self.background_tasks['protected_browser'] = future
            self.state['protected_browser_active'] = True
            self.state['feature_extraction_active'] = True
            
            self.log_action(f"[SystemServices] {browser_type} protected browser launched", 'success')
            return {'status': 'success', 'message': f'{browser_type.title()} protected browser launched'}
            
        except Exception as e:
            self.log_action(f"[SystemServices] Error launching browser: {e}", 'error')
            return {'status': 'error', 'message': f'Failed to launch browser: {str(e)}'}
    
    # === Poisoning Campaign Control ===
    
    def start_poisoning_campaign(self, duration_minutes: int = 30, timing_pattern: str = 'steady') -> Dict:
        """Start intelligent poisoning campaign using recorded traffic."""
        try:
            if self.state['poisoning_campaign_active']:
                return {'status': 'warning', 'message': 'Poisoning campaign already active'}
            
            self.log_action(f"[SystemServices] Starting {duration_minutes}-minute poisoning campaign...")
            
            # Initialize response poisoner
            self.response_poisoner = ResponsePoisoner(
                poison_log_callback=self.log_action
            )
            
            # Ensure event loop is running
            self.ensure_event_loop()
            
            # Start poisoning campaign
            future = asyncio.run_coroutine_threadsafe(
                self.response_poisoner.run_poisoning_campaign(
                    duration_minutes=duration_minutes,
                    timing_pattern=timing_pattern
                ),
                self.event_loop
            )
            
            # Store the task
            self.background_tasks['poisoning_campaign'] = future
            self.state['poisoning_campaign_active'] = True
            
            self.log_action("[SystemServices] Poisoning campaign started successfully", 'success')
            return {'status': 'success', 'message': f'Poisoning campaign started ({duration_minutes} min)'}
            
        except Exception as e:
            self.log_action(f"[SystemServices] Error starting poisoning campaign: {e}", 'error')
            return {'status': 'error', 'message': f'Failed to start poisoning: {str(e)}'}
    
    def stop_poisoning_campaign(self) -> Dict:
        """Stop active poisoning campaign."""
        try:
            if not self.state['poisoning_campaign_active']:
                return {'status': 'warning', 'message': 'No poisoning campaign active'}
            
            self.log_action("[SystemServices] Stopping poisoning campaign...")
            
            # Cancel background task
            if 'poisoning_campaign' in self.background_tasks:
                task = self.background_tasks['poisoning_campaign']
                task.cancel()
                del self.background_tasks['poisoning_campaign']
            
            # Cleanup response poisoner
            if self.response_poisoner:
                self.response_poisoner.active = False
                future = asyncio.run_coroutine_threadsafe(
                    self.response_poisoner.cleanup(),
                    self.event_loop
                )
                future.result(timeout=5.0)
                self.response_poisoner = None
            
            self.state['poisoning_campaign_active'] = False
            
            self.log_action("[SystemServices] Poisoning campaign stopped", 'success')
            return {'status': 'success', 'message': 'Poisoning campaign stopped'}
            
        except Exception as e:
            self.log_action(f"[SystemServices] Error stopping poisoning campaign: {e}", 'error')
            return {'status': 'error', 'message': f'Failed to stop poisoning: {str(e)}'}
    
    # === System Status and Statistics ===
    
    def get_system_status(self) -> Dict:
        """Get comprehensive system status."""
        status = self.state.copy()
        
        # Add system resource usage
        status['cpu_usage'] = psutil.cpu_percent(interval=0.1)
        status['memory_usage'] = psutil.virtual_memory().percent
        
        # Add traffic statistics if feature extractor is available
        if self.feature_extractor:
            try:
                traffic_stats = self.feature_extractor.get_traffic_statistics()
                status['traffic_stats'] = traffic_stats
            except Exception as e:
                self.log_action(f"[SystemServices] Error getting traffic stats: {e}", 'warning')
                status['traffic_stats'] = {'error': str(e)}
        
        # Add poisoning statistics if response poisoner is active
        if self.response_poisoner:
            try:
                poison_stats = self.response_poisoner.get_statistics()
                status['poison_stats'] = poison_stats
            except Exception as e:
                self.log_action(f"[SystemServices] Error getting poison stats: {e}", 'warning')
                status['poison_stats'] = {'error': str(e)}
        
        return status
    
    def get_traffic_analysis(self) -> Dict:
        """Get detailed traffic analysis."""
        try:
            if not self.feature_extractor:
                return {'error': 'Feature extractor not initialized'}
            
            stats = self.feature_extractor.get_traffic_statistics()
            
            # Get high-priority traffic for poisoning preview
            high_priority_traffic = self.feature_extractor.get_high_priority_traffic(limit=10)
            
            analysis = {
                'statistics': stats,
                'high_priority_preview': []
            }
            
            # Add preview of poisonable traffic
            for traffic in high_priority_traffic:
                preview = {
                    'domain': traffic['domain'],
                    'url': traffic['full_url'][:100] + '...' if len(traffic['full_url']) > 100 else traffic['full_url'],
                    'priority': traffic['poisoning_priority'],
                    'tracker_category': traffic.get('tracker_category', 'unknown')
                }
                analysis['high_priority_preview'].append(preview)
            
            return analysis
            
        except Exception as e:
            self.log_action(f"[SystemServices] Error getting traffic analysis: {e}", 'error')
            return {'error': str(e)}
    
    # === System Cleanup ===
    
    def shutdown_all_services(self) -> Dict:
        """Shutdown all active services gracefully."""
        try:
            self.log_action("[SystemServices] Shutting down all services...")
            
            # Stop all active services
            results = []
            
            if self.state['poisoning_campaign_active']:
                result = self.stop_poisoning_campaign()
                results.append(f"Poisoning: {result['message']}")
            
            if self.state['system_tunnel_active']:
                result = self.stop_system_wide_tunnel()
                results.append(f"Tunnel: {result['message']}")
            
            # Close event loop if running
            if self.event_loop and not self.event_loop.is_closed():
                self.event_loop.call_soon_threadsafe(self.event_loop.stop)
            
            self.log_action("[SystemServices] All services shut down", 'success')
            return {'status': 'success', 'message': f'Services stopped: {", ".join(results)}'}
            
        except Exception as e:
            self.log_action(f"[SystemServices] Error during shutdown: {e}", 'error')
            return {'status': 'error', 'message': f'Shutdown error: {str(e)}'}

# Global instance for Flask integration
_system_services = None

def get_system_services(log_callback: Optional[Callable] = None) -> SystemServices:
    """Get or create global SystemServices instance."""
    global _system_services
    if _system_services is None:
        _system_services = SystemServices(log_callback=log_callback)
    elif log_callback and not _system_services.log_callback:
        _system_services.log_callback = log_callback
    return _system_services

# === Flask Integration Functions ===

def start_system_wide_tunnel() -> Dict:
    """Flask route handler for starting system tunnel."""
    services = get_system_services()
    return services.start_system_wide_tunnel()

def stop_system_wide_tunnel() -> Dict:
    """Flask route handler for stopping system tunnel."""
    services = get_system_services()
    return services.stop_system_wide_tunnel()

def launch_protected_browser(browser_type: str = 'chromium') -> Dict:
    """Flask route handler for launching protected browser."""
    services = get_system_services()
    return services.launch_protected_browser(browser_type)

def start_poisoning_campaign(duration_minutes: int = 30, timing_pattern: str = 'steady') -> Dict:
    """Flask route handler for starting poisoning campaign."""
    services = get_system_services()
    return services.start_poisoning_campaign(duration_minutes, timing_pattern)

def stop_poisoning_campaign() -> Dict:
    """Flask route handler for stopping poisoning campaign."""
    services = get_system_services()
    return services.stop_poisoning_campaign()

def get_system_status() -> Dict:
    """Flask route handler for getting system status."""
    services = get_system_services()
    return services.get_system_status()

def get_traffic_analysis() -> Dict:
    """Flask route handler for getting traffic analysis."""
    services = get_system_services()
    return services.get_traffic_analysis()

def shutdown_all_services() -> Dict:
    """Flask route handler for shutting down all services."""
    services = get_system_services()
    return services.shutdown_all_services()

"""
proxy_launcher.py
Manages the hybrid proxy strategy with mitmproxy integration.
Offers both protected browser mode and system-wide tunneling.
"""

import os
import sys
import subprocess
import asyncio
import threading
import sqlite3
import json
import platform
import tempfile
import signal
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime

from mitmproxy import http, options
from mitmproxy.tools.dump import DumpMaster
from mitmproxy.addons import core

# Import our modules
from modules.feature_extractor import FeatureExtractor
from modules.request_generator import ResponsePoisoner
from modules.optimization_manager import OptimizationManager

class StyxProxyAddon:
    """
    mitmproxy addon that intercepts traffic for feature extraction and poisoning.
    """
    
    def __init__(self, feature_extractor: FeatureExtractor, request_generator: ResponsePoisoner):
        self.feature_extractor = feature_extractor
        self.request_generator = request_generator
        self.intercept_count = 0
        self.poisoning_active = False
        
    def request(self, flow: http.HTTPFlow) -> None:
        """
        Intercept HTTP requests for analysis.
        Extract features from tracker requests.
        """
        self.intercept_count += 1
        
        # Convert mitmproxy flow to our format
        flow_data = {
            'url': flow.request.pretty_url,
            'headers': dict(flow.request.headers),
            'method': flow.request.method,
            'timestamp': datetime.now().timestamp()
        }
        
        # Extract features if it's a tracker
        features = self.feature_extractor.extract_all_features(flow_data)
        if features:
            self.feature_extractor.store_traffic(features)
            
            # Log tracker detection
            if self.intercept_count % 10 == 0:
                print(f"[Proxy] Intercepted {self.intercept_count} requests, extracted features from {features['domain']}")
    
    def response(self, flow: http.HTTPFlow) -> None:
        """
        Optionally modify responses for additional protection.
        """
        pass  # Currently passive monitoring only


class ProxyLauncher:
    """
    Manages the hybrid proxy system with two modes:
    1. Protected Browser - Launch isolated browser with proxy
    2. System-Wide Tunnel - Configure system proxy (advanced)
    """
    
    def __init__(self, port: int = 8080):
        self.proxy_port = port
        self.proxy_process = None
        self.browser_process = None
        self.poisoning_task = None
        self.mode = None
        
        # Initialize components
        self.feature_extractor = FeatureExtractor()
        self.request_generator = ResponsePoisoner()
        self.optimization_manager = OptimizationManager()
        
        # Proxy addon
        self.addon = StyxProxyAddon(self.feature_extractor, self.request_generator)
        
        # Platform detection
        self.platform = platform.system().lower()
        
        # Certificate paths
        self.cert_dir = Path.home() / '.mitmproxy'
        self.cert_path = self.cert_dir / 'mitmproxy-ca-cert.pem'
        
        self.stats = {
            'mode': None,
            'proxy_active': False,
            'poisoning_active': False,
            'intercepted_requests': 0,
            'trackers_detected': 0,
            'poisoned_requests': 0
        }
    
    async def start_proxy(self):
        """Start mitmproxy in the background."""
        print(f"[ProxyLauncher] Starting mitmproxy on port {self.proxy_port}")
        
        # Configure mitmproxy options
        opts = options.Options(
            listen_port=self.proxy_port,
            ssl_insecure=True,  # Accept all certificates
            upstream_cert=False,  # Don't verify upstream certificates
        )
        
        # Create master with our addon
        master = DumpMaster(opts)
        master.addons.add(self.addon)
        
        # Run proxy in a thread
        def run_proxy():
            asyncio.set_event_loop(asyncio.new_event_loop())
            try:
                asyncio.run(master.run())
            except KeyboardInterrupt:
                pass
        
        proxy_thread = threading.Thread(target=run_proxy, daemon=True)
        proxy_thread.start()
        
        self.stats['proxy_active'] = True
        print(f"[ProxyLauncher] Proxy started successfully")
    
    def launch_protected_browser(self) -> bool:
        """
        Mode 1: Launch a protected browser instance with proxy configured.
        Safe, user-friendly option requiring no system changes.
        """
        print("[ProxyLauncher] Launching protected browser mode...")
        self.mode = "protected_browser"
        self.stats['mode'] = self.mode
        
        proxy_url = f"127.0.0.1:{self.proxy_port}"
        
        try:
            if self.platform == "windows":
                # Launch Chrome with proxy on Windows
                chrome_paths = [
                    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")
                ]
                
                chrome_exe = None
                for path in chrome_paths:
                    if os.path.exists(path):
                        chrome_exe = path
                        break
                
                if not chrome_exe:
                    print("[ProxyLauncher] Chrome not found. Please install Chrome.")
                    return False
                
                # Create temp user data dir for isolated session
                temp_dir = tempfile.mkdtemp(prefix="styx_chrome_")
                
                cmd = [
                    chrome_exe,
                    f"--proxy-server=http={proxy_url}",
                    f"--user-data-dir={temp_dir}",
                    "--ignore-certificate-errors",
                    "--disable-web-security",
                    "--disable-features=IsolateOrigins,site-per-process",
                    "--disable-site-isolation-trials",
                    "--new-window",
                    "https://www.google.com"
                ]
                
            elif self.platform == "darwin":  # macOS
                cmd = [
                    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                    f"--proxy-server=http={proxy_url}",
                    "--user-data-dir=/tmp/styx_chrome",
                    "--ignore-certificate-errors",
                    "--new-window",
                    "https://www.google.com"
                ]
                
            else:  # Linux
                cmd = [
                    "google-chrome",
                    f"--proxy-server=http={proxy_url}",
                    "--user-data-dir=/tmp/styx_chrome",
                    "--ignore-certificate-errors",
                    "--new-window",
                    "https://www.google.com"
                ]
            
            self.browser_process = subprocess.Popen(cmd)
            print("[ProxyLauncher] Protected browser launched successfully")
            print("[ProxyLauncher] Browse normally in this window - all traffic is being analyzed")
            return True
            
        except Exception as e:
            print(f"[ProxyLauncher] Error launching browser: {e}")
            return False
    
    def configure_system_proxy(self) -> bool:
        """
        Mode 2: Configure system-wide proxy (advanced users only).
        Requires elevated permissions and user consent.
        """
        print("[ProxyLauncher] Configuring system-wide proxy mode...")
        self.mode = "system_wide"
        self.stats['mode'] = self.mode
        
        proxy_url = f"127.0.0.1:{self.proxy_port}"
        
        try:
            if self.platform == "windows":
                # Windows proxy configuration via registry
                print("[ProxyLauncher] Configuring Windows system proxy...")
                cmd = f'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings" /v ProxyEnable /t REG_DWORD /d 1 /f'
                subprocess.run(cmd, shell=True, check=True)
                cmd = f'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings" /v ProxyServer /t REG_SZ /d {proxy_url} /f'
                subprocess.run(cmd, shell=True, check=True)
                
            elif self.platform == "darwin":  # macOS
                print("[ProxyLauncher] Configuring macOS system proxy...")
                # Get active network service
                result = subprocess.run(['networksetup', '-listallnetworkservices'], 
                                      capture_output=True, text=True)
                services = result.stdout.strip().split('\n')[1:]  # Skip header
                
                for service in services:
                    if service.startswith('*'):
                        continue
                    # Set HTTP proxy
                    subprocess.run(['networksetup', '-setwebproxy', service, 
                                  '127.0.0.1', str(self.proxy_port)], check=False)
                    # Set HTTPS proxy
                    subprocess.run(['networksetup', '-setsecurewebproxy', service, 
                                  '127.0.0.1', str(self.proxy_port)], check=False)
                
            else:  # Linux
                print("[ProxyLauncher] Configuring Linux system proxy...")
                os.environ['http_proxy'] = f"http://{proxy_url}"
                os.environ['https_proxy'] = f"http://{proxy_url}"
                os.environ['HTTP_PROXY'] = f"http://{proxy_url}"
                os.environ['HTTPS_PROXY'] = f"http://{proxy_url}"
            
            print("[ProxyLauncher] System proxy configured successfully")
            return True
            
        except Exception as e:
            print(f"[ProxyLauncher] Error configuring system proxy: {e}")
            return False
    
    def disable_system_proxy(self) -> bool:
        """Disable system-wide proxy configuration."""
        try:
            if self.platform == "windows":
                cmd = 'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings" /v ProxyEnable /t REG_DWORD /d 0 /f'
                subprocess.run(cmd, shell=True, check=True)
                
            elif self.platform == "darwin":  # macOS
                result = subprocess.run(['networksetup', '-listallnetworkservices'], 
                                      capture_output=True, text=True)
                services = result.stdout.strip().split('\n')[1:]
                
                for service in services:
                    if service.startswith('*'):
                        continue
                    subprocess.run(['networksetup', '-setwebproxystate', service, 'off'], check=False)
                    subprocess.run(['networksetup', '-setsecurewebproxystate', service, 'off'], check=False)
                
            else:  # Linux
                for var in ['http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY']:
                    os.environ.pop(var, None)
            
            print("[ProxyLauncher] System proxy disabled")
            return True
            
        except Exception as e:
            print(f"[ProxyLauncher] Error disabling system proxy: {e}")
            return False
    
    async def start_poisoning(self):
        """Start the poisoning campaign in the background."""
        print("[ProxyLauncher] Starting poisoning campaign...")
        self.stats['poisoning_active'] = True
        
        # Run poisoning in background
        self.poisoning_task = asyncio.create_task(
            self.request_generator.run_poisoning_campaign(duration_seconds=3600)
        )
    
    async def run(self, mode: str = "browser"):
        """
        Main execution method.
        
        Args:
            mode: "browser" for protected browser, "system" for system-wide proxy
        """
        print(f"[ProxyLauncher] Starting Styx in {mode} mode...")
        
        # Start proxy server
        await self.start_proxy()
        await asyncio.sleep(2)  # Let proxy initialize
        
        # Launch appropriate mode
        if mode == "browser":
            success = self.launch_protected_browser()
        elif mode == "system":
            success = self.configure_system_proxy()
        else:
            print(f"[ProxyLauncher] Unknown mode: {mode}")
            return
        
        if not success:
            print("[ProxyLauncher] Failed to start proxy mode")
            return
        
        # Start poisoning after collecting some data
        print("[ProxyLauncher] Waiting 30 seconds to collect tracker data...")
        await asyncio.sleep(30)
        
        # Start poisoning campaign
        await self.start_poisoning()
        
        # Monitor and report statistics
        try:
            while True:
                await asyncio.sleep(10)
                self.report_statistics()
                
        except KeyboardInterrupt:
            print("\n[ProxyLauncher] Shutting down...")
            await self.cleanup()
    
    def report_statistics(self):
        """Report current statistics."""
        stats = {
            'mode': self.mode,
            'intercepted': self.addon.intercept_count,
            'tracker_stats': self.feature_extractor.get_tracker_statistics(),
            'poisoning_stats': self.request_generator.get_statistics(),
            'system_resources': self.optimization_manager.get_system_usage()
        }
        
        print("\n" + "="*50)
        print(f"[Styx Status] Mode: {stats['mode']}")
        print(f"  Intercepted: {stats['intercepted']} requests")
        print(f"  Trackers: {stats['tracker_stats']['total_trackers']} detected")
        print(f"  Poisoned: {stats['poisoning_stats']['requests_sent']} requests sent")
        cpu, mem = stats['system_resources']
        print(f"  System: CPU {cpu:.1f}% | Memory {mem:.1f}%")
        print("="*50)
    
    async def cleanup(self):
        """Clean up resources."""
        print("[ProxyLauncher] Cleaning up...")
        
        # Stop poisoning
        if self.poisoning_task:
            self.poisoning_task.cancel()
        
        # Stop browser
        if self.browser_process:
            self.browser_process.terminate()
        
        # Disable system proxy if it was enabled
        if self.mode == "system_wide":
            self.disable_system_proxy()
        
        # Clean up request generator
        await self.request_generator.cleanup()
        
        print("[ProxyLauncher] Cleanup complete")


# Main execution
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Styx Proxy Launcher")
    parser.add_argument("--mode", choices=["browser", "system"], 
                       default="browser",
                       help="Proxy mode: 'browser' for protected browser, 'system' for system-wide")
    parser.add_argument("--port", type=int, default=8080,
                       help="Proxy port (default: 8080)")
    
    args = parser.parse_args()
    
    launcher = ProxyLauncher(port=args.port)
    
    try:
        asyncio.run(launcher.run(mode=args.mode))
    except KeyboardInterrupt:
        print("\n[ProxyLauncher] Interrupted by user")
        asyncio.run(launcher.cleanup())
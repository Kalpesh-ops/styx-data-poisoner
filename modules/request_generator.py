"""
request_generator.py
Replays recorded traffic with intelligent poisoning applied.
Uses recorded traffic patterns rather than generating synthetic requests.
"""

import asyncio
import aiohttp
import random
import json
import sqlite3
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import numpy as np
from urllib.parse import urlencode, urlparse
import sys
import os
import logging

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from optimization_manager import OptimizationManager
from text_poisoner import TextPoisoner

class ResponsePoisoner:
    """
    Replays recorded HTTP traffic with intelligent poisoning applied.
    Operates on real traffic patterns for maximum effectiveness.
    """
    
    def __init__(self, traffic_db: str = "all_traffic.db", poison_log_callback=None, optimizer=None):
        self.traffic_db = traffic_db
        self.text_poisoner = TextPoisoner()
        self.optimization_manager = OptimizationManager(cpu_threshold=70.0, memory_threshold=75.0)
        self.poison_log_callback = poison_log_callback  # For Flask integration
        self.session = None
        self.active = False

        self.timeout = 15.0
        self.traffic_data = []
        self.logger = logging.getLogger(__name__)
        self.poison_log_callback = poison_log_callback
        self.optimizer = optimizer or OptimizationManager()

        self.live_stats = {
            "requests_replayed": 0,
            "successful_poisons": 0,
            "failed_requests": 0,
            "domains_targeted": set()
        }
        
        # Poisoning strategies with weights
        self.poisoning_strategies = {
            'semantic_shift': 0.3,      # Change meaning while preserving structure
            'parameter_corruption': 0.25,  # Corrupt tracking parameters
            'header_spoofing': 0.2,     # Spoof identifying headers
            'temporal_distortion': 0.15, # Time-based confusion
            'feature_flooding': 0.1     # Overwhelming with variations
        }
        
        # Request timing patterns for realistic replay
        self.timing_patterns = {
            'burst': (0.1, 0.3),        # Quick succession
            'steady': (1.0, 3.0),       # Regular intervals
            'random': (0.5, 10.0),      # Random intervals
            'organic': (2.0, 30.0)      # Human-like timing
        }
        
        self.statistics = {
            'requests_replayed': 0,
            'successful_poisons': 0,
            'failed_requests': 0,
            'strategies_used': {strategy: 0 for strategy in self.poisoning_strategies},
            'domains_targeted': set(),
            'session_start': None
        }
        
        # Set up logging
        self.logger = logging.getLogger(__name__)
    
    def log_action(self, message: str, level: str = 'info'):
        """Log action and optionally send to Flask frontend."""
        self.logger.info(message)
        if self.poison_log_callback:
            self.poison_log_callback(message, level)
    
    async def initialize(self):
        """Initialize async HTTP session."""
        timeout = aiohttp.ClientTimeout(total=15)
        connector = aiohttp.TCPConnector(
            limit=50, 
            limit_per_host=10,
            ssl=False  # Skip SSL verification for poisoning
        )
        self.session = aiohttp.ClientSession(
            timeout=timeout,
            connector=connector
        )
        self.statistics['session_start'] = datetime.now()
        self.log_action("[ResponsePoisoner] Session initialized")
    
    async def cleanup(self):
        """Cleanup async resources."""
        if self.session:
            await self.session.close()
        self.log_action("[ResponsePoisoner] Session cleaned up")
    
    def load_poisonable_traffic(self, limit: int = 100, min_priority: float = 1.0) -> List[Dict]:
        """Load traffic entries suitable for poisoned replay."""
        try:
            conn = sqlite3.connect(self.traffic_db)
            c = conn.cursor()
            
            # Get recent high-priority traffic
            cutoff_time = (datetime.now() - timedelta(hours=24)).timestamp()
            
            c.execute('''SELECT domain, full_url, method, headers, query_params, post_data, 
                               poisoning_priority, timestamp, tracker_category
                        FROM all_traffic 
                        WHERE poisoning_priority >= ? 
                        AND timestamp >= ?
                        AND domain IS NOT NULL
                        ORDER BY poisoning_priority DESC, timestamp DESC 
                        LIMIT ?''', (min_priority, cutoff_time, limit))
            
            traffic_entries = []
            for row in c.fetchall():
                entry = {
                    'domain': row[0],
                    'full_url': row[1],
                    'method': row[2],
                    'headers': json.loads(row[3]) if row[3] else {},
                    'query_params': json.loads(row[4]) if row[4] else {},
                    'post_data': row[5],
                    'poisoning_priority': row[6],
                    'timestamp': row[7],
                    'tracker_category': row[8]
                }
                traffic_entries.append(entry)
            
            conn.close()
            self.log_action(f"[ResponsePoisoner] Loaded {len(traffic_entries)} traffic entries for poisoning")
            return traffic_entries
            
        except Exception as e:
            self.log_action(f"[ResponsePoisoner] Error loading traffic: {e}", 'error')
            return []
    
    def select_poisoning_strategy(self, traffic_entry: Dict) -> str:
        """Select optimal poisoning strategy based on traffic characteristics."""
        # Weighted random selection based on traffic type
        if traffic_entry.get('tracker_category') == 'analytics':
            # Analytics trackers - prefer parameter corruption
            weights = {'parameter_corruption': 0.5, 'semantic_shift': 0.3, 'header_spoofing': 0.2}
        elif traffic_entry.get('tracker_category') == 'advertising':
            # Ad trackers - prefer semantic shift
            weights = {'semantic_shift': 0.4, 'parameter_corruption': 0.3, 'feature_flooding': 0.3}
        elif traffic_entry.get('post_data'):
            # POST requests - prefer semantic shift
            weights = {'semantic_shift': 0.6, 'parameter_corruption': 0.4}
        else:
            # Default distribution
            weights = self.poisoning_strategies
        
        strategies = list(weights.keys())
        probabilities = list(weights.values())
        return np.random.choice(strategies, p=probabilities)
    
    def apply_semantic_shift(self, original: Dict) -> Dict:
        """Apply semantic poisoning while preserving request structure."""
        poisoned = original.copy()
        
        # Poison headers with semantic meaning
        if 'headers' in poisoned:
            headers = poisoned['headers'].copy()
            
            if 'user-agent' in headers:
                original_ua = headers['user-agent']
                poisoned_ua = self.text_poisoner.poison_text(original_ua)
                headers['user-agent'] = poisoned_ua
                self.log_action(f"[Semantic] User-Agent: {original_ua[:50]}... -> {poisoned_ua[:50]}...")
            
            if 'referer' in headers:
                original_ref = headers['referer']
                poisoned_ref = self.text_poisoner.poison_text(original_ref)
                headers['referer'] = poisoned_ref
                self.log_action(f"[Semantic] Referer poisoned")
            
            poisoned['headers'] = headers
        
        # Poison POST data semantically
        if poisoned.get('post_data'):
            original_post = poisoned['post_data']
            poisoned_post = self.text_poisoner.poison_text(original_post)
            poisoned['post_data'] = poisoned_post
            self.log_action(f"[Semantic] POST data: {len(original_post)} -> {len(poisoned_post)} chars")
        
        return poisoned
    
    def apply_parameter_corruption(self, original: Dict) -> Dict:
        """Corrupt tracking parameters with targeted poisoning."""
        poisoned = original.copy()
        
        if 'query_params' in poisoned:
            params = poisoned['query_params'].copy()
            
            # Target tracking parameters specifically
            tracking_params = ['utm_source', 'utm_medium', 'utm_campaign', 'gclid', 'fbclid', '_ga', 'ref']
            
            for param, values in list(params.items()):
                if any(param.lower().startswith(tp) for tp in tracking_params):
                    if isinstance(values, list):
                        poisoned_values = []
                        for value in values:
                            poisoned_val = self.text_poisoner.poison_text(str(value))
                            poisoned_values.append(poisoned_val)
                        params[param] = poisoned_values
                        self.log_action(f"[ParamCorrupt] {param}: {values} -> {poisoned_values}")
                    else:
                        poisoned_val = self.text_poisoner.poison_text(str(values))
                        params[param] = poisoned_val
                        self.log_action(f"[ParamCorrupt] {param}: {values} -> {poisoned_val}")
            
            poisoned['query_params'] = params
            
            # Rebuild URL with poisoned parameters
            parsed = urlparse(original['full_url'])
            if params:
                query_string = urlencode(params, doseq=True)
                poisoned['full_url'] = f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{query_string}"
        
        return poisoned
    
    def apply_header_spoofing(self, original: Dict) -> Dict:
        """Spoof identifying headers to confuse fingerprinting."""
        poisoned = original.copy()
        
        if 'headers' in poisoned:
            headers = poisoned['headers'].copy()
            
            # Spoof common fingerprinting headers
            spoofing_options = {
                'accept-language': ['en-US,en;q=0.9', 'zh-CN,zh;q=0.9', 'es-ES,es;q=0.9', 'fr-FR,fr;q=0.9'],
                'accept-encoding': ['gzip, deflate, br', 'gzip, deflate', 'identity'],
                'dnt': ['1', '0'],
                'sec-ch-ua-platform': ['"Windows"', '"macOS"', '"Linux"'],
                'sec-ch-ua-mobile': ['?0', '?1']
            }
            
            for header, options in spoofing_options.items():
                if header in headers:
                    headers[header] = random.choice(options)
                    self.log_action(f"[HeaderSpoof] {header} spoofed")
            
            # Add misleading headers
            misleading_headers = {
                'x-forwarded-for': f"{random.randint(1,255)}.{random.randint(1,255)}.{random.randint(1,255)}.{random.randint(1,255)}",
                'x-real-ip': f"{random.randint(1,255)}.{random.randint(1,255)}.{random.randint(1,255)}.{random.randint(1,255)}"
            }
            
            for header, value in misleading_headers.items():
                headers[header] = value
                self.log_action(f"[HeaderSpoof] Added {header}: {value}")
            
            poisoned['headers'] = headers
        
        return poisoned
    
    def apply_temporal_distortion(self, original: Dict) -> Dict:
        """Apply temporal distortion to timing-sensitive parameters."""
        poisoned = original.copy()
        
        # Distort timestamp-based parameters
        current_time = int(datetime.now().timestamp())
        distortion_options = [
            current_time - random.randint(3600, 86400),  # 1-24 hours ago
            current_time + random.randint(3600, 86400),  # 1-24 hours future
            1577836800 + random.randint(0, 63072000),    # Random 2020-2022
        ]
        
        if 'query_params' in poisoned:
            params = poisoned['query_params'].copy()
            
            # Look for timestamp-like parameters
            timestamp_indicators = ['timestamp', 'ts', 'time', '_t', 'date']
            
            for param, values in params.items():
                if any(indicator in param.lower() for indicator in timestamp_indicators):
                    distorted_time = random.choice(distortion_options)
                    if isinstance(values, list):
                        params[param] = [str(distorted_time)]
                    else:
                        params[param] = str(distorted_time)
                    self.log_action(f"[TemporalDistort] {param}: time distorted to {distorted_time}")
            
            poisoned['query_params'] = params
        
        return poisoned
    
    def apply_feature_flooding(self, original: Dict) -> List[Dict]:
        """Generate multiple variations of the same request for flooding."""
        variations = []
        base_request = original.copy()
        
        # Generate 3-7 variations
        num_variations = random.randint(3, 7)
        
        for i in range(num_variations):
            variation = base_request.copy()
            
            # Apply random combination of light poisoning
            if random.random() < 0.6:  # 60% chance to modify headers
                variation = self.apply_header_spoofing(variation)
            
            if random.random() < 0.4:  # 40% chance to modify parameters
                variation = self.apply_parameter_corruption(variation)
            
            # Add variation identifier to distinguish requests
            if 'query_params' in variation:
                params = variation['query_params'].copy()
                params[f'_var'] = [str(i)]
                variation['query_params'] = params
            
            variations.append(variation)
        
        self.log_action(f"[FeatureFlood] Generated {len(variations)} variations")
        return variations
    
    async def replay_poisoned_request(self, traffic_entry: Dict, strategy: str) -> bool:
        """Replay a single request with applied poisoning strategy."""
        try:
            # Check system resources
            if self.optimization_manager.should_throttle():
                await asyncio.sleep(0.5)
                return False
            
            # Apply selected poisoning strategy
            if strategy == 'semantic_shift':
                poisoned_request = self.apply_semantic_shift(traffic_entry)
                requests_to_send = [poisoned_request]
            elif strategy == 'parameter_corruption':
                poisoned_request = self.apply_parameter_corruption(traffic_entry)
                requests_to_send = [poisoned_request]
            elif strategy == 'header_spoofing':
                poisoned_request = self.apply_header_spoofing(traffic_entry)
                requests_to_send = [poisoned_request]
            elif strategy == 'temporal_distortion':
                poisoned_request = self.apply_temporal_distortion(traffic_entry)
                requests_to_send = [poisoned_request]
            elif strategy == 'feature_flooding':
                requests_to_send = self.apply_feature_flooding(traffic_entry)
            else:
                # Fallback to semantic shift
                poisoned_request = self.apply_semantic_shift(traffic_entry)
                requests_to_send = [poisoned_request]

            # --- ADD THIS SECTION for live stats ---
            self.live_stats["requests_replayed"] += len(requests_to_send)
            self.live_stats["domains_targeted"].add(traffic_entry.get("domain", "unknown"))

            # Send all request variations
            success_count = 0
            for poisoned_request in requests_to_send:
                success = await self.send_single_request(poisoned_request)
                if success:
                    success_count += 1

            # Update statistics
            self.statistics['requests_replayed'] += len(requests_to_send)
            self.statistics['successful_poisons'] += success_count
            self.statistics['strategies_used'][strategy] += 1
            self.statistics['domains_targeted'].add(traffic_entry['domain'])
            
            return success_count > 0
            
        except Exception as e:
            self.log_action(f"[ResponsePoisoner] Error replaying request: {e}", 'error')
            self.live_stats["failed_requests"] += 1
            self.statistics['failed_requests'] += 1
            return False
    
    async def send_single_request(self, request_data: Dict) -> bool:
        """Send a single poisoned HTTP request."""
        try:
            # Prepare the request parameters
            method = request_data.get('method', 'GET').upper()
            url = request_data.get('full_url')
            headers = request_data.get('headers', {})
            params = request_data.get('query_params', {})
            data = request_data.get('post_data', None)

            request_params = {
                'url': url,
                'headers': headers,
                'params': params
            }
            if method == 'POST' and data is not None:
                request_params['data'] = data

            # Send request based on method
            if method == 'GET':
                async with self.session.get(**request_params) as response:
                    await response.text()  # Consume response
                    if response.status < 400:
                        # --- ADD LIVE STAT UPDATE ---
                        self.live_stats["successful_poisons"] += 1
                        return True
                    else:
                        # --- ADD LIVE STAT UPDATE ---
                        self.live_stats["failed_requests"] += 1
                        return False
            elif method == 'POST':
                async with self.session.post(**request_params) as response:
                    await response.text()
                    if response.status < 400:
                        # --- ADD LIVE STAT UPDATE ---
                        self.live_stats["successful_poisons"] += 1
                        return True
                    else:
                        # --- ADD LIVE STAT UPDATE ---
                        self.live_stats["failed_requests"] += 1
                        return False
            # ... (your code for other methods would follow the same pattern) ...
                    
        except asyncio.TimeoutError:
            self.log_action("[ResponsePoisoner] Request timeout", 'warning')
            # --- ADD LIVE STAT UPDATE ---
            self.live_stats["failed_requests"] += 1
            return False
        except Exception as e:
            self.log_action(f"[ResponsePoisoner] Request failed: {str(e)[:100]}...", 'warning')
            # --- ADD LIVE STAT UPDATE ---
            self.live_stats["failed_requests"] += 1
            return False    
        
    async def run_poisoning_campaign(self, duration_minutes: int = 30, timing_pattern: str = 'steady'):
        """
        Run a poisoning campaign replaying recorded traffic.
        
        Args:
            duration_minutes: How long to run the campaign
            timing_pattern: 'burst', 'steady', 'random', or 'organic'
        """
        self.active = True
        self.log_action(f"[ResponsePoisoner] Starting {duration_minutes}-minute campaign with {timing_pattern} timing")
        
        await self.initialize()
        
        start_time = datetime.now()
        end_time = start_time + timedelta(minutes=duration_minutes)
        
        # Get timing pattern
        min_delay, max_delay = self.timing_patterns.get(timing_pattern, self.timing_patterns['steady'])

        # Reset live stats at the beginning of every new campaign.
        self.live_stats = {
            "requests_replayed": 0,
            "successful_poisons": 0,
            "failed_requests": 0,
            "domains_targeted": set()
        }
        
        try:
            while self.active and datetime.now() < end_time:
                # Load fresh traffic batch
                traffic_batch = self.load_poisonable_traffic(limit=50)
                
                if not traffic_batch:
                    self.log_action("[ResponsePoisoner] No poisonable traffic found, waiting...", 'warning')
                    await asyncio.sleep(10)
                    continue
                
                # Process traffic batch
                for traffic_entry in traffic_batch:
                    if not self.active or datetime.now() >= end_time:
                        break
                    
                    # Select poisoning strategy
                    strategy = self.select_poisoning_strategy(traffic_entry)
                    
                    # Replay with poisoning
                    await self.replay_poisoned_request(traffic_entry, strategy)
                    
                    # Apply timing delay
                    delay = random.uniform(min_delay, max_delay)
                    await asyncio.sleep(delay)
                
                # Log progress every 100 requests
                if self.statistics['requests_replayed'] % 100 == 0:
                    self.log_campaign_progress()
                    
        except KeyboardInterrupt:
            self.log_action("[ResponsePoisoner] Campaign interrupted by user")
        finally:
            self.active = False
            await self.cleanup()
            self.log_final_statistics()
    
    def log_campaign_progress(self):
        """Log current campaign progress."""
        stats = self.statistics
        total = stats['requests_replayed']
        success_rate = (stats['successful_poisons'] / max(total, 1)) * 100
        
        self.log_action(f"[Campaign] Replayed: {total} | Success: {success_rate:.1f}% | Domains: {len(stats['domains_targeted'])}")
    
    def log_final_statistics(self):
        """Log final campaign statistics."""
        stats = self.statistics
        duration = (datetime.now() - stats['session_start']).total_seconds() / 60
        
        self.log_action("=== CAMPAIGN COMPLETE ===")
        self.log_action(f"Duration: {duration:.1f} minutes")
        self.log_action(f"Requests Replayed: {stats['requests_replayed']}")
        self.log_action(f"Successful Poisons: {stats['successful_poisons']}")
        self.log_action(f"Failed Requests: {stats['failed_requests']}")
        self.log_action(f"Unique Domains Targeted: {len(stats['domains_targeted'])}")
        
        self.log_action("Strategy Distribution:")
        for strategy, count in stats['strategies_used'].items():
            if count > 0:
                self.log_action(f"  {strategy}: {count}")
    
    def get_statistics(self) -> Dict:
        """Get current live statistics."""
        stats_copy = self.live_stats.copy()
        stats_copy["domains_targeted"] = len(stats_copy["domains_targeted"])
        return stats_copy

# Standalone CLI execution
if __name__ == "__main__":
    
    # This configures the root logger to correctly handle and display
    # Unicode characters like the ones from your text poisoner.
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler("poisoner_debug.log", encoding='utf-8'), # Log to a file
            logging.StreamHandler() # Log to console (respects terminal settings)
        ]
    )
    
    import argparse
    
    parser = argparse.ArgumentParser(description="Styx Response Poisoner - Intelligent Traffic Replay")
    parser.add_argument("--duration", type=int, default=30, help="Campaign duration in minutes")
    parser.add_argument("--timing", choices=['burst', 'steady', 'random', 'organic'], 
                       default='steady', help="Timing pattern for requests")
    parser.add_argument("--min-priority", type=float, default=1.0, 
                       help="Minimum poisoning priority for traffic selection")
    parser.add_argument("--preview", action="store_true", 
                       help="Preview poisoning without sending requests")
    
    args = parser.parse_args()
    
    async def main():
        poisoner = ResponsePoisoner()
        
        if args.preview:
            print("=== POISONING PREVIEW MODE ===")
            traffic_batch = poisoner.load_poisonable_traffic(limit=5, min_priority=args.min_priority)
            
            for i, traffic in enumerate(traffic_batch, 1):
                print(f"\n--- Request {i} ---")
                print(f"Domain: {traffic['domain']}")
                print(f"URL: {traffic['full_url']}")
                print(f"Priority: {traffic['poisoning_priority']:.2f}")
                
                strategy = poisoner.select_poisoning_strategy(traffic)
                print(f"Selected Strategy: {strategy}")
                
                # Apply strategy (without sending)
                if strategy == 'semantic_shift':
                    poisoned = poisoner.apply_semantic_shift(traffic)
                elif strategy == 'parameter_corruption':
                    poisoned = poisoner.apply_parameter_corruption(traffic)
                elif strategy == 'header_spoofing':
                    poisoned = poisoner.apply_header_spoofing(traffic)
                elif strategy == 'temporal_distortion':
                    poisoned = poisoner.apply_temporal_distortion(traffic)
                else:
                    poisoned = poisoner.apply_semantic_shift(traffic)
                
                print(f"Poisoned URL: {poisoned['full_url']}")
        else:
            print(f"Starting {args.duration}-minute poisoning campaign with {args.timing} timing...")
            await poisoner.run_poisoning_campaign(
                duration_minutes=args.duration,
                timing_pattern=args.timing
            )
    
    asyncio.run(main())
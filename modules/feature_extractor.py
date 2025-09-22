"""
feature_extractor.py
Records ALL HTTP traffic and identifies features for targeted poisoning.
Operates at the network level with universal traffic capture.
"""

import json
import sqlite3
import hashlib
import re
from urllib.parse import urlparse, parse_qs, urlencode
from datetime import datetime
from collections import defaultdict
from typing import Dict, List, Set, Tuple, Optional
import numpy as np
from modules.text_poisoner import TextPoisoner

class FeatureExtractor:
    """
    Records ALL HTTP traffic and extracts features for selective poisoning.
    No longer limited to known tracker domains.
    """
    
    def __init__(self, db_path: str = "all_traffic.db"):
        self.db_path = db_path
        self.text_poisoner = TextPoisoner()
        self.init_database()
        
        # Known tracker patterns for priority scoring
        self.tracker_indicators = {
            'analytics': ['analytics', 'tracking', 'stats', 'metrics', 'collect'],
            'advertising': ['ads', 'doubleclick', 'adsystem', 'adnxs', 'googlesyndication'],
            'social': ['facebook.com/tr', 'twitter.com/i', 'linkedin.com/px'],
            'fingerprinting': ['fingerprint', 'canvas', 'webgl', 'audio'],
            'cdns': ['cloudflare', 'akamai', 'fastly', 'amazonaws']
        }
        
        # Feature importance weights
        self.feature_weights = {
            'user_agent': 0.9,
            'cookie': 0.8,
            'referer': 0.7,
            'query_param': 0.6,
            'post_data': 0.8,
            'content_type': 0.5,
            'x_forwarded_for': 0.4,
            'authorization': 0.9
        }
        
        self.session_traffic = defaultdict(list)
        
    def init_database(self):
        """Initialize database for ALL traffic storage."""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        # Main traffic table - records everything
        c.execute('''CREATE TABLE IF NOT EXISTS all_traffic
                    (id INTEGER PRIMARY KEY AUTOINCREMENT,
                     timestamp REAL,
                     domain TEXT,
                     full_url TEXT,
                     method TEXT,
                     headers TEXT,
                     query_params TEXT,
                     post_data TEXT,
                     response_code INTEGER,
                     content_type TEXT,
                     is_tracker INTEGER DEFAULT 0,
                     tracker_category TEXT,
                     poisoning_priority REAL DEFAULT 0.0)''')
        
        # Extracted features for poisoning targets
        c.execute('''CREATE TABLE IF NOT EXISTS poisoning_targets
                    (id INTEGER PRIMARY KEY AUTOINCREMENT,
                     domain TEXT,
                     url_pattern TEXT,
                     feature_type TEXT,
                     feature_key TEXT,
                     original_value TEXT,
                     poisoned_value TEXT,
                     poison_method TEXT,
                     effectiveness_score REAL,
                     last_used REAL)''')
        
        # Performance indices
        c.execute('''CREATE INDEX IF NOT EXISTS idx_domain ON all_traffic(domain)''')
        c.execute('''CREATE INDEX IF NOT EXISTS idx_timestamp ON all_traffic(timestamp)''')
        c.execute('''CREATE INDEX IF NOT EXISTS idx_poisoning_priority ON all_traffic(poisoning_priority DESC)''')
        c.execute('''CREATE INDEX IF NOT EXISTS idx_targets_domain ON poisoning_targets(domain)''')
        
        conn.commit()
        conn.close()
    
    def extract_all_features(self, flow_data: Dict) -> Dict:
        """
        Extract features from ANY HTTP request - not just trackers.
        Universal traffic recording with intelligent categorization.
        """
        features = {
            'timestamp': datetime.now().timestamp(),
            'domain': None,
            'full_url': None,
            'method': 'GET',
            'headers': {},
            'query_params': {},
            'post_data': None,
            'response_code': None,
            'content_type': None,
            'is_tracker': False,
            'tracker_category': None,
            'poisoning_priority': 0.0
        }
        
        # Parse URL components
        url = flow_data.get('url', '')
        parsed_url = urlparse(url)
        features['domain'] = parsed_url.netloc
        features['full_url'] = url
        features['method'] = flow_data.get('method', 'GET')
        
        # Extract all headers
        headers = flow_data.get('headers', {})
        features['headers'] = headers
        
        # Extract query parameters
        if parsed_url.query:
            features['query_params'] = parse_qs(parsed_url.query)
        
        # Extract POST data if present
        if 'post_data' in flow_data:
            features['post_data'] = flow_data['post_data']
        
        # Response metadata
        features['response_code'] = flow_data.get('response_code')
        features['content_type'] = headers.get('content-type', '')
        
        # Identify tracker characteristics
        self.classify_request(features)
        
        # Calculate poisoning priority
        features['poisoning_priority'] = self.calculate_poisoning_priority(features)
        
        return features
    
    def classify_request(self, features: Dict):
        """
        Classify request as tracker/non-tracker and assign category.
        Uses pattern matching rather than domain whitelist.
        """
        url = features['full_url'].lower()
        domain = features['domain'].lower()
        
        # Check for tracker indicators
        for category, patterns in self.tracker_indicators.items():
            if any(pattern in url or pattern in domain for pattern in patterns):
                features['is_tracker'] = True
                features['tracker_category'] = category
                return
        
        # Check for tracking-like query parameters
        tracking_params = ['utm_', 'gclid', 'fbclid', '_ga', 'sessionid', 'userid']
        query_params = features.get('query_params', {})
        if any(param.lower().startswith(tp) for param in query_params.keys() for tp in tracking_params):
            features['is_tracker'] = True
            features['tracker_category'] = 'parameter_tracking'
    
    def calculate_poisoning_priority(self, features: Dict) -> float:
        """
        Calculate how valuable this request is for poisoning.
        Higher score = higher priority for response poisoning.
        """
        priority = 0.0
        
        # Base priority for trackers
        if features['is_tracker']:
            priority += 2.0
        
        # Header analysis
        headers = features.get('headers', {})
        for header, value in headers.items():
            header_lower = header.lower()
            if header_lower in self.feature_weights:
                weight = self.feature_weights[header_lower]
                # Add entropy bonus
                entropy = self.calculate_string_entropy(str(value))
                priority += weight * (entropy / 8.0)  # Normalize entropy
        
        # Query parameter analysis
        query_params = features.get('query_params', {})
        for param, values in query_params.items():
            if 'query_param' in self.feature_weights:
                weight = self.feature_weights['query_param']
                entropy = self.calculate_string_entropy(str(values))
                priority += weight * (entropy / 8.0)
        
        # POST data analysis
        if features.get('post_data'):
            post_entropy = self.calculate_string_entropy(features['post_data'])
            priority += self.feature_weights.get('post_data', 0.8) * (post_entropy / 8.0)
        
        return min(priority, 10.0)  # Cap at 10.0
    
    def calculate_string_entropy(self, text: str) -> float:
        """Calculate Shannon entropy of a string."""
        if not text:
            return 0.0
        
        char_freq = defaultdict(int)
        for char in text:
            char_freq[char] += 1
        
        entropy = 0.0
        text_len = len(text)
        for count in char_freq.values():
            prob = count / text_len
            entropy -= prob * np.log2(prob)
        
        return entropy
    
    def store_traffic(self, features: Dict):
        """Store traffic data in universal database."""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        c.execute('''INSERT INTO all_traffic
                    (timestamp, domain, full_url, method, headers, query_params, 
                     post_data, response_code, content_type, is_tracker, 
                     tracker_category, poisoning_priority)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                 (features['timestamp'], features['domain'], features['full_url'],
                  features['method'], json.dumps(features['headers']),
                  json.dumps(features['query_params']), features.get('post_data'),
                  features.get('response_code'), features.get('content_type'),
                  int(features['is_tracker']), features.get('tracker_category'),
                  features['poisoning_priority']))
        
        conn.commit()
        conn.close()
    
    def generate_poisoned_response(self, original_features: Dict) -> Dict:
        """
        Generate poisoned version of request for replay.
        Uses text_poisoner for intelligent content modification.
        """
        poisoned = original_features.copy()
        poison_log = []
        
        # Poison headers
        poisoned_headers = {}
        for header, value in original_features.get('headers', {}).items():
            if header.lower() in ['user-agent', 'referer', 'accept-language']:
                poisoned_value = self.text_poisoner.poison_text(str(value))
                poisoned_headers[header] = poisoned_value
                poison_log.append(f"Header {header}: {value[:50]}... -> {poisoned_value[:50]}...")
            else:
                poisoned_headers[header] = value
        
        poisoned['headers'] = poisoned_headers
        
        # Poison query parameters
        poisoned_params = {}
        for param, values in original_features.get('query_params', {}).items():
            if isinstance(values, list):
                poisoned_values = []
                for value in values:
                    if self.should_poison_param(param):
                        poisoned_val = self.text_poisoner.poison_text(str(value))
                        poisoned_values.append(poisoned_val)
                        poison_log.append(f"Param {param}: {value} -> {poisoned_val}")
                    else:
                        poisoned_values.append(value)
                poisoned_params[param] = poisoned_values
            else:
                if self.should_poison_param(param):
                    poisoned_val = self.text_poisoner.poison_text(str(values))
                    poisoned_params[param] = poisoned_val
                    poison_log.append(f"Param {param}: {values} -> {poisoned_val}")
                else:
                    poisoned_params[param] = values
        
        poisoned['query_params'] = poisoned_params
        
        # Poison POST data
        if original_features.get('post_data'):
            original_post = original_features['post_data']
            poisoned_post = self.text_poisoner.poison_text(original_post)
            poisoned['post_data'] = poisoned_post
            poison_log.append(f"POST data poisoned: {len(original_post)} -> {len(poisoned_post)} chars")
        
        # Reconstruct poisoned URL
        parsed = urlparse(original_features['full_url'])
        if poisoned_params:
            query_string = urlencode(poisoned_params, doseq=True)
            poisoned_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{query_string}"
        else:
            poisoned_url = original_features['full_url']
        
        poisoned['full_url'] = poisoned_url
        poisoned['poison_log'] = poison_log
        
        return poisoned
    
    def should_poison_param(self, param: str) -> bool:
        """Determine if parameter should be poisoned based on name."""
        poison_targets = ['utm_', 'gclid', 'fbclid', '_ga', 'sessionid', 'userid', 'ref', 'campaign']
        return any(param.lower().startswith(target) for target in poison_targets)
    
    def get_high_priority_traffic(self, limit: int = 50, min_priority: float = 1.0) -> List[Dict]:
        """Get traffic entries suitable for poisoning replay."""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        c.execute('''SELECT domain, full_url, method, headers, query_params, post_data, 
                           poisoning_priority, timestamp
                    FROM all_traffic 
                    WHERE poisoning_priority >= ? 
                    ORDER BY poisoning_priority DESC, timestamp DESC 
                    LIMIT ?''', (min_priority, limit))
        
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
                'timestamp': row[7]
            }
            traffic_entries.append(entry)
        
        conn.close()
        return traffic_entries
    
    def get_traffic_statistics(self) -> Dict:
        """Get comprehensive traffic analysis statistics."""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        stats = {}
        
        # Total requests recorded
        c.execute('SELECT COUNT(*) FROM all_traffic')
        stats['total_requests'] = c.fetchone()[0]
        
        # Tracker vs non-tracker breakdown
        c.execute('SELECT is_tracker, COUNT(*) FROM all_traffic GROUP BY is_tracker')
        tracker_breakdown = dict(c.fetchall())
        stats['tracker_requests'] = tracker_breakdown.get(1, 0)
        stats['non_tracker_requests'] = tracker_breakdown.get(0, 0)
        
        # Top domains by request count
        c.execute('''SELECT domain, COUNT(*) as count 
                    FROM all_traffic 
                    GROUP BY domain 
                    ORDER BY count DESC 
                    LIMIT 10''')
        stats['top_domains'] = [{'domain': row[0], 'count': row[1]} for row in c.fetchall()]
        
        # High priority requests available for poisoning
        c.execute('SELECT COUNT(*) FROM all_traffic WHERE poisoning_priority >= 1.0')
        stats['poisonable_requests'] = c.fetchone()[0]
        
        # Average poisoning priority
        c.execute('SELECT AVG(poisoning_priority) FROM all_traffic WHERE poisoning_priority > 0')
        stats['avg_priority'] = c.fetchone()[0] or 0.0
        
        # Tracker categories
        c.execute('''SELECT tracker_category, COUNT(*) 
                    FROM all_traffic 
                    WHERE is_tracker = 1 AND tracker_category IS NOT NULL
                    GROUP BY tracker_category''')
        stats['tracker_categories'] = dict(c.fetchall())
        
        conn.close()
        return stats

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Styx Feature Extractor - Universal Traffic Analysis")
    parser.add_argument("--analyze", action="store_true", help="Analyze recorded traffic")
    parser.add_argument("--stats", action="store_true", help="Show traffic statistics")
    parser.add_argument("--poison-preview", type=int, default=5, help="Preview N poisoned requests")
    
    args = parser.parse_args()
    
    extractor = FeatureExtractor()
    
    if args.stats:
        stats = extractor.get_traffic_statistics()
        print("\n=== TRAFFIC STATISTICS ===")
        print(f"Total Requests: {stats['total_requests']}")
        print(f"Tracker Requests: {stats['tracker_requests']}")
        print(f"Non-Tracker Requests: {stats['non_tracker_requests']}")
        print(f"Poisonable Requests: {stats['poisonable_requests']}")
        print(f"Average Priority: {stats['avg_priority']:.2f}")
        
        print("\nTop Domains:")
        for domain_stat in stats['top_domains']:
            print(f"  {domain_stat['domain']}: {domain_stat['count']} requests")
        
        print("\nTracker Categories:")
        for category, count in stats['tracker_categories'].items():
            print(f"  {category}: {count} requests")
    
    if args.poison_preview:
        print(f"\n=== POISONING PREVIEW ({args.poison_preview} requests) ===")
        high_priority = extractor.get_high_priority_traffic(limit=args.poison_preview)
        
        for i, traffic in enumerate(high_priority, 1):
            print(f"\n--- Request {i} (Priority: {traffic['poisoning_priority']:.2f}) ---")
            print(f"URL: {traffic['full_url']}")
            
            poisoned = extractor.generate_poisoned_response(traffic)
            print(f"Poisoned URL: {poisoned['full_url']}")
            
            if poisoned.get('poison_log'):
                print("Poisoning Applied:")
                for log_entry in poisoned['poison_log']:
                    print(f"  • {log_entry}")

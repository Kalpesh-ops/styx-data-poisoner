#!/usr/bin/env python3
"""
styx_cli.py
Standalone CLI interface for Styx feature-space poisoning system.
Can operate independently of the Flask frontend.
"""

import asyncio
import argparse
import logging
import sys
import os
import signal
from datetime import datetime
from typing import Optional

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.feature_extractor import FeatureExtractor
from modules.request_generator import ResponsePoisoner
from proxy_launcher import ProxyLauncher
from modules.optimization_manager import OptimizationManager

class StyxCLI:
    """
    Command-line interface for Styx system.
    Provides direct access to all core functionality without Flask.
    """
    
    def __init__(self):
        self.setup_logging()
        self.feature_extractor = FeatureExtractor()
        self.response_poisoner = None
        self.proxy_launcher = None
        self.running = False
        
        # Handle Ctrl+C gracefully
        signal.signal(signal.SIGINT, self.signal_handler)
    
    def setup_logging(self):
        """Setup colored logging for CLI."""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.StreamHandler(sys.stdout)
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def signal_handler(self, signum, frame):
        """Handle Ctrl+C interruption."""
        print("\n[CLI] Shutting down gracefully...")
        self.running = False
        sys.exit(0)
    
    def print_banner(self):
        """Print ASCII banner."""
        banner = """
╔═══════════════════════════════════════════════════════════════╗
║                     STYX FEATURE-SPACE                       ║
║                    POISONING SYSTEM                          ║
║                                                              ║
║              Universal Traffic Analysis &                    ║
║            Intelligent Response Poisoning                    ║
╚═══════════════════════════════════════════════════════════════╝
        """
        print(banner)
    
    def print_help(self):
        """Print available commands."""
        help_text = """
Available Commands:
  analyze       - Analyze recorded traffic and show statistics
  poison        - Run poisoning campaign on recorded traffic
  proxy         - Start proxy server for traffic capture
  extract       - Extract features from recorded traffic
  stats         - Show detailed traffic statistics
  preview       - Preview poisoning without sending requests
  help          - Show this help message
  exit/quit     - Exit the CLI

Usage Examples:
  styx> analyze
  styx> poison --duration 30 --timing steady
  styx> proxy --mode browser --port 8080
  styx> stats --detailed
        """
        print(help_text)
    
    async def cmd_analyze(self, args=None):
        """Analyze recorded traffic."""
        print("\n=== TRAFFIC ANALYSIS ===")
        
        try:
            stats = self.feature_extractor.get_traffic_statistics()
            
            print(f"Total Requests Recorded: {stats['total_requests']}")
            print(f"Tracker Requests: {stats['tracker_requests']}")
            print(f"Non-Tracker Requests: {stats['non_tracker_requests']}")
            print(f"Poisonable Requests: {stats['poisonable_requests']}")
            print(f"Average Priority Score: {stats['avg_priority']:.2f}")
            
            print("\nTop Domains:")
            for domain_info in stats['top_domains'][:5]:
                print(f"  {domain_info['domain']}: {domain_info['count']} requests")
            
            print("\nTracker Categories:")
            for category, count in stats['tracker_categories'].items():
                print(f"  {category}: {count} requests")
            
            if stats['poisonable_requests'] > 0:
                print(f"\n✓ {stats['poisonable_requests']} requests available for poisoning")
            else:
                print("\n⚠ No poisonable traffic found. Run traffic capture first.")
                
        except Exception as e:
            print(f"Error analyzing traffic: {e}")
    
    async def cmd_poison(self, args):
        """Run poisoning campaign."""
        duration = getattr(args, 'duration', 30)
        timing = getattr(args, 'timing', 'steady')
        
        print(f"\n=== STARTING POISONING CAMPAIGN ===")
        print(f"Duration: {duration} minutes")
        print(f"Timing Pattern: {timing}")
        
        try:
            self.response_poisoner = ResponsePoisoner()
            await self.response_poisoner.run_poisoning_campaign(
                duration_minutes=duration,
                timing_pattern=timing
            )
        except KeyboardInterrupt:
            print("\n[CLI] Campaign interrupted by user")
        except Exception as e:
            print(f"Error running poisoning campaign: {e}")
    
    async def cmd_proxy(self, args):
        """Start proxy server."""
        mode = getattr(args, 'mode', 'browser')
        port = getattr(args, 'port', 8080)
        
        print(f"\n=== STARTING PROXY SERVER ===")
        print(f"Mode: {mode}")
        print(f"Port: {port}")
        
        try:
            self.proxy_launcher = ProxyLauncher(port=port)
            await self.proxy_launcher.run(mode=mode)
        except KeyboardInterrupt:
            print("\n[CLI] Proxy stopped by user")
        except Exception as e:
            print(f"Error starting proxy: {e}")
    
    async def cmd_extract(self, args=None):
        """Extract features from recent traffic."""
        print("\n=== FEATURE EXTRACTION ===")
        
        try:
            # Get high-priority traffic for extraction preview
            high_priority = self.feature_extractor.get_high_priority_traffic(limit=10)
            
            if not high_priority:
                print("No high-priority traffic found for extraction")
                return
            
            print(f"Found {len(high_priority)} high-priority traffic entries")
            
            for i, traffic in enumerate(high_priority[:5], 1):
                print(f"\n--- Entry {i} ---")
                print(f"Domain: {traffic['domain']}")
                print(f"URL: {traffic['full_url'][:80]}...")
                print(f"Priority: {traffic['poisoning_priority']:.2f}")
                print(f"Method: {traffic['method']}")
                
                # Show poisoning preview
                poisoned = self.feature_extractor.generate_poisoned_response(traffic)
                if poisoned.get('poison_log'):
                    print("Poisoning Preview:")
                    for log_entry in poisoned['poison_log'][:3]:
                        print(f"  • {log_entry}")
                        
        except Exception as e:
            print(f"Error extracting features: {e}")
    
    async def cmd_stats(self, args):
        """Show detailed statistics."""
        detailed = getattr(args, 'detailed', False)
        
        print("\n=== DETAILED STATISTICS ===")
        
        try:
            stats = self.feature_extractor.get_traffic_statistics()
            
            # Basic stats
            print(f"Database: all_traffic.db")
            print(f"Total Requests: {stats['total_requests']}")
            print(f"Tracker Requests: {stats['tracker_requests']} ({(stats['tracker_requests']/max(stats['total_requests'], 1)*100):.1f}%)")
            print(f"Poisonable Requests: {stats['poisonable_requests']}")
            
            # Detailed breakdown
            if detailed:
                print("\nDomain Breakdown:")
                for domain_info in stats['top_domains']:
                    print(f"  {domain_info['domain']}: {domain_info['count']} requests")
                
                print("\nTracker Category Analysis:")
                for category, count in stats['tracker_categories'].items():
                    percentage = (count / max(stats['tracker_requests'], 1)) * 100
                    print(f"  {category}: {count} ({percentage:.1f}%)")
            
            # System resources
            opt_manager = OptimizationManager()
            cpu, mem = opt_manager.get_system_usage()
            print(f"\nSystem Resources:")
            print(f"  CPU Usage: {cpu:.1f}%")
            print(f"  Memory Usage: {mem:.1f}%")
            
        except Exception as e:
            print(f"Error getting statistics: {e}")
    
    async def cmd_preview(self, args):
        """Preview poisoning without sending requests."""
        limit = getattr(args, 'limit', 5)
        
        print(f"\n=== POISONING PREVIEW ({limit} entries) ===")
        
        try:
            high_priority = self.feature_extractor.get_high_priority_traffic(limit=limit)
            
            if not high_priority:
                print("No traffic available for preview")
                return
            
            for i, traffic in enumerate(high_priority, 1):
                print(f"\n--- Request {i} ---")
                print(f"Domain: {traffic['domain']}")
                print(f"Priority: {traffic['poisoning_priority']:.2f}")
                print(f"Original URL: {traffic['full_url'][:100]}...")
                
                # Generate poisoned version
                poisoned = self.feature_extractor.generate_poisoned_response(traffic)
                print(f"Poisoned URL: {poisoned['full_url'][:100]}...")
                
                if poisoned.get('poison_log'):
                    print("Applied Poisoning:")
                    for log_entry in poisoned['poison_log']:
                        print(f"  • {log_entry}")
                        
        except Exception as e:
            print(f"Error generating preview: {e}")
    
    def parse_command(self, command_line: str):
        """Parse command line input."""
        if not command_line.strip():
            return None, None
        
        parts = command_line.strip().split()
        command = parts[0].lower()
        
        # Create a simple argument namespace
        class Args:
            pass
        
        args = Args()
        
        # Parse simple arguments
        i = 1
        while i < len(parts):
            if parts[i].startswith('--'):
                key = parts[i][2:]
                if i + 1 < len(parts) and not parts[i + 1].startswith('--'):
                    value = parts[i + 1]
                    # Try to convert to appropriate type
                    if value.isdigit():
                        setattr(args, key, int(value))
                    elif value.lower() in ['true', 'false']:
                        setattr(args, key, value.lower() == 'true')
                    else:
                        setattr(args, key, value)
                    i += 2
                else:
                    setattr(args, key, True)
                    i += 1
            else:
                i += 1
        
        return command, args
    
    async def run_interactive(self):
        """Run interactive CLI mode."""
        self.print_banner()
        print("Type 'help' for available commands, 'exit' to quit.\n")
        
        self.running = True
        
        while self.running:
            try:
                command_line = input("styx> ").strip()
                
                if not command_line:
                    continue
                
                command, args = self.parse_command(command_line)
                
                if command in ['exit', 'quit']:
                    break
                elif command == 'help':
                    self.print_help()
                elif command == 'analyze':
                    await self.cmd_analyze(args)
                elif command == 'poison':
                    await self.cmd_poison(args)
                elif command == 'proxy':
                    await self.cmd_proxy(args)
                elif command == 'extract':
                    await self.cmd_extract(args)
                elif command == 'stats':
                    await self.cmd_stats(args)
                elif command == 'preview':
                    await self.cmd_preview(args)
                else:
                    print(f"Unknown command: {command}. Type 'help' for available commands.")
            
            except KeyboardInterrupt:
                print("\nUse 'exit' to quit.")
                continue
            except EOFError:
                break
            except Exception as e:
                print(f"Error: {e}")
        
        print("\n[CLI] Goodbye!")
    
    async def run_command(self, args):
        """Run single command mode."""
        if args.command == 'analyze':
            await self.cmd_analyze()
        elif args.command == 'poison':
            cmd_args = type('Args', (), {
                'duration': args.duration,
                'timing': args.timing
            })()
            await self.cmd_poison(cmd_args)
        elif args.command == 'proxy':
            cmd_args = type('Args', (), {
                'mode': args.mode,
                'port': args.port
            })()
            await self.cmd_proxy(cmd_args)
        elif args.command == 'extract':
            await self.cmd_extract()
        elif args.command == 'stats':
            cmd_args = type('Args', (), {
                'detailed': args.detailed
            })()
            await self.cmd_stats(cmd_args)
        elif args.command == 'preview':
            cmd_args = type('Args', (), {
                'limit': args.limit
            })()
            await self.cmd_preview(cmd_args)

def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Styx Feature-Space Poisoning System - CLI Interface",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python styx_cli.py                          # Interactive mode
  python styx_cli.py analyze                  # Analyze recorded traffic
  python styx_cli.py poison --duration 30    # Run 30-minute poisoning campaign
  python styx_cli.py proxy --mode browser     # Start proxy in browser mode
  python styx_cli.py stats --detailed         # Show detailed statistics
  python styx_cli.py preview --limit 10       # Preview 10 poisoning targets
        """
    )
    
    # Subcommands
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Analyze command
    analyze_parser = subparsers.add_parser('analyze', help='Analyze recorded traffic')
    
    # Poison command
    poison_parser = subparsers.add_parser('poison', help='Run poisoning campaign')
    poison_parser.add_argument('--duration', type=int, default=30, 
                              help='Campaign duration in minutes (default: 30)')
    poison_parser.add_argument('--timing', choices=['burst', 'steady', 'random', 'organic'], 
                              default='steady', help='Request timing pattern (default: steady)')
    
    # Proxy command
    proxy_parser = subparsers.add_parser('proxy', help='Start proxy server')
    proxy_parser.add_argument('--mode', choices=['browser', 'system'], default='browser',
                             help='Proxy mode (default: browser)')
    proxy_parser.add_argument('--port', type=int, default=8080,
                             help='Proxy port (default: 8080)')
    
    # Extract command
    extract_parser = subparsers.add_parser('extract', help='Extract features from traffic')
    
    # Stats command
    stats_parser = subparsers.add_parser('stats', help='Show traffic statistics')
    stats_parser.add_argument('--detailed', action='store_true',
                             help='Show detailed breakdown')
    
    # Preview command
    preview_parser = subparsers.add_parser('preview', help='Preview poisoning targets')
    preview_parser.add_argument('--limit', type=int, default=5,
                               help='Number of entries to preview (default: 5)')
    
    args = parser.parse_args()
    
    cli = StyxCLI()
    
    try:
        if args.command:
            # Single command mode
            asyncio.run(cli.run_command(args))
        else:
            # Interactive mode
            asyncio.run(cli.run_interactive())
    except KeyboardInterrupt:
        print("\n[CLI] Interrupted by user")
    except Exception as e:
        print(f"[CLI] Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
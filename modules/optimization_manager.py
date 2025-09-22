import psutil
import logging

class OptimizationManager:
    """
    Monitors system resources like CPU and memory to prevent the application
    from overwhelming the user's machine.
    """
    def __init__(self, cpu_threshold: float = 80.0, memory_threshold: float = 85.0):
        """
        Initializes the manager with user-defined thresholds.

        Args:
            cpu_threshold (float): The CPU usage percentage at which to throttle.
            memory_threshold (float): The memory usage percentage at which to throttle.
        """
        self.cpu_threshold = cpu_threshold
        self.memory_threshold = memory_threshold
        logging.info(f"Optimizer initialized with CPU threshold: {cpu_threshold}% | Memory threshold: {memory_threshold}%")

    def get_system_usage(self) -> tuple[float, float]:
        """
        Retrieves the current system-wide CPU and memory usage.

        Returns:
            A tuple containing (cpu_percent, memory_percent).
        """
        cpu_percent = psutil.cpu_percent(interval=0.1)
        memory_percent = psutil.virtual_memory().percent
        return cpu_percent, memory_percent

    def should_throttle(self) -> bool:
        """
        Checks if the current system usage exceeds the defined thresholds.

        Returns:
            True if the system is overloaded and requires throttling, False otherwise.
        """
        cpu, mem = self.get_system_usage()
        if cpu > self.cpu_threshold:
            logging.warning(f"Throttling: CPU usage ({cpu}%) exceeds threshold ({self.cpu_threshold}%)")
            return True
        if mem > self.memory_threshold:
            logging.warning(f"Throttling: Memory usage ({mem}%) exceeds threshold ({self.memory_threshold}%)")
            return True
        return False
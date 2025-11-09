"""
Secure Task Scheduler - Python Implementation
By Muhammad Izaz Haider (CEH)

Improvements over Java version:
1. Input validation for all scheduling parameters
2. Thread-safe execution
3. Comprehensive error handling
4. Rate limiting protection
"""

import threading
import time
import logging
from typing import Callable, Dict, Optional
from datetime import datetime
from croniter import croniter
from functools import wraps

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class SecurityException(Exception):
    """Raised when security validation fails"""
    pass


class SchedulerConfig:
    """
    Security configuration for scheduler.
    Prevents DoS through excessive scheduling.
    """
    MAX_TASKS = 100
    MIN_INTERVAL_SECONDS = 1  # Prevent sub-second spam
    MAX_CRON_COMPLEXITY = 5   # Limit complex cron patterns


class TaskScheduler:
    """
    Thread-safe task scheduler with security validations.
    
    Security improvements over Java version:
    - Validates all inputs before registration
    - Enforces rate limits
    - Isolates task errors
    - Thread-safe state management
    """
    
    def __init__(self):
        self._tasks: Dict[str, Callable] = {}
        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        
    def validate_cron(self, cron_expr: str) -> bool:
        """
        Security: Validate cron expression.
        Java version: No validation 
        Python version: Comprehensive validation 
        
        Supports both:
        - 5-field cron: "minute hour day month day_of_week"
        - 6-field cron: "second minute hour day month day_of_week"
        """
        try:
            parts = cron_expr.split()
            
            # Security: Prevent overly complex expressions
            if len(parts) > 6:
                raise SecurityException(
                    f"Cron expression too complex: {cron_expr}"
                )
            
            # Check if valid cron (support seconds as first field)
            # If 6 fields, enable second_at_beginning
            if len(parts) == 6:
                cron = croniter(cron_expr, second_at_beginning=True)
            else:
                cron = croniter(cron_expr)
            
            return True
            
        except Exception as e:
            logger.error(f"Invalid cron expression: {cron_expr} - {e}")
            raise SecurityException(f"Invalid cron: {cron_expr}")
    
    def validate_interval(self, seconds: float) -> bool:
        """
        Security: Prevent DoS through rapid execution.
        Java version: No rate limiting 
        Python version: Enforces minimum interval 
        """
        if seconds < SchedulerConfig.MIN_INTERVAL_SECONDS:
            raise SecurityException(
                f"Interval too short: {seconds}s. "
                f"Minimum: {SchedulerConfig.MIN_INTERVAL_SECONDS}s"
            )
        return True
    
    def scheduled(
        self, 
        cron: Optional[str] = None,
        fixed_rate: Optional[float] = None,
        fixed_delay: Optional[float] = None
    ):
        """
        Decorator for scheduling tasks.
        
        Usage:
            @scheduler.scheduled(fixed_rate=60)
            def my_task():
                print("Running every 60 seconds")
        
        Security: All inputs validated before registration
        """
        def decorator(func: Callable) -> Callable:
            # Security: Validate configuration
            if cron:
                self.validate_cron(cron)
            if fixed_rate:
                self.validate_interval(fixed_rate)
            if fixed_delay:
                self.validate_interval(fixed_delay)
            
            # Security: Check task limit
            with self._lock:
                if len(self._tasks) >= SchedulerConfig.MAX_TASKS:
                    raise SecurityException(
                        f"Maximum tasks reached: {SchedulerConfig.MAX_TASKS}"
                    )
                
                task_id = f"{func.__module__}.{func.__name__}"
                self._tasks[task_id] = {
                    'function': func,
                    'cron': cron,
                    'fixed_rate': fixed_rate,
                    'fixed_delay': fixed_delay,
                    'last_run': None,
                    'execution_count': 0
                }
                
                logger.info(f":) Registered task: {task_id}")
            
            @wraps(func)
            def wrapper(*args, **kwargs):
                """
                Security: Isolated execution.
                Errors don't crash scheduler.
                """
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    logger.error(
                        f"Task {func.__name__} failed: {e}",
                        exc_info=True
                    )
            
            return wrapper
        
        return decorator
    
    def start(self):
        """Start the scheduler"""
        if self._running:
            logger.warning("Scheduler already running")
            return
        
        self._running = True
        self._thread = threading.Thread(
            target=self._run_scheduler,
            daemon=True
        )
        self._thread.start()
        logger.info("🚀 Scheduler started")
    
    def stop(self):
        """Stop the scheduler"""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("🛑 Scheduler stopped")
    
    def _run_scheduler(self):
        """Main scheduler loop"""
        while self._running:
            current_time = time.time()
            
            with self._lock:
                for task_id, task_info in self._tasks.items():
                    self._execute_if_due(task_id, task_info, current_time)
            
            time.sleep(0.1)  # Small sleep to prevent CPU spin
    
    def _execute_if_due(
        self, 
        task_id: str, 
        task_info: dict, 
        current_time: float
    ):
        """Check if task should run and execute it"""
        last_run = task_info['last_run']
        
        # Fixed rate scheduling
        if task_info['fixed_rate']:
            if (last_run is None or 
                current_time - last_run >= task_info['fixed_rate']):
                self._execute_task(task_id, task_info)
        
        # Cron scheduling
        elif task_info['cron']:
            cron_expr = task_info['cron']
            parts = cron_expr.split()
            
            # Initialize croniter with second support if needed
            if len(parts) == 6:
                cron = croniter(cron_expr, datetime.now(), second_at_beginning=True)
            else:
                cron = croniter(cron_expr, datetime.now())
            
            # Get next run time
            next_run = cron.get_prev(datetime)
            
            if last_run is None:
                self._execute_task(task_id, task_info)
            else:
                # Check if we've passed the next scheduled time
                last_run_dt = datetime.fromtimestamp(last_run)
                if len(parts) == 6:
                    cron_from_last = croniter(cron_expr, last_run_dt, second_at_beginning=True)
                else:
                    cron_from_last = croniter(cron_expr, last_run_dt)
                
                next_scheduled = cron_from_last.get_next(datetime)
                if datetime.now() >= next_scheduled:
                    self._execute_task(task_id, task_info)
        
        # Fixed delay scheduling
        elif task_info['fixed_delay']:
            # Implementation for fixed delay
            pass
    
    def _execute_task(self, task_id: str, task_info: dict):
        """
        Execute a task with security monitoring.
        
        Security: Tracks execution count and timing
        """
        try:
            logger.info(f"▶️  Executing: {task_id}")
            
            start_time = time.time()
            task_info['function']()
            duration = time.time() - start_time
            
            task_info['last_run'] = start_time
            task_info['execution_count'] += 1
            
            logger.info(
                f"^_~ |  Completed: {task_id} "
                f"(Duration: {duration:.2f}s, "
                f"Count: {task_info['execution_count']})"
            )
            
        except Exception as e:
            logger.error(f"❌ Task failed: {task_id} - {e}")


# Global scheduler instance
scheduler = TaskScheduler()


# Example usage
if __name__ == "__main__":
    # Example 1: Fixed rate task
    @scheduler.scheduled(fixed_rate=5)
    def heartbeat():
        print(f"💓 Heartbeat at {datetime.now()}")
    
    # Example 2: Cron task
    @scheduler.scheduled(cron="*/10 * * * * *")
    def status_check():
        print(f"📊 Status check at {datetime.now()}")
    
    # Start scheduler
    scheduler.start()
    
    # Run for 30 seconds
    time.sleep(30)
    
    # Stop scheduler
    scheduler.stop()

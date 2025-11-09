"""
Comprehensive tests for secure scheduler.
Demonstrates security-first testing approach.
"""

import pytest
import time
from scheduler import (
    TaskScheduler, 
    SecurityException, 
    SchedulerConfig
)


class TestSecurityValidation:
    """Test security validations"""
    
    def setup_method(self):
        self.scheduler = TaskScheduler()
    
    def test_cron_validation_rejects_invalid(self):
        """Test that invalid cron expressions are rejected"""
        with pytest.raises(SecurityException):
            self.scheduler.validate_cron("invalid cron")
    
    def test_cron_validation_accepts_valid(self):
        """Test that valid cron expressions are accepted"""
        assert self.scheduler.validate_cron("*/5 * * * *")
    
    def test_interval_too_short_rejected(self):
        """Test DoS prevention: sub-second intervals blocked"""
        with pytest.raises(SecurityException):
            self.scheduler.validate_interval(0.5)
    
    def test_interval_minimum_accepted(self):
        """Test that minimum interval is accepted"""
        assert self.scheduler.validate_interval(
            SchedulerConfig.MIN_INTERVAL_SECONDS
        )
    
    def test_max_tasks_limit_enforced(self):
        """Test that task limit prevents DoS"""
        # Register max tasks with unique names
        for i in range(SchedulerConfig.MAX_TASKS):
            # Create a function with a unique name using exec
            func_name = f"dummy_task_{i}"
            exec(f"""
@self.scheduler.scheduled(fixed_rate=10)
def {func_name}():
    pass
""")
        
        # Next registration should fail
        with pytest.raises(SecurityException):
            @self.scheduler.scheduled(fixed_rate=10)
            def overflow_task():
                pass


class TestTaskExecution:
    """Test task execution"""
    
    def setup_method(self):
        self.scheduler = TaskScheduler()
        self.execution_count = 0
    
    def test_fixed_rate_execution(self):
        """Test that fixed rate tasks execute correctly"""
        @self.scheduler.scheduled(fixed_rate=1)
        def test_task():
            self.execution_count += 1
        
        self.scheduler.start()
        time.sleep(2.5)
        self.scheduler.stop()
        
        # Should execute at 0s, 1s, 2s = 3 times
        assert self.execution_count >= 2
    
    def test_error_isolation(self):
        """Test that task errors don't crash scheduler"""
        self.error_count = 0
        
        @self.scheduler.scheduled(fixed_rate=1)
        def failing_task():
            self.error_count += 1
            raise Exception("Intentional error")
        
        @self.scheduler.scheduled(fixed_rate=1)
        def working_task():
            self.execution_count += 1
        
        self.scheduler.start()
        time.sleep(2.5)
        self.scheduler.stop()
        
        # Both should execute despite error
        assert self.error_count >= 2
        assert self.execution_count >= 2


class TestThreadSafety:
    """Test thread safety"""
    
    def test_concurrent_registration(self):
        """Test that concurrent registration is thread-safe"""
        scheduler = TaskScheduler()
        
        def register_task(i):
            # Create unique function names to avoid overwrites
            func = lambda: None
            func.__name__ = f"task_{i}"
            func.__module__ = f"__test_module_{i}__"
            
            decorator = scheduler.scheduled(fixed_rate=10)
            decorator(func)
        
        import threading
        threads = [
            threading.Thread(target=register_task, args=(i,))
            for i in range(10)
        ]
        
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        # All tasks should be registered
        assert len(scheduler._tasks) == 10


# Run tests
if __name__ == "__main__":
    pytest.main([__file__, '-v'])
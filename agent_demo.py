import asyncio
import random
import time
from typing import List, Dict, Any

class SystemTaskRunner:
    def __init__(self, worker_name: str):
        self.worker_name = worker_name
        self.completed_tasks = 0

    async def execute_task(self, task_id: int, duration: float) -> Dict[str, Any]:
        print(f"[{self.worker_name}] Starting task #{task_id} (Duration: {duration:.2f}s)...")
        await asyncio.sleep(duration)
        self.completed_tasks += 1
        success = random.choice([True, True, True, False])
        status = "SUCCESS" if success else "WARNING_RECOVERED"
        return {
            "task_id": task_id,
            "status": status,
            "metric": round(random.uniform(95.0, 99.9), 2)
        }

async def main():
    print("=" * 60)
    print("🚀 SI Autonomous Python Engine Initialized")
    print("=" * 60)
    
    runner = SystemTaskRunner("CoreWorker-1")
    tasks = [runner.execute_task(i, random.uniform(0.5, 1.5)) for i in range(1, 6)]
    
    start_time = time.time()
    results = await asyncio.gather(*tasks)
    elapsed = time.time() - start_time
    
    print("\n--- Execution Summary ---")
    for res in results:
        print(f"Task #{res['task_id']} => Status: {res['status']} | Efficiency: {res['metric']}%")
        
    print(f"\nAll tasks completed in {elapsed:.2f} seconds. Total processed: {runner.completed_tasks}")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(main())
